"""Multisim DB blob decompressor.

Blob layout (from Database.dll CCompressUtil::uncompress, reversed with REA):
  byte 0      0xAA marker
  bytes 1..4  checksum of the uncompressed data (little endian)
  bytes 5..   PKWARE DCL "implode" stream

The DCL decoder below is a Python port of Mark Adler's blast.c, altered from
the original C source (translated to Python). Original notice:

  Copyright (C) 2003, 2012, 2013 Mark Adler
  version 1.3, 24 Aug 2013

  This software is provided 'as-is', without any express or implied
  warranty.  In no event will the author be held liable for any damages
  arising from the use of this software.

  Permission is granted to anyone to use this software for any purpose,
  including commercial applications, and to alter it and redistribute it
  freely, subject to the following restrictions:

  1. The origin of this software must not be misrepresented; you must not
     claim that you wrote the original software. If you use this software
     in a product, an acknowledgment in the product documentation would be
     appreciated but is not required.
  2. Altered source versions must be plainly marked as such, and must not be
     misrepresented as being the original software.
  3. This notice may not be removed or altered from any source distribution.

  Mark Adler    madler@alumni.caltech.edu
"""
import zlib


class _Bits:
    def __init__(self, data):
        self.data, self.pos, self.buf, self.cnt = data, 0, 0, 0

    def bits(self, need):
        val, cnt = self.buf, self.cnt
        while cnt < need:
            if self.pos >= len(self.data):
                raise ValueError("input exhausted")
            val |= self.data[self.pos] << cnt
            self.pos += 1
            cnt += 8
        self.buf, self.cnt = val >> need, cnt - need
        return val & ((1 << need) - 1)


def _construct(rep):
    # rep: run-length coded code lengths (blast.c format)
    length = []
    for b in rep:
        length += [b & 15] * ((b >> 4) + 1)
    count = [0] * 14
    for l in length:
        count[l] += 1
    offs = [0] * 14
    for i in range(1, 13):
        offs[i + 1] = offs[i] + count[i]
    symbol = [0] * len(length)
    for s, l in enumerate(length):
        if l:
            symbol[offs[l]] = s
            offs[l] += 1
    return count, symbol


def _decode(bits, h):
    count, symbol = h
    code = first = index = 0
    for l in range(1, 14):
        code |= bits.bits(1) ^ 1  # codes are stored bit-inverted
        c = count[l]
        if code < first + c:
            return symbol[index + (code - first)]
        index += c
        first = (first + c) << 1
        code <<= 1
    raise ValueError("bad code")


_LITLEN = [11, 124, 8, 7, 28, 7, 188, 13, 76, 4, 10, 8, 12, 10, 12, 10, 8, 23, 8,
           9, 7, 6, 7, 8, 7, 6, 55, 8, 23, 24, 12, 11, 7, 9, 11, 12, 6, 7, 22, 5,
           7, 24, 6, 11, 9, 6, 7, 22, 7, 11, 38, 7, 9, 8, 25, 11, 8, 11, 9, 12,
           8, 12, 5, 38, 5, 38, 5, 11, 7, 5, 6, 21, 6, 10, 53, 8, 7, 24, 10, 27,
           44, 253, 253, 253, 252, 252, 252, 13, 12, 45, 12, 45, 12, 61, 12, 45,
           44, 173]
_LENLEN = [2, 35, 36, 53, 38, 23]
_DISTLEN = [2, 20, 53, 230, 247, 151, 248]
_BASE = [3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264]
_EXTRA = [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]
_LITCODE, _LENCODE, _DISTCODE = _construct(_LITLEN), _construct(_LENLEN), _construct(_DISTLEN)


def explode(data):
    s = _Bits(data)
    lit = s.bits(8)
    if lit > 1:
        raise ValueError("bad literal flag")
    dictbits = s.bits(8)
    if not 4 <= dictbits <= 6:
        raise ValueError("bad dictionary size")
    out = bytearray()
    while True:
        if s.bits(1):
            symbol = _decode(s, _LENCODE)
            length = _BASE[symbol] + s.bits(_EXTRA[symbol])
            if length == 519:
                break  # end of stream
            symbol = 2 if length == 2 else dictbits
            dist = (_decode(s, _DISTCODE) << symbol) + s.bits(symbol) + 1
            if dist > len(out):
                raise ValueError("distance too far")
            for _ in range(length):  # byte-by-byte: overlapping copies allowed
                out.append(out[-dist])
        else:
            out.append(_decode(s, _LITCODE) if lit else s.bits(8))
    return bytes(out)


def uncompress(blob):
    if len(blob) <= 5 or blob[0] != 0xAA:
        raise ValueError("not a Multisim compressed blob")
    out = explode(blob[5:])
    return out, int.from_bytes(blob[1:5], "little")


if __name__ == "__main__":
    import sys
    out, chk = uncompress(open(sys.argv[1], "rb").read())
    print(len(out), hex(chk), hex(zlib.crc32(out)), out[:200])
