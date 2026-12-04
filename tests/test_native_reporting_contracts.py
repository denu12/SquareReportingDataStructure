"""Contract selection regressions; fabricated records prove policy, not experiments."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from native_reporting_contracts import NativeContracts,PRIMARY
import paper_results

class ContractSelection(unittest.TestCase):
    def setUp(self):
        self.guard=NativeContracts.__new__(NativeContracts)
        self.guard.rule=dict(followup=dict(jobs='followup/jobs.jsonl'),native_python_sha256='native-python')
        self.guard.references={'plan':'fixture'};self.guard.native_programs={};self.guard.hashes={};self.guard.planned={}
        self.instance=dict(campaign='ESA_fixture',case='case',dimension=4,input_sha256='input')
    def wrappers(self,source,status='timeout',algorithm='esa_sklearn_kd'):
        program='/captured/python_check.py';self.guard.hashes[program]='native-python'
        self.guard.native_programs[program]=dict(program_sha256='native-python',example_key=['test-only native payload'])
        result=[]
        for rep in range(3):
            job=dict(input_sha256='input',dimension=4,command=['/python',program,'/original','esa_sklearn_kd','--bench'])
            self.guard.planned['ESA_fixture','case',algorithm,source,rep]=job
            result.append(dict(source=dict(path='followup/jobs.jsonl'),record=dict(repetition=rep,input_sha256='input',status=status)))
        return result
    def test_three_native_timeouts_recover_without_old_numeric_fallback(self):
        source='coverage-completion';rows=self.wrappers(source)
        chosen,status,proof=self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{PRIMARY:[],source:rows})
        self.assertEqual(chosen,source);self.assertEqual(status,'recovered_native_alternative')
        self.assertEqual([r['status'] for r in proof['repetitions']],['timeout']*3)
        self.assertTrue(all('query_seconds' not in r for r in proof['repetitions']))
    def test_old_label_does_not_discard_proven_new_driver(self):
        rows=self.wrappers(PRIMARY)
        chosen,status,_=self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{PRIMARY:rows})
        self.assertEqual(chosen,PRIMARY);self.assertEqual(status,'retained_native_followup_under_primary_label')
    def test_payload_alone_without_complete_plan_cannot_recover(self):
        rows=self.wrappers('new');self.guard.planned.clear()
        for w in rows:w['record'].update(status='success',output_contract='point_ids_only',query_seconds=.01)
        chosen,status,_=self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{PRIMARY:[], 'new':rows})
        self.assertIsNone(chosen);self.assertEqual(status,'current_native_contract_gap')
    def test_missing_repetition_does_not_pool_older_success(self):
        rows=self.wrappers('new')[:2]
        chosen,status,_=self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{'new':rows,PRIMARY:[]})
        self.assertIsNone(chosen);self.assertEqual(status,'current_native_contract_gap')
    def test_wrong_input_never_reuses_native_version(self):
        rows=self.wrappers('new');rows[0]['record']['input_sha256']='other'
        self.assertIsNone(self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{'new':rows})[0])
    def test_wrong_program_hash_never_recovers(self):
        rows=self.wrappers('new');self.guard.hashes['/captured/python_check.py']='different'
        self.assertIsNone(self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{'new':rows})[0])
    def test_wrong_source_path_never_uses_shared_source_run_label(self):
        rows=self.wrappers('new');rows[0]['source']['path']='old/final/state.json'
        self.assertIsNone(self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{'new':rows})[0])
    def test_later_curated_source_outside_primary_is_not_rewritten(self):
        self.assertEqual(self.guard.select(self.instance,'esa_sklearn_kd','new-explicit-profile',{}),('new-explicit-profile',None,None))
    def test_catalog_input_mismatch_is_an_error_not_an_exclusion(self):
        rows=self.wrappers('new');self.instance['input_sha256']='different'
        with self.assertRaisesRegex(ValueError,'differs from catalog'):self.guard.select(self.instance,'esa_sklearn_kd',PRIMARY,{'new':rows})
    def test_current_native_gap_blocks_exact_full_field_headline(self):
        instances=[dict(campaign='Static3D',case='added',dimension=3),dict(campaign='ESA_graph_embeddings',case='imported',dimension=3)]
        rows=[dict(campaign=i['campaign'],case=i['case'],dimension=3,algorithm='MortonPlus3D',family='MortonPlus',status='complete',query_seconds=1) for i in instances]
        rows.append(dict(campaign='ESA_graph_embeddings',case='imported',dimension=3,algorithm='cgal_kd',family='CGAL k-d',status='current_native_contract_gap'))
        report=paper_results.headline_results(dict(instances=instances,summaries=rows,selection_contract='current_native'))
        self.assertIsNone(report['plus_3d']['top_two']);self.assertEqual(report['plus_3d']['top_two_lower_bound'],1)
        self.assertEqual(report['complete_common_3d_ranking'],[])
        self.assertEqual(report['plus_3d']['cohorts']['imported']['native_contract_complete_instances'],0)

if __name__=='__main__':unittest.main()
