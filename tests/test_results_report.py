from collections import defaultdict
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from results_report import table_rows,prefer_complete_history

def outcome(rep,query,build,status='success'):
    return dict(repetition=rep,status=status,result=dict(query_seconds=query,build_seconds=build))

class ReportMath(unittest.TestCase):
    def test_complete_history_replaces_partial_current_without_mixing(self):
        current=[outcome(0,100,200)]
        history=[outcome(j,j+1,j+2) for j in range(3)]
        selected,legacy=prefer_complete_history(current,history)
        self.assertIs(selected,history);self.assertTrue(legacy)
        complete=[outcome(j,100+j,200+j) for j in range(3)]
        selected,legacy=prefer_complete_history(complete,history)
        self.assertIs(selected,complete);self.assertFalse(legacy)
        selected,legacy=prefer_complete_history(current,history[:2])
        self.assertIs(selected,current);self.assertFalse(legacy)
    def fixture(self,rows,legacy=False):
        choices=defaultdict(dict);instances=[]
        for j,rr in enumerate(rows):
            instance=dict(campaign='fixture',case=str(j),input_instance='seed-'+str(j),parameters=dict(seed=j))
            instances.append(instance);choices['fixture',str(j)]['library']=dict(records=rr,legacy=legacy,unsupported=False,reference=None)
        return instances,choices
    def test_seed_reduction_uses_all_three_then_median_of_five(self):
        instances,choices=self.fixture([[outcome(0,q,2*q),outcome(1,q+1,2*q+1),outcome(2,q+100,2*q+100)] for q in (1,10,20,100,1000)])
        row=table_rows(instances,choices,{'library':1})[0]
        self.assertEqual(row['query'],21);self.assertEqual(row['build'],41)
        self.assertEqual((row['runs'],row['required']),(15,15))
    def test_timeout_does_not_create_two_run_median_and_keeps_build_time(self):
        instances,choices=self.fixture([[outcome(0,1,2),outcome(1,None,3,'timeout'),outcome(2,7,9)]])
        row=table_rows(instances,choices,{'library':1})[0]
        self.assertIsNone(row['query']);self.assertEqual(row['build'],3)
        self.assertIn('T',row['flags']);self.assertEqual(row['runs'],2)
    def test_legacy_values_are_separately_marked(self):
        instances,choices=self.fixture([[outcome(j,j+1,j+2) for j in range(3)]],True)
        row=table_rows(instances,choices,{'library':1})[0]
        self.assertEqual(row['group'],1);self.assertIn('V',row['flags'])
    def test_incomplete_configuration_keeps_completed_seed_medians_in_notes(self):
        rows=[[outcome(rep,j+rep+1,j+rep+2) for rep in range(3)] for j in range(5)]
        rows[-1]=rows[-1][:2]
        instances,choices=self.fixture(rows)
        row=table_rows(instances,choices,{'library':1})[0]
        self.assertIsNone(row['query']);self.assertEqual(row['runs'],14)
        self.assertEqual(len(row['notes']),5)
        self.assertEqual(sum('median' in value for _,value in row['notes']),4)

if __name__=='__main__':unittest.main()
