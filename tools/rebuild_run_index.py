"""Refresh the paper-facing run view; never edit native results or run experiments."""
from collections import defaultdict
import gzip
import json
import re
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def read(path):return json.loads(path.read_text())


def write_json(path,value):
    """Replace derived views atomically; tolerate short Windows sharing locks."""
    data=(json.dumps(value,indent=2)+'\n').encode()
    temporary=path.with_name(path.name+'.pending')
    for attempt in range(20):
        try:
            if path.exists() and path.read_bytes()==data:return
            temporary.write_bytes(data)
            temporary.replace(path)
            return
        except OSError as exc:
            if exc.errno not in (13,22) or attempt==19:raise
            time.sleep(0.1)
        finally:
            temporary.unlink(missing_ok=True)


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
    def ingest_bundle(bundle):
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
    deferred=[]
    snapshots={p.parent.name:read(p).get('overrides_reviewed_selection',False)
               for p in (root/'measurements').glob('20*/index.json')}
    for bundle in sorted((root/'measurements').glob('20*/current/**/*.jsonl.gz')):
        date=bundle.relative_to(root/'measurements').parts[0]
        if snapshots.get(date):deferred.append(bundle)
        else:ingest_bundle(bundle)
    selection=root/'measurements/selections/2026-11-23/disk-2d.json.gz'
    if geometry=='disk' and selection.exists():
        with gzip.open(selection,'rt') as stream:pairs=json.load(stream)['pairs']
        for pair in pairs:
            for row in pair['rows']:
                if row['phase']!='final':continue
                records[pair['campaign'],pair['case'],pair['algorithm'],pair['run'],row.get('repetition')]=dict(
                    source_run=pair['run'],record=row,source=dict(bundle=selection.relative_to(root).as_posix(),
                    campaign=pair['campaign'],case=pair['case'],algorithm=pair['algorithm'],version=pair['version']))
    for bundle in deferred:ingest_bundle(bundle)
    for path in (root/'results/by-instance').rglob('repetition-*.json'):
        native_record(path.relative_to(root).as_posix(),read(path),dict(path=path.relative_to(root).as_posix(),kind='native-json'))
    return records


def describe_current(profile, rows):
    """Choose only the declared implementation, including pending/failed results."""
    result=dict(profile)
    selected=[w['record'] for w in rows if w['source_run']==profile.get('source_run')]
    repetitions={r.get('repetition') for r in selected}
    timed=[r for r in selected if r.get('status') in ('success','incorrect','answer_count_mismatch')
           and isinstance((r.get('result') or r).get('query_seconds'),(int,float))]
    result['recorded_repetitions']=len(repetitions)
    result['timed_repetitions']=len({r.get('repetition') for r in timed})
    result['correctness_admissions']=sorted({str(r['correctness_admission']) for r in selected if 'correctness_admission' in r})
    if profile.get('unsupported_dimension'):status='unsupported_dimension'
    elif not selected:status='pending'
    elif len(repetitions)<profile.get('expected_repetitions',3):status='partial'
    elif result['timed_repetitions']==profile.get('expected_repetitions',3):status='complete'
    elif any('timeout' in r.get('status','') for r in selected):status='complete_with_timeouts'
    elif selected and all(r['status']=='unsupported_dimension' for r in selected):status='unsupported_dimension'
    else:status='complete_with_errors'
    result['status']=status
    return result


def main():
    geometry=read(ROOT/'config/benchmark.json')['geometry']
    catalog=read(ROOT/'campaigns/instances.json');campaigns={r['campaign'] for r in catalog}
    grouped=defaultdict(lambda:defaultdict(list))
    for (c,case,a,run,rep),record in observations(ROOT,campaigns,geometry).items():
        grouped[c,case][a].append(record)
    preferred=defaultdict(dict)
    profile_file=ROOT/'config/current-result-profiles.json'
    if profile_file.exists():
        for p in read(profile_file)['profiles']:
            preferred[p['campaign'],p['case']][p['algorithm']]={k:v for k,v in p.items() if k not in ('campaign','case','algorithm')}
    count=0
    for instance in catalog:
        c,case=instance['campaign'],instance['case']
        choices=dict(preferred[c,case])
        if geometry=='disk' and instance['dimension']>8:
            choices['psi_orth']=dict(choices.get('psi_orth',{}),unsupported_dimension=True,
                reason='Native default constructor supports dimensions 2 through 8; no overrides',
                expected_repetitions=choices.get('psi_orth',{}).get('expected_repetitions',0))
        value=dict(schema=1,campaign=c,case=case,geometry=geometry,
            note='Unmodified retained final records, separated by source version. Missing timings are not zero. Captures are not additional repetitions.',
            algorithms={a:sorted(rows,key=lambda x:(x['source_run'],x['record'].get('repetition',-1))) for a,rows in sorted(grouped[c,case].items())})
        if choices:
            value['current_profiles']={a:describe_current(p,value['algorithms'].get(a,[])) for a,p in sorted(choices.items())}
            value['current_profile_policy']='Use only the declared source_run; older versions are historical. Never backfill pending, timeout or unsupported outcomes.'
        path=ROOT/instance['path']/'runs/index.json'
        write_json(path,value)
        count+=sum(len(v) for v in value['algorithms'].values())
    index=read(ROOT/'campaigns/index.json');index['retained_final_records']=count
    write_json(ROOT/'campaigns/index.json',index)
    print(json.dumps(dict(geometry=geometry,input_instances=len(catalog),retained_final_records=count)))


if __name__=='__main__':main()
