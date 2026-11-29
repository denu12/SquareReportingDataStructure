"""Review auditing must inspect compressed exports and avoid publishing matches."""
import gzip
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check_anonymity import audit
from measurement_bundles import read_bundle


class Anonymity(unittest.TestCase):
    def test_export_redactor_still_handles_arbitrary_home_names(self):
        from export_measurements import clean
        self.assertEqual(clean('/home/sample-user/work'), '<HOME>/work')
        self.assertEqual(json.loads(clean(json.dumps({'path': r'C:\Users\sample-user\work'})))['path'], '<HOME>\\work')

    def test_compressed_identifiers_and_binary_require_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'runs.jsonl.gz').write_bytes(gzip.compress(b'{"content":"private-review-token"}'))
            (root / 'opaque.bin').write_bytes(b'\xff\x00')
            result = audit(root, ['runs.jsonl.gz', 'opaque.bin'], ['private-review-token'])
            self.assertFalse(result['passed'])
            self.assertEqual(result['identifying_terms_found'], ['runs.jsonl.gz'])
            self.assertEqual(result['binary_files_requiring_manual_review'], ['opaque.bin'])
            self.assertNotIn('private-review-token', str(result))

    def test_third_party_credits_are_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'NOTICE').write_text('Copyright: third-party library authors')
            self.assertTrue(audit(root, ['NOTICE'], ['private-review-token'])['passed'])

    def test_identifier_cannot_hide_across_archive_parts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / 'measurements/example'
            folder.mkdir(parents=True)
            parts = []
            packed = []
            for i, content in enumerate([b'{"content":"private-', b'review-token","query_seconds":1.234e-8}\n']):
                data = gzip.compress(content)
                name = f'part-{i}.gz'
                (folder / name).write_bytes(data)
                parts.append(dict(path=name, sha256=hashlib.sha256(data).hexdigest()))
                packed.append(data)
            bundle = dict(path='logical.jsonl.gz', parts=parts, sha256=hashlib.sha256(b''.join(packed)).hexdigest())
            (folder / 'index.json').write_text(json.dumps(dict(bundles=[bundle])))
            self.assertEqual(json.loads(read_bundle(folder, bundle))['query_seconds'], 1.234e-8)
            result = audit(root, ['measurements/example/index.json', 'measurements/example/part-0.gz', 'measurements/example/part-1.gz'], ['private-review-token'])
            self.assertFalse(result['passed'])
            self.assertEqual(len(result['identifying_terms_found']), 1)
