"""Audit publishable files, including gzip contents, against private review terms.

Keep the JSON array of literal identifying terms OUTSIDE the repository. This
checker prints affected file paths, never the identifying terms or matched text.
Run on a checkout or pass --paths-file with git's one-path-per-line file list.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import subprocess
from measurement_bundles import read_bundle


def audit(root, paths, terms):
    pattern = re.compile('|'.join(r'(?<!\w)' + re.escape(t) + r'(?!\w)' for t in terms if t), re.I)
    folded_terms = [t.casefold() for t in terms]
    failures = []
    binary = []
    multipart_errors = []
    paths = list(paths)
    checked = 0
    for name in paths:
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        checked += 1
        data = path.read_bytes()
        if pattern.search(name):
            failures.append(name)
        try:
            if data.startswith(b'\x1f\x8b'):
                data = gzip.decompress(data)
            text = data.decode('utf-8-sig')
        except (UnicodeError, OSError):
            binary.append(name)
            continue
        folded = text.casefold()
        if any(t in folded for t in folded_terms) and pattern.search(text) and name not in failures:
            failures.append(name)
    # Inspect the logical stream too: a private term may straddle two parts.
    for name in paths:
        if not name.startswith('measurements/') or not name.endswith('/index.json'):
            continue
        index = root / name
        if not index.is_file():
            continue
        value = json.loads(index.read_text())
        for bundle in value.get('bundles', []):
            if not bundle.get('parts'):
                continue
            try:
                text = read_bundle(index.parent, bundle).decode('utf-8-sig')
                if pattern.search(text):
                    failures.append(name + ':' + bundle['path'])
            except (ValueError, OSError, UnicodeError) as exc:
                multipart_errors.append(name + ':' + type(exc).__name__)
    return dict(files_checked=checked, identifying_terms_found=failures,
                binary_files_requiring_manual_review=binary,
                multipart_errors=multipart_errors,
                passed=not failures and not binary and not multipart_errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--terms-file', type=Path, required=True)
    parser.add_argument('--paths-file', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.terms_file.resolve().is_relative_to(root):
        parser.error('Keep identifying terms outside the published repository')
    terms = json.loads(args.terms_file.read_text(encoding='utf-8-sig'))
    if not isinstance(terms, list) or not terms or not all(isinstance(t, str) and t for t in terms):
        parser.error('Terms file must contain a nonempty JSON array of nonempty strings')
    if args.paths_file:
        paths = args.paths_file.read_text(encoding='utf-8-sig').splitlines()
    else:
        paths = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=root).decode().split('\0')
    result = audit(root, filter(None, paths), terms)
    print(json.dumps(result, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
