"""Packaging regressions, separate from native startup evidence."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from bootstrap_archive_dependencies import bootstrap


class ArchiveBootstrapTests(unittest.TestCase):
    def fixture(self, directory):
        root=Path(directory);(root/'config').mkdir();(root/'config/benchmark.json').write_text('{}')
        cache=root/'cache';cache.mkdir()
        archive=cache/'dependency-revision.tar.gz';contents=b'known pinned header\n'
        with tarfile.open(archive,'w:gz') as output:
            member=tarfile.TarInfo('dependency-revision/include/header.h');member.size=len(contents)
            output.addfile(member,io.BytesIO(contents))
        dep=dict(name='dependency',revision='revision',url='https://invalid.example/not-used',
                 target='vendor/dependency',required='include/header.h',bytes=archive.stat().st_size,
                 sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                 files={'include/header.h':hashlib.sha256(contents).hexdigest()})
        manifest=root/'manifest.json';manifest.write_text(json.dumps(dict(dependencies=[dep])))
        return root,manifest,cache,archive

    def test_archive_without_git_restores_and_reuses_identical_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root,manifest,cache,_=self.fixture(directory)
            self.assertFalse((root/'.git').exists())
            self.assertEqual(bootstrap(root,manifest,cache,True)[0]['status'],'restored_verified')
            header=root/'vendor/dependency/include/header.h';stamp=header.stat().st_mtime_ns
            self.assertEqual(bootstrap(root,manifest,cache,True)[0]['status'],'verified_existing')
            self.assertEqual(header.stat().st_mtime_ns,stamp)

    def test_corrupt_cached_archive_cannot_report_success(self):
        with tempfile.TemporaryDirectory() as directory:
            root,manifest,cache,archive=self.fixture(directory)
            archive.write_bytes(b'wrong archive bytes')
            with self.assertRaisesRegex(ValueError,'checksum mismatch'):bootstrap(root,manifest,cache,True)
            self.assertFalse((root/'vendor/dependency').exists())

    def test_different_existing_source_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root,manifest,cache,_=self.fixture(directory)
            bootstrap(root,manifest,cache,True)
            header=root/'vendor/dependency/include/header.h';header.write_bytes(b'local edits')
            with self.assertRaisesRegex(ValueError,'retained'):bootstrap(root,manifest,cache,True)
            self.assertEqual(header.read_bytes(),b'local edits')


if __name__=='__main__':unittest.main()
