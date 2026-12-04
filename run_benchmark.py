#!/usr/bin/env python3
"""Browse or run campaign → suite → configuration → instance → timed runs.

No input is generated implicitly. Existing low-level backends and result payloads
are retained. Preview is the default; measurement requires --execute and --run.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import sysconfig
import tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'tools'))
from benchmark_layout import select,resolve_input,run_directory,save_native
from square_validation import header as square_header,adversarial_fixture,shape_errors,validate_batches


def geometry():return json.loads((ROOT/'config/benchmark.json').read_text())['geometry']


def algorithms(dimension):
    if geometry()=='square':
        from run_theater import BACKENDS
        return [a for a,(_,dims) in BACKENDS.items() if dimension in dims]
    from workloads import STATIC,STATIC_3D,DIMENSIONAL
    sys.path.insert(0,str(ROOT/'tools/esa'))
    from importlib.util import spec_from_file_location,module_from_spec
    spec=spec_from_file_location('esa_support',ROOT/'tools/esa/run.py');m=module_from_spec(spec);spec.loader.exec_module(m)
    return [a for a in (STATIC if dimension==2 else STATIC_3D if dimension==3 else DIMENSIONAL)
            if m.supported(a,{'dimension':dimension},dimension==2)]


def command(algorithm,dimension,case,temporary,build,bench=True):
    if geometry()=='square':
        from run_theater import executable
        return [str(executable(build,algorithm)),str(case),algorithm]+(['--bench'] if bench else [])
    from benchmark_backend import resolve
    return resolve(ROOT,algorithm,dimension,case,temporary,bench)


def make_fixture(path,dimension,count=8):
    """Tiny close points avoid constructing an enormous dense grid in validation."""
    points=[tuple((1<<31)+i*256+j*512 for j in range(dimension)) for i in range(count)]
    queries=1 if points else 0
    pack=struct.Struct('<'+'I'*dimension)
    with path.open('wb') as out:
        if geometry()=='square':out.write(struct.pack('<8sIQQ',b'SQUARE1\0',dimension,len(points),queries))
        else:out.write(struct.pack('<IQQ',dimension,len(points),queries))
        for point in points:out.write(pack.pack(*point))
        if not queries:return
        if geometry()=='square':
            out.write(pack.pack(*([1<<31]*dimension)));out.write(pack.pack(*([(1<<31)+65536]*dimension)))
        else:
            out.write(pack.pack(*points[0]));out.write((dimension*65536**2).to_bytes(16,'little'))


def launch(cmd,timeout,env):
    process=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                             start_new_session=True,env=env)
    try:out,err=process.communicate(timeout=timeout)
    except (subprocess.TimeoutExpired,KeyboardInterrupt):
        if os.name=='posix':
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        else:process.kill()
        process.communicate();raise
    return process.returncode,out,err


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--campaign');p.add_argument('--suite');p.add_argument('--configuration');p.add_argument('--instance')
    p.add_argument('--input',type=Path,help='Explicit original prepared input; checksum checked for catalog instances')
    p.add_argument('--dimension',type=int,default=2,help='Dimension for a standalone input or startup check')
    p.add_argument('--algorithms',nargs='+');p.add_argument('--run');p.add_argument('--execute',action='store_true')
    p.add_argument('--startup-check',action='store_true',help='Launch real backends on a tiny validation input, not a paper measurement')
    p.add_argument('--startup-points',type=int,default=8,help='Validation fixture size (0 tests loading/empty-input startup only)')
    p.add_argument('--timeout',type=float,default=180);p.add_argument('--cpu',type=int,default=1)
    p.add_argument('--backend',choices=['systemd','process'],default='systemd',help='Process mode is for local validation; production uses native systemd limits')
    p.add_argument('--repetitions',type=int,default=3);p.add_argument('--build',type=Path,default=ROOT/'build')
    p.add_argument('--report',type=Path,help='Write startup verification evidence')
    args=p.parse_args()
    if args.repetitions<1 or args.timeout<=0:p.error('Repetitions and timeout must be positive')
    if not 0<=args.startup_points<=128:p.error('Startup fixture must contain between 0 and 128 points')
    rows=select(ROOT,args.campaign,args.suite,args.configuration,args.instance) if args.campaign or not (args.execute or args.startup_check) else []
    if args.campaign and not rows:p.error('No input instance matches the selection')
    if not args.execute and not args.startup_check:
        print(json.dumps(dict(geometry=geometry(),instances=len(rows),campaigns=sorted({r['campaign'] for r in rows}),
            suites=sorted({(r['campaign'],r['suite']) for r in rows}),
            paths=[r['path'] for r in rows],preview=True),indent=2));return 0
    if args.execute and not args.run:p.error('--execute requires a fresh --run label')
    if sys.platform!='linux':p.error('Execute on Linux or WSL; previews are portable')
    if args.cpu is not None:os.sched_setaffinity(0,{args.cpu})
    if args.report and any(args.report.resolve().is_relative_to(ROOT/name) for name in ('campaigns','measurements')):
        p.error('Validation reports belong outside recorded campaigns and measurement archives')
    env=dict(os.environ)
    if geometry()=='disk':
        env['PYTHONPATH']=str(ROOT/'src/third_party/esa2026')+os.pathsep+sysconfig.get_path('purelib')+os.pathsep+env.get('PYTHONPATH','')
        env['LD_LIBRARY_PATH']=str(ROOT/'bin/lib')+':'+env.get('LD_LIBRARY_PATH','')
        env['SFC_ESA_LIBRARY']=str(ROOT/'bin/esa2d/libsfc_esa2026.so')
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','RAYON_NUM_THREADS','PARLAY_NUM_THREADS'):env[key]='1'
    if not args.campaign:
        if not args.startup_check and not args.input:p.error('Select a campaign or supply --input')
        rows=[dict(campaign='standalone',case='standalone',dimension=args.dimension,path='campaigns/standalone/input-instances/standalone')]
    evidence=[];failed=False;admission_cache={}
    for instance in rows:
        d=instance['dimension'];names=args.algorithms or algorithms(d)
        unknown=set(names)-set(algorithms(d))
        if unknown:p.error('Unsupported algorithm/dimension selection: '+', '.join(sorted(unknown)))
        with tempfile.TemporaryDirectory(prefix='reporting-run-') as directory:
            temporary=Path(directory)
            destination=run_directory(ROOT,instance,args.run) if args.execute and not args.startup_check else None
            if destination is not None and destination.exists():
                record=dict(campaign=instance['campaign'],case=instance['case'],dimension=d,status='instance_unavailable',detail='Run label already exists for this input instance; retained unchanged')
                evidence.append(record);failed=True;print(json.dumps(record),flush=True);continue
            try:
                if args.startup_check:
                    case=temporary/'fixture.bin';make_fixture(case,d,args.startup_points)
                elif instance['campaign']=='standalone':case=args.input.resolve()
                else:case=resolve_input(ROOT,instance,args.input)
                expected=square_header(case) if geometry()=='square' and not args.startup_check else None
                if expected is not None and expected['dimension']!=d:raise ValueError('Selected dimension differs from original input')
            except (OSError,ValueError,struct.error,KeyError,StopIteration) as exc:
                record=dict(campaign=instance['campaign'],case=instance['case'],dimension=d,status='instance_unavailable',detail=str(exc),timings_recorded=False)
                evidence.append(record);failed=True;print(json.dumps(record),flush=True)
                if destination is not None:
                    destination.mkdir(parents=True)
                    (destination/'unavailable.json').write_text(json.dumps(record,indent=2)+'\n')
                continue
            instance_records=[];admissions={}
            if expected is not None:
                # The native oracle checks tiny adversarial inputs outside all
                # measured workload intervals. Failed admission is a flag, not
                # a reason to discard timings or skip later candidates.
                fixture=temporary/'adversarial.bin';fixture_info=adversarial_fixture(fixture,d)
                for algorithm in names:
                    key=(algorithm,d)
                    if key not in admission_cache:
                        cmd=command(algorithm,d,fixture,temporary,args.build,False)
                        result=dict(command=cmd,fixture=fixture_info,passed=False)
                        try:
                            binary=Path(cmd[0]);result['binary_sha256']=hashlib.file_digest(binary.open('rb'),'sha256').hexdigest()
                            rc,out,err=launch(cmd,min(args.timeout,30),env)
                            payload=json.loads(out)
                            if not isinstance(payload,dict):raise ValueError('Adversarial result is not an object')
                            errors=shape_errors(payload,fixture_info)
                            if payload.get('algorithm')!=algorithm:errors.append('native algorithm identity differs from selected backend')
                            if rc or payload.get('status')!='success' or payload.get('verified') is not True:errors.append('native exhaustive oracle did not pass')
                            if payload.get('m')!=fixture_info['expected_reported_points']:errors.append('adversarial count differs from independent integer scan')
                            result.update(returncode=rc,native_result=payload,stderr_tail=err[-2000:],errors=errors,passed=not errors)
                        except (OSError,ValueError,subprocess.TimeoutExpired) as exc:result.update(detail=str(exc),status='timeout' if isinstance(exc,subprocess.TimeoutExpired) else 'error')
                        admission_cache[key]=result
                    admissions[algorithm]=admission_cache[key]
            if destination is not None:
                destination.mkdir(parents=True)
                (destination/'run.json').write_text(json.dumps(dict(schema=1,run=args.run,
                    campaign=instance['campaign'],case=instance['case'],dimension=d,
                    original_input_sha256=hashlib.file_digest(case.open('rb'),'sha256').hexdigest(),
                    algorithms=names,repetitions=args.repetitions,timeout_seconds=args.timeout,
                    cpu=args.cpu,workers=1,execution_backend=args.backend,
                    correctness_admission='external_adversarial_oracle_then_scheduled_scan_counts' if expected is not None else 'validation_only',
                    native_payload_policy='byte-identical native JSON; checks stored in protocol.json'),indent=2)+'\n')
            for algorithm in names:
                for repetition in range(1 if args.startup_check else args.repetitions):
                    valid=False
                    cmd=command(algorithm,d,case,temporary,args.build,True)
                    result_file=temporary/'result.json'
                    if result_file.exists():result_file.unlink()
                    if not args.startup_check and args.backend=='systemd':
                        cmd=['systemd-run','--user','--quiet','--wait','--pipe','--collect',
                             '--property=CPUAffinity='+str(args.cpu),'--property=MemoryMax=64G',
                             '--property=MemorySwapMax=0','--property=RuntimeMaxSec='+str(args.timeout),*cmd]
                    try:
                        rc,out,err=launch(cmd,args.timeout,env)
                        # The inherited Bazel entry point writes JSON to the
                        # supplied result file rather than stdout. Keep its bytes.
                        if not out.strip() and result_file.exists():out=result_file.read_text()
                        payload=json.loads(out) if out.strip() else {}
                        valid=isinstance(payload,dict) and 'status' in payload
                        good=rc==0 and valid and payload['status']=='success'
                        if valid and destination is not None:save_native(destination/algorithm/('repetition-'+str(repetition)+'.json'),out)
                        record=dict(algorithm=algorithm,dimension=d,repetition=repetition,returncode=rc,status=payload.get('status','error') if isinstance(payload,dict) else 'error',
                            command=cmd,native_result=payload,stderr_tail=err[-2000:])
                        if not args.startup_check and out:print(out,end='' if out.endswith('\n') else '\n',flush=True)
                    except (OSError,subprocess.TimeoutExpired,ValueError) as exc:
                        good=False;record=dict(algorithm=algorithm,dimension=d,repetition=repetition,status='timeout' if isinstance(exc,subprocess.TimeoutExpired) else 'error',detail=str(exc),command=cmd)
                    if destination is not None and not (destination/algorithm/('repetition-'+str(repetition)+'.json')).exists():
                        # Preserve unsuccessful attempts as explicit outcomes;
                        # never manufacture build/query timings for them.
                        save_native(destination/algorithm/('repetition-'+str(repetition)+'.json'),json.dumps(record)+'\n')
                    if not args.startup_check and not valid:print(json.dumps(record),flush=True)
                    evidence.append(record);instance_records.append(record);failed|=not good
                    if args.startup_check:print(json.dumps(record),flush=True)
            if expected is not None:
                protocol=validate_batches(instance_records,expected,admissions)
                failed|=not protocol['passed']
                for record,check in zip(instance_records,protocol['checks']):record['external_validation']=check
                if destination is not None:(destination/'protocol.json').write_text(json.dumps(protocol,indent=2)+'\n')
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(dict(validation_only=args.startup_check,algorithms=len(evidence),passed=not failed,records=evidence),indent=2)+'\n')
    return int(failed)


if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError) as exc:raise SystemExit(str(exc))
