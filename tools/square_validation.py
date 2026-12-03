"""External checks for square timings; native measurement JSON is never edited."""
import hashlib
from pathlib import Path
import struct


def header(path):
    with Path(path).open('rb') as stream:
        magic,dimension,n,queries=struct.unpack('<8sIQQ',stream.read(28))
    if magic!=b'SQUARE1\0' or dimension not in (2,3):
        raise ValueError('Expected an original 2D/3D SQUARE1 workload')
    expected=28+4*dimension*n+8*dimension*queries
    if Path(path).stat().st_size!=expected:raise ValueError('Square workload length differs from its header')
    return dict(dimension=dimension,n=n,queries=queries)


def adversarial_fixture(path,dimension):
    """Closed integer boxes: duplicates, zero widths, empty answers and U32 edges."""
    maximum=(1<<32)-1
    points=[(value,)*dimension for value in (0,0,1,2,(1<<31)-1,1<<31,maximum-1,maximum)]
    points += [tuple(maximum if mask&(1<<axis) else 0 for axis in range(dimension))
               for mask in range(1<<dimension)]
    boxes=[((low,)*dimension,(high,)*dimension) for low,high in
           [(0,0),(maximum,maximum),(0,maximum),(1,2),(1,1),
            ((1<<31)-1,1<<31),(4,5),(0,(1<<31)-1),(1<<31,maximum)]]
    corner=tuple(maximum if axis%2 else 0 for axis in range(dimension))
    boxes.append((corner,corner))
    with Path(path).open('wb') as stream:
        stream.write(struct.pack('<8sIQQ',b'SQUARE1\0',dimension,len(points),len(boxes)))
        for point in points:stream.write(struct.pack('<'+'I'*dimension,*point))
        for low,high in boxes:
            stream.write(struct.pack('<'+'I'*dimension,*low))
            stream.write(struct.pack('<'+'I'*dimension,*high))
    total=sum(all(low[axis]<=point[axis]<=high[axis] for axis in range(dimension))
              for low,high in boxes for point in points)
    return dict(name='closed-integer-boundaries-v1',dimension=dimension,n=len(points),
                queries=len(boxes),expected_reported_points=total,
                sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def shape_errors(payload,expected):
    if not isinstance(payload,dict):return ['native result is not an object']
    errors=[]
    # Native square schema's m is total answers, not the number of queries.
    for field,wanted in [('dimension',expected['dimension']),('n',expected['n']),('queries',expected['queries'])]:
        actual=payload.get(field)
        if type(actual) is not int or actual!=wanted:errors.append(field+' differs from workload header')
    if type(payload.get('m')) is not int or payload['m']<0:errors.append('m is not a nonnegative integer answer total')
    elif payload['m']>expected['n']*expected['queries']:errors.append('m exceeds all-points-for-all-queries bound')
    return errors


def validate_batches(records,expected,admissions):
    """Compare counts after timing, using the already scheduled exact Scan batch."""
    scan=[]
    for record in records:
        payload=record.get('native_result')
        if (record['algorithm']=='scan' and record.get('returncode')==0
            and isinstance(payload,dict) and payload.get('status')=='success'
            and not shape_errors(payload,expected)):scan.append(payload['m'])
    reference=scan[0] if scan and len(set(scan))==1 and admissions.get('scan',{}).get('passed') else None
    checks=[]
    for record in records:
        raw=record.get('native_result')
        errors=shape_errors(raw,expected)
        payload=raw if isinstance(raw,dict) else {}
        if payload.get('algorithm')!=record['algorithm']:errors.append('native algorithm identity differs from selected backend')
        if record.get('returncode')!=0 or payload.get('status')!='success':errors.append('timed attempt did not complete successfully')
        if reference is None:errors.append('no consistent successful scheduled Scan reference')
        elif type(payload.get('m')) is int and payload['m']!=reference:errors.append('answer count differs from scheduled Scan reference')
        admission=admissions[record['algorithm']]
        if not admission['passed']:errors.append('adversarial admission did not pass; timing retained')
        checks.append(dict(algorithm=record['algorithm'],repetition=record['repetition'],
                           status='passed' if not errors else 'flagged',errors=errors,
                           observed_reported_points=payload.get('m')))
    return dict(schema=1,scope='external checks; native timing JSON preserved byte-for-byte',
                workload=expected,reference=dict(algorithm='scan',reported_points=reference,
                successful_repetitions=len(scan),status='available' if reference is not None else 'unavailable'),
                admissions=admissions,checks=checks,passed=bool(checks) and all(c['status']=='passed' for c in checks),
                repetition_policy='Attempt every requested repetition, including after timeout or mismatch',
                screening_policy='All explicitly selected candidates are timed; no historical screen-selection policy is inferred')
