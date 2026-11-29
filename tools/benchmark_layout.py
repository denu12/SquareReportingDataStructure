"""Paper terminology, immutable instance identities and per-instance run paths."""
import hashlib
import json
from pathlib import Path


def load(root):
    root=Path(root)
    return json.loads((root/'campaigns/instances.json').read_text())


def select(root,campaign=None,suite=None,configuration=None,instance=None):
    rows=load(root)
    if campaign:rows=[r for r in rows if r['campaign']==campaign]
    if suite:rows=[r for r in rows if r['suite']==suite]
    if configuration:rows=[r for r in rows if r['parameter_configuration']==configuration]
    if instance:rows=[r for r in rows if instance in (r['input_instance'],r['case'])]
    return rows


def resolve_input(root,instance,explicit=None):
    """Use the original prepared manifest; never regenerate a workload implicitly."""
    root=Path(root)
    if explicit is not None:
        path=Path(explicit).resolve()
        expected=instance.get('input_sha256')
    else:
        manifest=root/'data'/instance['campaign']/'campaign.json'
        if not manifest.is_file():
            raise ValueError('Prepared input manifest missing: '+str(manifest))
        definition=json.loads(manifest.read_text())
        if isinstance(definition.get('cases'),list):
            matches=[r for r in definition['cases'] if r['id']==instance['case']]
            if len(matches)!=1:raise ValueError('Prepared instance identity is missing or ambiguous')
            record=matches[0];path=(manifest.parent/record['path']).resolve()
        else:
            record=definition[instance['case']];path=(manifest.parent/record['path']).resolve()
        expected=record.get('sha256',record.get('conversion',{}).get('sha256'))
        if instance.get('input_sha256') and expected!=instance['input_sha256']:
            raise ValueError('Prepared input differs from the recorded instance version')
    if not path.is_file():raise ValueError('Prepared input missing: '+str(path))
    if expected:
        with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
        if actual!=expected:raise ValueError('Prepared input checksum differs: '+str(path))
    return path


def run_directory(root,instance,label):
    if not label or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-' for c in label):
        raise ValueError('Run label must contain only letters, digits, underscores and hyphens')
    relative=Path(instance['path']).relative_to('campaigns')
    return Path(root)/'results/by-instance'/relative/'runs'/label


def save_native(path,raw):
    """Store the backend's exact JSON bytes, without rounding or relabelling it."""
    value=json.loads(raw)
    if not isinstance(value,dict) or 'status' not in value:raise ValueError('Invalid native result')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError('Refusing to overwrite a recorded run: '+str(path))
    path.write_bytes(raw.encode('utf-8'))
    return value
