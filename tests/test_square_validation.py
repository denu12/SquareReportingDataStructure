"""Controller fault injection only; fabricated outputs are not algorithm evidence."""
from pathlib import Path
import json,shutil,struct,subprocess,sys,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from square_validation import adversarial_fixture,header,shape_errors,validate_batches

FAKE='''#!/usr/bin/env python3
import json,struct,sys
from pathlib import Path
path=Path(sys.argv[1]);name=sys.argv[2];bench=len(sys.argv)==4
if bench and name=='thst_quadtree' and (Path(__file__).parent/'timeout-mode').exists():
    __import__('time').sleep(2)
with path.open('rb') as f:
    magic,d,n,q=struct.unpack('<8sIQQ',f.read(28))
    points=[struct.unpack('<'+'I'*d,f.read(4*d))for _ in range(n)]
    boxes=[(struct.unpack('<'+'I'*d,f.read(4*d)),struct.unpack('<'+'I'*d,f.read(4*d)))for _ in range(q)]
m=sum(all(lo[i]<=p[i]<=hi[i]for i in range(d))for lo,hi in boxes for p in points)
if bench and name=='thst_quadtree':m-=1
payload=dict(status='success',algorithm=name,dimension=d,n=n,queries=q,m=m,build_seconds=1e-6,query_seconds=2e-6,verified=not bench)
if not bench and name=='boost_rstar':payload['verified']=False
with (Path(__file__).parent/'calls.jsonl').open('a')as f:f.write(json.dumps(dict(algorithm=name,bench=bench))+'\\n')
sys.stdout.write(json.dumps(payload,indent=1)+'\\n')
'''


