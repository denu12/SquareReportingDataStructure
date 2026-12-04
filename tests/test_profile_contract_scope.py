"""Publishing current-native repairs must preserve the historical selection."""
from pathlib import Path
import json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from paper_results import current_case_profiles

class ProfileScope(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/'config').mkdir()
    def profiles(self,scope=None):
        row=dict(campaign='imported3D',case='original',algorithm='ann_fr',source_run='new-native')
        if scope is not None:row['selection_contract']=scope
        (self.root/'config/current-result-profiles.json').write_text(json.dumps(dict(profiles=[row])))
    def test_native_repair_cannot_replace_historical_timings(self):
        self.profiles('current_native')
        self.assertEqual(len(current_case_profiles(self.root,'current_native')),1)
        self.assertEqual(current_case_profiles(self.root,'historical'),{})
    def test_existing_unscoped_profiles_keep_both_mode_behavior(self):
        self.profiles()
        self.assertEqual(current_case_profiles(self.root,'historical'),current_case_profiles(self.root,'current_native'))
    def test_invalid_contract_is_not_silently_ignored(self):
        self.profiles('misspelled')
        with self.assertRaisesRegex(ValueError,'Unknown profile'):current_case_profiles(self.root,'current_native')

if __name__=='__main__':unittest.main()
