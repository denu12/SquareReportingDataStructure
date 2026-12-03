"""Refresh the paper-facing run view; never edit native results or run experiments."""
from collections import defaultdict
import gzip
import hashlib
import json
import re
import time
from pathlib import Path
from measurement_bundles import read_bundle
from retire_algorithm_data import retired

ROOT=Path(__file__).resolve().parents[1]


def read(path):return json.loads(path.read_text())


def reviewed_final_selections(root):
    """The published higher-D selections do not embed an original queue label.

    Name the selection artifact itself as the source; never invent that label.
    Its rows remain unmodified, and current case profiles can supersede them.
    """
    directory=root/'measurements/selections/2026-11-23'
    if not (directory/'index.json').exists():return
    index=read(directory/'index.json')
    for name in ('higherdim-indexicon.jsonl.gz','higherdim-snn.jsonl.gz'):
        if name not in index:continue
        packed=(directory/name).read_bytes();entry=index[name]
        if hashlib.sha256(packed).hexdigest()!=entry['sha256']:raise ValueError('Reviewed selection hash mismatch: '+name)
        content=gzip.decompress(packed)
        if hashlib.sha256(content).hexdigest()!=entry['uncompressed_sha256']:raise ValueError('Reviewed selection content hash mismatch: '+name)
        seen=set()
        for line in content.decode('utf-8').splitlines():
            row=json.loads(line)
            if row.get('phase')!='final' or retired(row.get('algorithm','')):continue
            if row.get('geometry') not in (None,'disk') or row.get('dimension',3)<3:
                raise ValueError('Wrong geometry/dimension in reviewed higher-dimensional selection: '+name)
            key=row['campaign'],row['case'],row['algorithm'],row['repetition']
            if key in seen:raise ValueError('Duplicate final in reviewed selection: '+str(key))
            seen.add(key)
            yield directory/name,'published-selection:2026-11-23:'+name,row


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
        if retired(algorithm):return
        key=instance['campaign'],instance['case'],algorithm,label,rep
        records[key]=dict(source_run=label,repetition=rep,record=value,source=source)
    def ingest_bundle(directory, entry):
        bundle=directory/entry['path']
        with __import__('io').StringIO(read_bundle(directory,entry).decode('utf-8')) as stream:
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
                    if not a or not case or retired(a):continue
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
    # The index, not a directory glob, defines the published capture. Shared
    # controllers and multipart bundles must not silently disappear.
    for index_path in sorted((root/'measurements').glob('20*/index.json')):
        snapshot=read(index_path)
        for entry in snapshot.get('bundles',[]):
            if entry['path'].split('/')[0] not in ('current','historical','disk-followup'):
                continue  # Tuning, validation and duplicate earlier exports are not primary campaign observations.
            if snapshot.get('overrides_reviewed_selection'):deferred.append((index_path.parent,entry))
            else:ingest_bundle(index_path.parent,entry)
    selection=root/'measurements/selections/2026-11-23/disk-2d.json.gz'
    if geometry=='disk' and selection.exists():
        with gzip.open(selection,'rt') as stream:pairs=json.load(stream)['pairs']
        for pair in pairs:
            if retired(pair['algorithm']):continue
            for row in pair['rows']:
                if row['phase']!='final':continue
                records[pair['campaign'],pair['case'],pair['algorithm'],pair['run'],row.get('repetition')]=dict(
                    source_run=pair['run'],record=row,source=dict(bundle=selection.relative_to(root).as_posix(),
                    campaign=pair['campaign'],case=pair['case'],algorithm=pair['algorithm'],version=pair['version']))
    if geometry=='disk':
        for path,label,row in reviewed_final_selections(root):
            if row['campaign'] not in campaigns:continue
            records[row['campaign'],row['case'],row['algorithm'],label,row['repetition']]=dict(source_run=label,record=row,
                source=dict(bundle=path.relative_to(root).as_posix(),kind='reviewed-final-selection',
                    source_run_note='Selection artifact identity; original queue label is not embedded in its rows'))
    for directory,entry in deferred:ingest_bundle(directory,entry)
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
