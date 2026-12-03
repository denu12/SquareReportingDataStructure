"""Recreate the recorded square/cube inputs from unchanged prepared disk inputs."""
import argparse
import hashlib
import json
from pathlib import Path
from convert_disk_case import convert

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    inputs=parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--disk-root',type=Path,help='Disk repository containing data/')
    inputs.add_argument('--disk-data-root',type=Path,help='External prepared disk campaign parent')
    parser.add_argument('--data-root',type=Path,default=ROOT/'data',help='Output campaign parent; defaults to data/')
    parser.add_argument('--campaign',help='One of the ten recorded campaign IDs')
    args=parser.parse_args()
    catalog=json.loads((ROOT/'campaigns/instances.json').read_text())
    campaigns=sorted({r['campaign'] for r in catalog})
    if args.campaign:
        if args.campaign not in campaigns:parser.error('Unknown campaign')
        campaigns=[args.campaign]
    for campaign in campaigns:
        disk_data=args.disk_data_root if args.disk_data_root is not None else args.disk_root/'data'
        original=disk_data/campaign/'campaign.json'
        source=json.loads(original.read_text())
        cases={r['id']:r for r in source['cases']}
        target=args.data_root/campaign;target.mkdir(parents=True,exist_ok=True)
        rows=[]
        for instance in (r for r in catalog if r['campaign']==campaign):
            case=cases[instance['case']]
            path=(original.parent/case['path']).resolve(strict=True)
            dest=target/'prepared'/(instance['case']+'.bin')
            if not dest.resolve().is_relative_to((target/'prepared').resolve()):
                raise ValueError('Unsafe original instance ID')
            dest.parent.mkdir(parents=True,exist_ok=True)
            checksum,count=convert(path,dest,instance['dimension'],case)
            if instance.get('input_sha256') and checksum!=instance['input_sha256']:
                raise ValueError('Converted input differs from recorded square/cube instance: '+instance['case'])
            rows.append(dict(id=instance['case'],path=dest.relative_to(target).as_posix(),
                n=instance['n'],queries=count,dimension=instance['dimension'],sha256=checksum))
        manifest=dict(schema=1,name=campaign,input_format='SQUARE1',cases=rows,
            conversion='Original equal-volume conversion; no resampling',
            disk_manifest_sha256=hashlib.sha256(original.read_bytes()).hexdigest())
        (target/'campaign.json').write_text(json.dumps(manifest,indent=2)+'\n')
        print(campaign,len(rows),'unchanged square/cube inputs',flush=True)


if __name__=='__main__':main()
