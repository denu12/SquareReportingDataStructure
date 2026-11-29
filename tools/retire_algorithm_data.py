"""Remove retired algorithm observations from JSON/JSONL/CSV and export bundles.

Mixed files retain other algorithms. Original source hashes remain provenance;
edited export records receive an explicit content hash. No Git history rewrite.
"""
import argparse, collections, csv, gzip, hashlib, io, json, re
from pathlib import Path

PATTERN = re.compile(r'morton[ _(-]*simd|morton[ _(-]*blocks[ _+()-]*simd', re.I)
DROP = object()
COUNTS = collections.Counter()

def retired(value):
    return isinstance(value,str) and bool(PATTERN.search(value))

def prune(value):
    if isinstance(value,dict):
        if any(retired(value.get(k)) for k in ('algorithm','algorithm_id','name','variant','index','implementation')):
            COUNTS['algorithm_objects_removed']+=1
            return DROP
        result={}
        for key,item in value.items():
            if retired(key):
                COUNTS['algorithm_keys_removed']+=1
                continue
            if key in {'content','stdout','stderr','output'} and isinstance(item,str) and PATTERN.search(item):
                new=content(item,value.get('path',key+'.log'))
                if new is None:continue
            else:new=prune(item)
            if new is not DROP:result[key]=new
        return result
    if isinstance(value,list):
        result=[]
        for item in value:
            if isinstance(item,str) and retired(item):
                COUNTS['list_entries_removed']+=1
                continue
            new=prune(item)
            if new is not DROP:result.append(new)
        return result
    return value

def content(text, name):
    if not PATTERN.search(text):return text
    if name.endswith('.csv'):
        inp=csv.DictReader(io.StringIO(text))
        if not inp.fieldnames:return text
        rows=[];changed=False
        for row in inp:
            if any(retired(row.get(k)) for k in ('algorithm','algorithm_id','name','variant')):
                COUNTS['csv_rows_removed']+=1;changed=True
            else:rows.append(row)
        if not changed:return text
        out=io.StringIO();writer=csv.DictWriter(out,fieldnames=inp.fieldnames);writer.writeheader();writer.writerows(rows)
        return out.getvalue()
    try:
        obj=json.loads(text)
    except (ValueError,TypeError):
        lines=[];changed=False
        for line in text.splitlines(keepends=True):
            if not PATTERN.search(line):lines.append(line);continue
            try:obj=json.loads(line)
            except ValueError:
                # Text logs can otherwise leak a retired result through their stdout.
                COUNTS['text_lines_removed']+=1;changed=True;continue
            new=prune(obj)
            if new is DROP:changed=True;continue
            if new!=obj:lines.append(json.dumps(new,separators=(',',':'))+'\n');changed=True
            else:lines.append(line)
        return ''.join(lines) if changed else text
    new=prune(obj)
    if new is DROP:return None
    return json.dumps(new,indent=2)+'\n' if new!=obj else text

def write_gzip(path,rows,jsonl=True):
    with path.open('wb') as raw,gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0,compresslevel=6) as out:
        if jsonl:
            for row in rows:out.write((json.dumps(row,separators=(',',':'),ensure_ascii=False)+'\n').encode())
        else:out.write((json.dumps(rows,separators=(',',':'),ensure_ascii=False)+'\n').encode())

