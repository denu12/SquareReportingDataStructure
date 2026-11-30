"""Current versions never borrow timings from retired profiles or missing repeats."""
from pathlib import Path
import gzip
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from rebuild_run_index import describe_current, observations, write_json


class CurrentResults(unittest.TestCase):
    def test_derived_view_survives_transient_file_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'index.json'
            target.write_text('{"previous":true}')
            replace=Path.replace
            attempts=[]
            def locked_once(path,destination):
                attempts.append(1)
                if len(attempts)==1:
                    self.assertEqual(json.loads(target.read_text()),{'previous':True})
                    raise OSError(22,'Transient sharing lock')
                return replace(path,destination)
            with patch.object(Path,'replace',locked_once),patch('rebuild_run_index.time.sleep'):
                write_json(target,{'current':True})
            self.assertEqual(json.loads(target.read_text()),{'current':True})
            self.assertEqual(len(attempts),2)
            self.assertFalse((target.parent/'index.json.pending').exists())

    def test_pending_current_version_does_not_use_older_timings(self):
        old=[dict(source_run='old-f32',record=dict(status='success',repetition=k,query_seconds=1.0)) for k in range(3)]
        value=describe_current(dict(source_run='new-f64',expected_repetitions=3),old)
        self.assertEqual(value['status'],'pending')
        self.assertEqual(value['timed_repetitions'],0)

    def test_timeout_current_version_is_not_backfilled(self):
        rows=[dict(source_run='old',record=dict(status='success',repetition=k,query_seconds=1.0)) for k in range(3)]
        rows += [dict(source_run='new',record=dict(status='timeout',repetition=k)) for k in range(3)]
        value=describe_current(dict(source_run='new',expected_repetitions=3),rows)
        self.assertEqual(value['status'],'complete_with_timeouts')
        self.assertEqual(value['timed_repetitions'],0)

    def test_clean_incremental_capture_supersedes_old_reviewed_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'campaigns').mkdir()
            (root/'campaigns/instances.json').write_text(json.dumps([dict(campaign='example',case='case',path='campaigns/example/suites/s/input-instances/case')]))
            old=dict(phase='final',status='timeout',algorithm='index',case='case',repetition=1)
            selection=root/'measurements/selections/2026-11-23/disk-2d.json.gz'
            selection.parent.mkdir(parents=True)
            selection.write_bytes(gzip.compress(json.dumps(dict(pairs=[dict(campaign='example',case='case',algorithm='index',run='baseline',version='baseline',rows=[old])])).encode()))
            snapshot=root/'measurements/2026-11-30'
            (snapshot/'current').mkdir(parents=True)
            (snapshot/'index.json').write_text(json.dumps(dict(overrides_reviewed_selection=True)))
            clean=dict(old,campaign='example',source_run='baseline',finished_unix=100,execution_recheck='Clean replacement')
            wrapper=dict(path='_queue-followup/jobs.jsonl',content=json.dumps(clean)+'\n')
            (snapshot/'current/metadata.jsonl.gz').write_bytes(gzip.compress((json.dumps(wrapper)+'\n').encode()))
            value=observations(root,{'example'},'disk')
            self.assertEqual(value['example','case','index','baseline',1]['record'],clean)
