"""Restore the pinned nested dependencies omitted by anonymous ZIP expansion.

No algorithms are edited and no compilation or benchmark is launched.
Existing complete sources are verified; incomplete nonempty sources are retained.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def safe_relative(value):
    path=PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or not path.parts:
        raise ValueError('Unsafe dependency path')
    return Path(*path.parts)


def verify(target, dependency):
    return [name for name,expected in dependency['files'].items()
            if not (target/safe_relative(name)).is_file()
            or sha(target/safe_relative(name))!=expected]


def bootstrap(root, manifest=None, cache=None, offline=False):
    root=Path(root).resolve()
    if not (root/'config/benchmark.json').is_file():
        raise ValueError('Select a disk or square repository root')
    manifest=Path(manifest) if manifest else ROOT/'config/archive-dependencies.json'
    dependencies=json.loads(manifest.read_text())['dependencies']
    cache=Path(cache).resolve() if cache else root/'build/source-archives'
    cache.mkdir(parents=True,exist_ok=True)
    report=[]
    for dependency in dependencies:
        target=root/safe_relative(dependency['target'])
        if not target.resolve().is_relative_to(root):
            raise ValueError('Dependency destination escapes the repository')
        if target.is_dir() and not verify(target,dependency):
            report.append(dict(name=dependency['name'],revision=dependency['revision'],status='verified_existing'))
            continue
        if target.exists() and (not target.is_dir() or any(target.iterdir())):
            raise ValueError('Incomplete or different dependency retained; choose a fresh checkout: '+str(target))
        archive=cache/(dependency['name']+'-'+dependency['revision']+'.tar.gz')
        if not archive.exists():
            if offline:raise FileNotFoundError('Pinned source archive missing: '+str(archive))
            request=urllib.request.Request(dependency['url'],headers={'User-Agent':'DiskRangeReport-reproduction'})
            partial=archive.with_suffix(archive.suffix+'.partial')
            try:
                with urllib.request.urlopen(request,timeout=30) as source, partial.open('wb') as output:
                    while block:=source.read(1024*1024):output.write(block)
                if partial.stat().st_size!=dependency['bytes'] or sha(partial)!=dependency['sha256']:
                    raise ValueError('Pinned dependency archive checksum mismatch: '+dependency['name'])
                partial.replace(archive)
            finally:partial.unlink(missing_ok=True)
        if archive.stat().st_size!=dependency['bytes'] or sha(archive)!=dependency['sha256']:
            raise ValueError('Cached dependency archive checksum mismatch: '+str(archive))
        # A shared download cache may be on another filesystem (e.g. /mnt/c).
        # Stage beside the destination so the final rename stays atomic.
        target.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.dependency-',dir=target.parent) as directory:
            staging=Path(directory)
            prefix=dependency['name']+'-'+dependency['revision']
            with tarfile.open(archive) as source:
                for member in source.getmembers():
                    parts=PurePosixPath(member.name).parts
                    if not parts or parts[0]!=prefix or '..' in parts or PurePosixPath(member.name).is_absolute():
                        raise ValueError('Unexpected dependency archive layout')
                source.extractall(staging,filter='data')
            unpacked=staging/prefix
            if verify(unpacked,dependency):raise ValueError('Expanded dependency differs from pinned source')
            if target.exists():target.rmdir()  # Only an already checked empty directory.
            unpacked.rename(target)
        report.append(dict(name=dependency['name'],revision=dependency['revision'],status='restored_verified',archive_sha256=dependency['sha256']))
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--manifest',type=Path)
    parser.add_argument('--cache',type=Path)
    parser.add_argument('--offline',action='store_true')
    args=parser.parse_args()
    print(json.dumps(bootstrap(args.root,args.manifest,args.cache,args.offline),indent=2))


if __name__=='__main__':main()