class SquareProtocol(unittest.TestCase):
    def test_fixture_has_independently_counted_closed_edges(self):
        with tempfile.TemporaryDirectory()as tmp:
            path=Path(tmp)/'input';spec=adversarial_fixture(path,3)
            self.assertEqual(header(path),dict(dimension=3,n=16,queries=10))
            # Per-box counts:3,2,16,2,1,2,0,6,4,1 (duplicate points count).
            self.assertEqual(spec['expected_reported_points'],37)
    def test_nonintegral_or_wrong_shape_cannot_pass(self):
        expected=dict(dimension=2,n=4,queries=3)
        self.assertTrue(shape_errors(dict(dimension=2,n=4,queries=3,m=True),expected))
        self.assertTrue(shape_errors(dict(dimension=3,n=4,queries=3,m=6),expected))
    def test_no_scan_never_claims_verified_counts(self):
        r=dict(algorithm='boost_rstar',repetition=0,returncode=0,native_result=dict(status='success',dimension=2,n=4,queries=3,m=6))
        p=validate_batches([r],dict(dimension=2,n=4,queries=3),{'boost_rstar':dict(passed=True)})
        self.assertFalse(p['passed']);self.assertEqual(p['reference']['status'],'unavailable')
    def test_disagreeing_scan_repetitions_do_not_choose_a_convenient_count(self):
        records=[dict(algorithm='scan',repetition=i,returncode=0,native_result=dict(status='success',dimension=2,n=4,queries=3,m=m))for i,m in enumerate([6,7])]
        p=validate_batches(records,dict(dimension=2,n=4,queries=3),{'scan':dict(passed=True)})
        self.assertFalse(p['passed']);self.assertIsNone(p['reference']['reported_points'])
    def test_public_controller_keeps_raw_timings_and_continues_all_repetitions(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp);(root/'tools').mkdir();(root/'config').mkdir();(root/'build').mkdir()
            for name in ['run_benchmark.py','run_theater.py','tools/benchmark_layout.py','tools/square_validation.py','config/benchmark.json']:
                shutil.copyfile(ROOT/name,root/name)
            for family in ['scan','thst','boost']:
                exe=root/'build'/('square_'+family);exe.write_text(FAKE);exe.chmod(0o755)
            fixture=root/'input.bin'
            with fixture.open('wb')as f:
                f.write(struct.pack('<8sIQQ',b'SQUARE1\0',2,4,3))
                for point in [(0,0),(0,0),(1,1),(2**32-1,)*2]:f.write(struct.pack('<II',*point))
                for lo,hi in [((0,0),(0,0)),((0,0),(1,1)),((2**32-1,)*2,(2**32-1,)*2)]:f.write(struct.pack('<IIII',*lo,*hi))
            cmd=[sys.executable,str(root/'run_benchmark.py'),'--input',str(fixture),'--algorithms','scan','thst_quadtree','boost_rstar','--run','fault-test','--execute','--backend','process','--cpu',str(min(__import__('os').sched_getaffinity(0))),'--repetitions','3','--timeout','3']
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            calls=[json.loads(line)for line in (root/'build/calls.jsonl').read_text().splitlines()]
            self.assertEqual(sum(r['bench']for r in calls),9)
            destination=next((root/'results').rglob('protocol.json')).parent
            protocol=json.loads((destination/'protocol.json').read_text())
            self.assertFalse(protocol['passed']);self.assertEqual(protocol['reference']['reported_points'],6)
            self.assertEqual(len(protocol['checks']),9)
            self.assertFalse(protocol['admissions']['boost_rstar']['passed'])
            wrong=[r for r in protocol['checks']if r['algorithm']=='thst_quadtree']
            self.assertEqual(len(wrong),3);self.assertTrue(all('answer count differs from scheduled Scan reference'in r['errors']for r in wrong))
            for repetition in range(3):
                raw=(destination/'thst_quadtree'/('repetition-'+str(repetition)+'.json')).read_text()
                payload=json.loads(raw);self.assertEqual(payload['status'],'success');self.assertEqual(payload['m'],5)
                self.assertEqual(raw,json.dumps(payload,indent=1)+'\n')
                self.assertTrue((destination/'boost_rstar'/('repetition-'+str(repetition)+'.json')).is_file())
            # A timeout also records all three attempts and reaches the next
            # competitor; the final suite never borrows/skips repetitions.
            (root/'build/timeout-mode').touch()
            cmd[cmd.index('fault-test')]='fault-timeout'
            cmd[cmd.index('--timeout')+1]='0.15'
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            timedout=destination.parent/'fault-timeout'
            for repetition in range(3):
                outcome=json.loads((timedout/'thst_quadtree'/('repetition-'+str(repetition)+'.json')).read_text())
                self.assertEqual(outcome['status'],'timeout')
                self.assertTrue((timedout/'boost_rstar'/('repetition-'+str(repetition)+'.json')).is_file())
            calls_before=(root/'build/calls.jsonl').read_bytes()
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,1)
            self.assertEqual((root/'build/calls.jsonl').read_bytes(),calls_before)
    def test_missing_and_corrupt_instances_do_not_abort_later_valid_input(self):
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp)
            for name in ['tools','config','build','campaigns','data/fixture']:(root/name).mkdir(parents=True,exist_ok=True)
            for name in ['run_benchmark.py','run_theater.py','tools/benchmark_layout.py','tools/square_validation.py','config/benchmark.json']:shutil.copyfile(ROOT/name,root/name)
            exe=root/'build/square_scan';exe.write_text(FAKE);exe.chmod(0o755)
            adversarial_fixture(root/'data/fixture/good.bin',2)
            (root/'data/fixture/corrupt.bin').write_bytes(b'bad-header')
            rows=[dict(campaign='fixture',case=name,dimension=2,path='campaigns/fixture/input-instances/'+name)for name in ['missing','corrupt','good']]
            (root/'campaigns/instances.json').write_text(json.dumps(rows))
            (root/'data/fixture/campaign.json').write_text(json.dumps(dict(cases=[dict(id=r['case'],path=r['case']+'.bin')for r in rows])))
            cmd=[sys.executable,str(root/'run_benchmark.py'),'--campaign','fixture','--algorithms','scan','--run','partial','--execute','--backend','process','--cpu',str(min(__import__('os').sched_getaffinity(0))),'--repetitions','3']
            result=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stderr)
            unavailable=list((root/'results').rglob('unavailable.json'))
            self.assertEqual(len(unavailable),2)
            protocol=list((root/'results').rglob('protocol.json'))
            self.assertEqual(len(protocol),1)
            self.assertTrue(json.loads(protocol[0].read_text())['passed'])
            self.assertEqual(len(list((protocol[0].parent/'scan').glob('repetition-*.json'))),3)

if __name__=='__main__':unittest.main()
