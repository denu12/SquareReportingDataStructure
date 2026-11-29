"""Golden bytes for the recorded equal-volume conversion, including domain edges."""
from pathlib import Path
import hashlib
import struct
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from convert_disk_case import convert


class OriginalConversion(unittest.TestCase):
    def test_original_square_and_cube_bytes(self):
        maximum=2**32-1
        for d,side in [(2,9),(3,8)]:
            with self.subTest(dimension=d),tempfile.TemporaryDirectory() as directory:
                source=Path(directory)/'disk.bin';destination=Path(directory)/'box.bin'
                point=struct.Struct('<'+'I'*d)
                points=[(0,)*d,(maximum,)*d]
                centers=[tuple(0 if i%2==0 else maximum for i in range(d)),(maximum,)*d]
                data=(struct.pack('<8sQQ',b'ESA2D01\0',2,2) if d==2 else struct.pack('<IQQ',d,2,2))
                data+=b''.join(point.pack(*p) for p in points)
                data+=point.pack(*centers[0])+(25).to_bytes(16,'little')
                data+=point.pack(*centers[1])+(0).to_bytes(16,'little')
                source.write_bytes(data)
                checksum,count=convert(source,destination,d,dict(n=2,queries=2,sha256=hashlib.sha256(data).hexdigest()))
                low=tuple(0 if i%2==0 else maximum-side for i in range(d))
                high=tuple(x+side for x in low)
                expected=struct.pack('<8sIQQ',b'SQUARE1\0',d,2,2)
                expected+=b''.join(point.pack(*p) for p in points)
                expected+=point.pack(*low)+point.pack(*high)
                expected+=point.pack(*centers[1])*2
                self.assertEqual(destination.read_bytes(),expected)
                self.assertEqual(checksum,hashlib.sha256(expected).hexdigest())
                self.assertEqual(count,2)


if __name__=='__main__':unittest.main()
