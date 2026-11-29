"""Hierarchy identities, exact result bytes and format-only input conversion."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from benchmark_layout import load,select,save_native,resolve_input


class BenchmarkLayout(unittest.TestCase):
    def test_original_instance_counts_and_grouping(self):
        kind=json.loads((ROOT/'config/benchmark.json').read_text())['geometry']
        rows=load(ROOT)
        primary=[r for r in rows if not r['supplementary']]
        self.assertEqual(len(primary),819 if kind=='disk' else 540)
        self.assertEqual(len({r['campaign'] for r in primary}),14 if kind=='disk' else 10)
        self.assertEqual(len({(r['campaign'],r['case']) for r in rows}),len(rows))
        for name in ('static','Static3D'):
            instances=[r for r in rows if r['campaign']==name]
            self.assertEqual(len(instances),100)
            self.assertEqual(len({r['suite'] for r in instances}),5)
            for suite in {r['suite'] for r in instances}:
                group=[r for r in instances if r['suite']==suite]
                self.assertEqual(len({r['parameter_configuration'] for r in group}),4)
                for configuration in {r['parameter_configuration'] for r in group}:
                    self.assertEqual({r['input_instance'] for r in group if r['parameter_configuration']==configuration},
                                     {'seed-'+str(i) for i in range(1,6)})
        for row in rows:
            self.assertTrue((ROOT/row['path']/'instance.json').is_file())
            self.assertTrue((ROOT/row['path']/'runs/index.json').is_file())

    def test_native_result_text_is_not_reserialized(self):
        raw='{ "status":"success", "query_seconds":1.2345678901234567e-14, "answers":17 }\n'
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'result.json'
            save_native(path,raw)
            self.assertEqual(path.read_bytes(),raw.encode())
            with self.assertRaises(ValueError):save_native(path,raw)

    def test_matching_original_case_or_hierarchy_id(self):
        row=select(ROOT,'static','normal-normal','k100','seed-1')
        self.assertEqual(len(row),1)
        self.assertEqual(select(ROOT,'static',instance=row[0]['case']),row)

    def test_explicit_wrong_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            case=Path(directory)/'case.bin';case.write_bytes(b'wrong')
            with self.assertRaises(ValueError):resolve_input(ROOT,dict(input_sha256='0'*64),case)


if __name__=='__main__':unittest.main()
