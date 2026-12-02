"""Minimal reader for the BNTX texture containers of NX2navi's game files (Switch 2 "Ounce" BNTX).

Only what the shrinker needs: the texture info block (BRTI), its mip-level offsets, and a model of the block-linear
layout that predicts those offsets, so a texture is only touched when the model reproduces the file exactly.
"""
import struct

# BNTX format type (format >> 8) -> block width, block height (texels); ASTC blocks are 16 bytes
ASTC = {0x2D: (4, 4), 0x2E: (5, 4), 0x2F: (5, 5), 0x30: (6, 5), 0x31: (6, 6), 0x32: (8, 5), 0x33: (8, 6), 0x34: (8, 8),
        0x35: (10, 5), 0x36: (10, 6), 0x37: (10, 8), 0x38: (10, 10), 0x39: (12, 10), 0x3A: (12, 12)}
# BC1..BC7 -> bytes per 4x4 block
BC = {0x1A: 8, 0x1B: 16, 0x1C: 16, 0x1D: 8, 0x1E: 16, 0x1F: 16, 0x20: 16}
# uncompressed formats -> bytes per texel
PLAIN = {0x02: 1, 0x07: 2, 0x09: 2, 0x0B: 4, 0x0C: 4, 0x0E: 4, 0x0F: 4, 0x10: 4}

GOB_BYTES_X = 64   # a GOB is 64 bytes wide and 8 rows high
GOB_ROWS = 8


def fmt_block(fmt):
    """(block width, block height, bytes per block) of a BNTX format, or None when unknown."""
    t = fmt >> 8
    if t in ASTC:
        return ASTC[t] + (16,)
    if t in BC:
        return 4, 4, BC[t]
    if t in PLAIN:
        return 1, 1, PLAIN[t]
    return None


def is_astc(fmt):
    return (fmt >> 8) in ASTC


def align(v, a):
    return (v + a - 1) // a * a


def level_gobs(h, blk, bh_log2, lvl):
    """Block height in GOBs used by mip level lvl (it shrinks with small levels)."""
    yb = (max(1, h >> lvl) + blk[1] - 1) // blk[1]
    g = 1 << bh_log2
    while g > 1 and yb <= g * GOB_ROWS // 2:
        g //= 2
    return g


def level_size(w, h, blk, bh_log2, lvl):
    bw, bh, bpb = blk
    xb = (max(1, w >> lvl) + bw - 1) // bw
    yb = (max(1, h >> lvl) + bh - 1) // bh
    return align(xb * bpb, GOB_BYTES_X) * align(yb, GOB_ROWS * level_gobs(h, blk, bh_log2, lvl))


class Tex:
    """One texture of a BNTX file (offsets are file offsets)."""


def parse(x):
    """The textures of a BNTX file, or None when x is not one."""
    if x[:4] != b'BNTX':
        return None
    count = struct.unpack_from('<I', x, 0x24)[0]
    info = struct.unpack_from('<Q', x, 0x28)[0]
    out = []
    for i in range(count):
        b = struct.unpack_from('<Q', x, info + 8 * i)[0]
        t = Tex()
        t.off = b
        t.flags, t.dim, t.tile, t.swz, t.mips = struct.unpack_from('<BBHHH', x, b + 0x10)
        (t.samples, t.fmt, t.access, t.w, t.h, t.d, t.layers,
         t.bh_log2, t.layout2) = struct.unpack_from('<IIIiiiiii', x, b + 0x18)
        t.size, t.align = struct.unpack_from('<II', x, b + 0x50)
        t.texdim = struct.unpack_from('<I', x, b + 0x5C)[0]
        t.ptrs_at = struct.unpack_from('<Q', x, b + 0x70)[0]
        t.ptrs = list(struct.unpack_from('<%dQ' % t.mips, x, t.ptrs_at))
        out.append(t)
    return out


def model_ok(t):
    """True when the layout model predicts every stored mip offset of t."""
    blk = fmt_block(t.fmt)
    if not blk:
        return False
    off = 0
    for lvl in range(t.mips):
        if t.ptrs[lvl] - t.ptrs[0] != off:
            return False
        off += level_size(t.w, t.h, blk, t.bh_log2, lvl)
    return True