def snapshot(base):
    indexfile=base/'index.json';index=json.loads(indexfile.read_text());phases=[];newbundles=[]
    for bundle in index['bundles']:
        path=base/bundle['path'];kept=[];changed=False;drop_prefixes=[]
        with gzip.open(path,'rt') as inp:
            records=[json.loads(line) for line in inp if line.strip()]
        # Discover individual retired job directories from their result objects first.
        for record in records:
            if record['path'].endswith(('/result.json','/report.json')):
                try:obj=json.loads(record['content'])
                except ValueError:continue
                if isinstance(obj,dict) and retired(obj.get('algorithm')):
                    drop_prefixes.append(str(Path(record['path']).parent)+'/')
        for record in records:
            if any(record['path'].startswith(prefix) for prefix in drop_prefixes):
                COUNTS['job_artifacts_removed']+=1;changed=True;continue
            old=record['content'];new=content(old,record['path'])
            if new is None:
                COUNTS['artifacts_removed']+=1;changed=True;continue
            if new!=old:
                changed=True;record['content']=new
                record['content_sha256']=hashlib.sha256(new.encode()).hexdigest()
                record['retired_algorithm_data_removed']=True
            kept.append(record)
            if record['path'].endswith('/state.json'):
                try:s=json.loads(new)
                except ValueError:continue
                rows=s.get('results',[]) if isinstance(s,dict) else []
                if rows:phases.append(dict(source=bundle['path'].split('/')[0],path=record['path'],status=s.get('status'),rows=len(rows),outcomes=dict(collections.Counter(r.get('status','unknown') for r in rows)),algorithms=sorted({r.get('algorithm','unknown') for r in rows})))
        if changed:
            COUNTS['bundles_changed']+=1
            if not kept:path.unlink();continue
            write_gzip(path,kept)
            bundle.update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),files=len(kept),source_bytes=sum(r['original_bytes'] for r in kept),compressed_bytes=path.stat().st_size)
        newbundles.append(bundle)
    index['bundles']=newbundles;index['phases']=phases
    index['total_files']=sum(x['files'] for x in newbundles);index['total_phase_rows']=sum(x['rows'] for x in phases)
    index.setdefault('notes',[]).append('MortonSIMD family observations removed at user request on 2026-11-29. Edited records retain original source identities and carry content_sha256 for the filtered content. Aggregate run counters may describe the original capture.')
    indexfile.write_text(json.dumps(index,indent=2)+'\n')

def tree(root):
    for directory,dirs,files in __import__('os').walk(root,followlinks=False):
        dirs[:]=[d for d in dirs if d not in {'.git','inputs','data','build','workspace','prepared','target','deps','toolchains','node_modules','__pycache__'} and not d.startswith(('build-','bazel-')) and not (Path(directory)/d).is_symlink()]
        for name in files:
            p=Path(directory)/name
            if p.is_symlink():continue
            if p.suffix not in {'.json','.jsonl','.csv','.log','.txt','.stdout','.stderr','.gz'}:continue
            if p.suffix=='.gz':
                if not p.name.endswith(('.json.gz','.jsonl.gz')):continue
                try:text=gzip.open(p,'rt').read()
                except (UnicodeError,OSError):continue
                new=content(text,p.stem)
                if new is None:p.unlink();COUNTS['files_removed']+=1
                elif new!=text:
                    with p.open('wb') as raw,gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0,compresslevel=6) as out:out.write(new.encode())
                    COUNTS['files_changed']+=1
            else:
                try:text=p.read_text()
                except (UnicodeError,OSError):continue
                # A retired row's per-job directory can contain unlabeled timings.
                # Remove that directory only when an explicit retired result identifies it.
                if p.suffix=='.json' and PATTERN.search(text):
                    try:obj=json.loads(text)
                    except ValueError:obj=None
                    def jobs(value):
                        if isinstance(value,dict):
                            if retired(value.get('algorithm')):
                                if p.parent.parent.name=='jobs':yield p.parent
                                if isinstance(value.get('log'),str):
                                    log=Path(value['log'])
                                    target=log if log.is_absolute() else root.parent/log
                                    if target.parent.parent.name=='jobs':yield target.parent
                            else:
                                for v in value.values():yield from jobs(v)
                        elif isinstance(value,list):
                            for v in value:yield from jobs(v)
                    for directory in set(jobs(obj)):
                        directory=directory.resolve()
                        if directory.is_relative_to(root.resolve()) and directory.is_dir():
                            __import__('shutil').rmtree(directory);COUNTS['job_directories_removed']+=1
                    if not p.exists():continue
                new=content(text,p.name)
                if new is None:p.unlink();COUNTS['files_removed']+=1
                elif new!=text:p.write_text(new);COUNTS['files_changed']+=1

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',type=Path,action='append',default=[])
    parser.add_argument('--tree',type=Path,action='append',default=[])
    args=parser.parse_args()
    for base in args.snapshot:
        snapshot(base);print(str(base),dict(COUNTS),flush=True)
    for base in args.tree:
        tree(base);print(str(base),dict(COUNTS),flush=True)
