"""Read/write Multisim 14 .ms14 files.

Container (reversed from a Multisim 14.3 file):
  36 bytes  b"MSMCompressedElectronicsWorkbenchXML"
  u64 LE    total uncompressed length
  chunks    u32 LE ulen (<= 900000), u32 LE clen, PKWARE DCL stream
Payload is XML <MSMElectronicsWorkbench Schema="67">.

Multisim also opens the raw XML saved as .ms14, so the writer does not
compress.
"""
import struct
import sys

from msdecomp import explode

MAGIC = b"MSMCompressedElectronicsWorkbenchXML"


def read_ms14(path):
    d = open(path, "rb").read()
    if d.startswith(b"<?xml"):
        return d
    if not d.startswith(MAGIC):
        raise ValueError("not a .ms14")
    p = len(MAGIC)
    total, = struct.unpack_from("<Q", d, p)
    p += 8
    out = bytearray()
    while p < len(d):
        ulen, clen = struct.unpack_from("<II", d, p)
        p += 8
        chunk = explode(d[p:p + clen])
        if len(chunk) != ulen:
            raise ValueError("chunk length mismatch")
        out += chunk
        p += clen
    if len(out) != total:
        raise ValueError("total length mismatch")
    return bytes(out)


def write_ms14(xml, path):
    """Multisim 14.3 opens plain XML .ms14 (tested); its compressed loader
    rejected our literal-only DCL stream, so we never compress."""
    open(path, "wb").write(xml)


if __name__ == "__main__":
    # self-check: python ms14io.py file.ms14
    x = read_ms14(sys.argv[1])
    assert x.startswith(b"<?xml") and b"<MSMElectronicsWorkbench" in x[:200]
    print("read OK", len(x))
