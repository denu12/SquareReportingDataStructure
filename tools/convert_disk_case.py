"""Original equal-volume conversion, copied without algorithmic changes."""
from pathlib import Path
import hashlib,math,struct
MAX=2**32-1

def convert(src, dest, d, case, max_queries=None):
    """Copy the exact integer points; replace the ball by a volume-matched box."""
    tmp=dest.with_suffix('.tmp')
    ball_volume=math.pi if d==2 else 4*math.pi/3
    factor=ball_volume**(1/d)
    digest=hashlib.sha256()
    src_digest=hashlib.sha256() if max_queries is None else None
    with src.open('rb') as f, tmp.open('wb') as out:
        prefix=f.read(8)
        if prefix==b'ESA2D01\0':
            dim=2;rest=f.read(16);n,q=struct.unpack('<QQ',rest)
        else:
            rest=f.read(12);dim,n,q=struct.unpack('<IQQ',prefix+rest)
        if d!=dim or n!=case['n'] or q!=case['queries']:
            raise ValueError(f'Manifest/header mismatch: {src}')
        if src_digest:src_digest.update(prefix+rest)
        count=q if max_queries is None else min(q,max_queries)
        def write(b):out.write(b);digest.update(b)
        write(struct.pack('<8sIQQ',b'SQUARE1\0',d,n,count))
        left=n*d*4
        while left:
            b=f.read(min(left,4*1024*1024))
            if not b:raise ValueError(f'Truncated points: {src}')
            left-=len(b);write(b)
            if src_digest:src_digest.update(b)
        entry=struct.Struct('<'+'I'*d+'QQ'); corner=struct.Struct('<'+'I'*d)
        selected=iter(range(q) if count==q else [i*(q-1)//max(1,count-1) for i in range(count)])
        next_query=next(selected,None)
        for j in range(q):
            b=f.read(entry.size)
            if len(b)!=entry.size:raise ValueError(f'Truncated query: {src}')
            if src_digest:src_digest.update(b)
            if j!=next_query:continue
            next_query=next(selected,None)
            *center,low,high=entry.unpack(b)
            side=min(MAX,round(factor*math.sqrt(low+(high<<64))))
            lo=tuple(min(MAX-side,max(0,x-side//2)) for x in center)
            write(corner.pack(*lo));write(corner.pack(*(x+side for x in lo)))
        if f.read(1):raise ValueError(f'Trailing bytes: {src}')
    if src_digest:
        expected=case.get('sha256') or case.get('conversion',{}).get('sha256')
        if not expected or src_digest.hexdigest()!=expected:raise ValueError(f'Original checksum mismatch: {src}')
    tmp.replace(dest)
    return digest.hexdigest(), count
