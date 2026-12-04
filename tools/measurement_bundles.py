"""Read indexed gzip bundles, including byte-preserving multipart archives."""
import gzip
import hashlib


def read_bundle(directory, bundle):
    parts = bundle.get('parts', [bundle])
    data = []
    for part in parts:
        packed = (directory / part['path']).read_bytes()
        if hashlib.sha256(packed).hexdigest() != part['sha256']:
            raise ValueError('Published bundle part hash mismatch: ' + part['path'])
        data.append(packed)
    packed = b''.join(data)
    if hashlib.sha256(packed).hexdigest() != bundle['sha256']:
        raise ValueError('Published bundle hash mismatch: ' + bundle['path'])
    return gzip.decompress(packed)
