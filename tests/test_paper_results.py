"""Selection and archive-reader regressions; no experiment is executed."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import paper_results
from rebuild_run_index import observations


class PaperResults(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.put('config/benchmark.json',{'geometry':'disk'})
        self.put('config/paper-results-policy.json',{'timed_statuses':['success','incorrect','answer_count_mismatch']})
        self.put('campaigns/instances.json',[dict(campaign='test',case='seed-1',dimension=2,n=1,queries=1,suite='one',parameter_configuration='one',input_instance='seed-1',path='campaigns/test/seed-1',parameters={})])
        self.put('campaigns/test/generation.json',{'algorithms':['algo']})
        p=self.root/'tools/esa/run.py';p.parent.mkdir(parents=True);p.write_text('def supported(algorithm, case, format2d):\n return True\n')

    def tearDown(self):
        self.temp.cleanup()

    def put(self,path,value):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(value))

    def add_bundle(self,source,rows,multipart=False,area='current'):
        directory=self.root/'measurements/2026-12-03'
        directory.mkdir(parents=True,exist_ok=True)
        content=''.join(json.dumps(r)+'\n' for r in rows)
        envelope=dict(path=source+'/test/jobs.jsonl',content=content)
        packed=gzip.compress((json.dumps(envelope)+'\n').encode())
        relative=area+'/'+source+'.jsonl.gz'
        target=directory/relative;target.parent.mkdir(parents=True,exist_ok=True)
        entry=dict(path=relative,sha256=hashlib.sha256(packed).hexdigest())
        if multipart:
            mid=len(packed)//2;entry['parts']=[]
            for n,chunk in enumerate((packed[:mid],packed[mid:])):
                path=relative+'.part'+str(n);(directory/path).write_bytes(chunk)
                entry['parts'].append(dict(path=path,sha256=hashlib.sha256(chunk).hexdigest()))
        else:target.write_bytes(packed)
        index=directory/'index.json';value=json.loads(index.read_text()) if index.exists() else {'bundles':[]}
        value['bundles'].append(entry);index.write_text(json.dumps(value))

    def rows(self,source,status='success',query=1,algorithm='algo',geometry='disk'):
        return [dict(campaign='test',case='seed-1',algorithm=algorithm,source_run=source,
            phase='final',repetition=r,status=status,geometry=geometry,
            result=dict(query_seconds=query,build_seconds=1,queries=1,answers=1)) for r in range(3)]

    def test_selected_failure_never_falls_back_to_success(self):
        self.add_bundle('_queue-old',self.rows('_queue-old',query=1),area='historical')
        self.add_bundle('_queue-new',self.rows('_queue-new',status='timeout',query=100))
        self.put('config/current-result-profiles.json',{'profiles':[dict(campaign='test',case='seed-1',algorithm='algo',source_run='_queue-new')]})
        result=paper_results.load_selected(self.root)
        row=result['summaries'][0]
        self.assertEqual(row['source_run'],'_queue-new')
        self.assertEqual(row['status'],'timeout')
        self.assertNotIn('query_seconds',row)
        self.assertEqual({r['source_run'] for r in result['selected']},{'_queue-new'})

    def test_missing_selected_version_never_falls_back(self):
        self.add_bundle('_queue-old',self.rows('_queue-old'))
        self.put('config/current-result-profiles.json',{'profiles':[dict(campaign='test',case='seed-1',algorithm='algo',source_run='_queue-not-published')]})
        row=paper_results.load_selected(self.root)['summaries'][0]
        self.assertEqual(row['repetitions'],0)
        self.assertNotIn('query_seconds',row)

    def test_ambiguous_sources_are_not_ranked_by_speed(self):
        self.add_bundle('_queue-fast',self.rows('_queue-fast',query=.1))
        self.add_bundle('_queue-slow',self.rows('_queue-slow',query=100))
        result=paper_results.load_selected(self.root)
        self.assertEqual(result['summaries'][0]['status'],'unresolved_source')
        self.assertEqual(len(result['unresolved']),1)
        self.assertEqual(result['selected'],[])

    def test_square_shared_multipart_geometry_and_alias(self):
        rows=self.rows('_queue-shared',algorithm='pgm_multidimensional',geometry='square')
        rows+=self.rows('_queue-shared',algorithm='other',geometry='disk')
        self.add_bundle('_queue-shared',rows,multipart=True,area='disk-followup')
        records=observations(self.root,{'test'},'square')
        self.assertEqual(len(records),3)
        self.assertEqual({k[2] for k in records},{'pgm'})
        self.assertEqual({k[3] for k in records},{'_queue-shared'})

    def test_unsuperseded_historical_finals_retained_but_not_tuning(self):
        self.add_bundle('_queue-current',self.rows('_queue-current'))
        self.add_bundle('_queue-baseline',self.rows('_queue-baseline'),area='historical')
        self.add_bundle('_queue-tuning',self.rows('_queue-tuning'),area='tuning')
        records=observations(self.root,{'test'},'disk')
        self.assertEqual({k[3] for k in records},{'_queue-current','_queue-baseline'})

    def test_indexed_hash_is_enforced(self):
        self.add_bundle('_queue-current',self.rows('_queue-current'))
        p=next(self.root.glob('measurements/*/current/*.gz'));p.write_bytes(p.read_bytes()+b'changed')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):
            observations(self.root,{'test'},'disk')

    def test_exact_ties_get_average_ranks(self):
        self.assertEqual(paper_results.average_ranks({'a':1,'b':1,'c':2}),{'a':1.5,'b':1.5,'c':3})

    def test_retired_variants_never_reenter_from_historical_captures(self):
        self.add_bundle('_queue-old',self.rows('_queue-old',algorithm='MortonSIMD'),area='historical')
        self.assertEqual(observations(self.root,{'test'},'disk'),{})

    def test_published_higher_dimensional_selection_overrides_baseline(self):
        instance=json.loads((self.root/'campaigns/instances.json').read_text())[0]
        instance['dimension']=4
        self.put('campaigns/instances.json',[instance])
        self.add_bundle('_queue-old',self.rows('_queue-old',query=.1),area='historical')
        self.put('config/paper-results-policy.json',dict(archived_baselines=[dict(campaigns=['test'],algorithms=['algo'],source_run='_queue-old',evidence=['explicit test baseline'])]))
        rows=self.rows('_queue-selected',query=10)
        for r in rows:
            r.pop('source_run');r['dimension']=4
        content=''.join(json.dumps(r)+'\n' for r in rows).encode()
        packed=gzip.compress(content);name='higherdim-indexicon.jsonl.gz'
        directory=self.root/'measurements/selections/2026-11-23';directory.mkdir(parents=True)
        (directory/name).write_bytes(packed)
        self.put('measurements/selections/2026-11-23/index.json',{name:dict(sha256=hashlib.sha256(packed).hexdigest(),uncompressed_sha256=hashlib.sha256(content).hexdigest())})
        result=paper_results.load_selected(self.root)
        self.assertEqual(result['summaries'][0]['query_seconds'],10)
        self.assertTrue(result['summaries'][0]['source_run'].startswith('published-selection:'))
        self.assertEqual(len(result['selected']),3)
        self.assertTrue(all('source_run' not in r['record'] for r in result['selected']))

    def test_existing_outputs_cannot_masquerade_as_regeneration(self):
        p=self.root/'output';p.mkdir();(p/'old.pdf').write_bytes(b'old')
        result=subprocess.run([sys.executable,str(ROOT/'tools/paper_results.py'),'--output',str(p)],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('absent or empty',result.stderr)
        self.assertEqual((p/'old.pdf').read_bytes(),b'old')


if __name__=='__main__':unittest.main()
