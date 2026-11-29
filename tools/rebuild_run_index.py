"""Refresh the paper-facing run view; never edit native results or run experiments."""
from collections import defaultdict
import gzip
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path):return json.loads(path.read_text())


def observations(root,campaigns,geometry):
    records={}
    instance_paths={Path(row['path']).relative_to('campaigns').as_posix():row for row in read(root/'campaigns/instances.json')}
    def native_record(path,value,source):
        parts=Path(path.replace('\\','/')).parts
        if 'by-instance' not in parts or not re.fullmatch(r'repetition-\d+\.json',parts[-1]):return
        start=parts.index('by-instance')+1
        if 'runs' not in parts[start:]:return
        split=parts.index('runs',start);identity=Path(*parts[start:split]).as_posix()
        instance=instance_paths.get(identity)
        if instance is None:return
        label,algorithm=parts[split+1:split+3];rep=int(parts[-1][len('repetition-'):-len('.json')])
        key=instance['campaign'],instance['case'],algorithm,label,rep
        records[key]=dict(source_run=label,repetition=rep,record=value,source=source)
    for bundle in sorted((root/'measurements').glob('20*/current/**/*.jsonl.gz')):
        with gzip.open(bundle,'rt',encoding='utf-8') as stream:
            for line in stream:
                wrapped=json.loads(line);path=wrapped.get('path','');content=wrapped.get('content')
                if not isinstance(content,str):continue
                parts=Path(path.replace('\\','/')).parts;campaign=next((p for p in parts if p in campaigns),None)
                if 'by-instance' in parts and path.endswith('.json'):
                    native_record(path,json.loads(content),dict(bundle=bundle.relative_to(root).as_posix(),path=path))
                    continue
                if path.endswith('/jobs.jsonl'):
                    rows=(json.loads(line) for line in content.splitlines() if line.strip());final_state=False
                elif path.endswith('/final/state.json'):
                    rows=json.loads(content).get('results',[]);final_state=True
                else:continue
                for row in rows:
                    if row.get('geometry') not in (None,geometry) or row.get('repo') not in (None,geometry):continue
                    c=row.get('campaign',campaign)
                    if c not in campaigns or row.get('phase','final' if final_state else None)!='final':continue
                    a=row.get('algorithm');case=row.get('case')
                    if not a or not case:continue
                    canonical='pgm' if geometry=='square' and a=='pgm_multidimensional' else 'Morton' if geometry=='disk' and a=='MortonAutoSIMD' else a
                    run=row.get('source_run')
                    if not run:
                        if campaign in parts:
                            i=parts.index(campaign)
                            run=parts[i+1] if i+1<len(parts) and parts[i+1] not in ('jobs.jsonl','inputs.json') else (parts[i-1] if i else 'unspecified')
                        else:run=next((p for p in parts if p.startswith('_queue-')),'unspecified')
                    records[c,case,canonical,run,row.get('repetition')]=dict(source_run=run,record=row,
                        source=dict(bundle=bundle.relative_to(root).as_posix(),path=path))
    selection=root/'measurements/selections/2026-11-23/disk-2d.json.gz'
    if geometry=='disk' and selection.exists():
        with gzip.open(selection,'rt') as stream:pairs=json.load(stream)['pairs']
        for pair in pairs:
            for row in pair['rows']:
                if row['phase']!='final':continue
                records[pair['campaign'],pair['case'],pair['algorithm'],pair['run'],row.get('repetition')]=dict(
                    source_run=pair['run'],record=row,source=dict(bundle=selection.relative_to(root).as_posix(),
                    campaign=pair['campaign'],case=pair['case'],algorithm=pair['algorithm'],version=pair['version']))
    for path in (root/'results/by-instance').rglob('repetition-*.json'):
        native_record(path.relative_to(root).as_posix(),read(path),dict(path=path.relative_to(root).as_posix(),kind='native-json'))
    return records


def main():
    geometry=read(ROOT/'config/benchmark.json')['geometry']
    catalog=read(ROOT/'campaigns/instances.json');campaigns={r['campaign'] for r in catalog}
    grouped=defaultdict(lambda:defaultdict(list))
    for (c,case,a,run,rep),record in observations(ROOT,campaigns,geometry).items():
        grouped[c,case][a].append(record)
    count=0
    for instance in catalog:
        c,case=instance['campaign'],instance['case']
        value=dict(schema=1,campaign=c,case=case,geometry=geometry,
            note='Unmodified retained final records, separated by source version. Missing timings are not zero. Captures are not additional repetitions.',
            algorithms={a:sorted(rows,key=lambda x:(x['source_run'],x['record'].get('repetition',-1))) for a,rows in sorted(grouped[c,case].items())})
        path=ROOT/instance['path']/'runs/index.json'
        path.write_text(json.dumps(value,indent=2)+'\n')
        count+=sum(len(v) for v in value['algorithms'].values())
    index=read(ROOT/'campaigns/index.json');index['retained_final_records']=count
    (ROOT/'campaigns/index.json').write_text(json.dumps(index,indent=2)+'\n')
    print(json.dumps(dict(geometry=geometry,input_instances=len(catalog),retained_final_records=count)))


if __name__=='__main__':main()
