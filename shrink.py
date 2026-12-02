"""Build a low-VRAM texture mod for NX2navi (The Legend of Zelda: Ocarina of Time, Switch 2) from your own game files.

For every single 2D texture of Tex/ it drops the largest mip levels, so the texture starts at a smaller level that the
file already holds: nothing is re-encoded, the kept levels are byte for byte the game's. The result goes into
<game>/mods/<name>/romfs, where NX2navi serves it in place of the original files.

    python shrink.py "C:/Users/<you>/AppData/Local/Programs/NX2navi/game"

Options: --name, --cap (BC and uncompressed textures, default 256), --cap-astc (ASTC textures, default 512),
--workers, --limit (first N textures only, for a test).
"""
import argparse
import collections
import json
import os
import struct
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bntx  # noqa: E402

try:
    from compression import zstd   # Python 3.14+, as shipped with NX2navi
except ImportError:
    sys.exit('Python 3.14 or newer is needed (use the python.exe that comes with NX2navi, see README).')

MIN_SIDE = 16
CFG = {}


def plan(t):
    """How many top levels to drop from t (0: leave it)."""
    if t.layers != 1 or t.texdim != 1 or t.dim != 2 or t.d != 1 or t.mips < 2 or t.samples != 1:
        return 0
    if not bntx.fmt_block(t.fmt) or not bntx.model_ok(t):
        return 0
    cap = CFG['cap_astc'] if bntx.is_astc(t.fmt) else CFG['cap']
    k = 0
    while max(t.w, t.h) >> k > cap and k < t.mips - 1 and min(t.w, t.h) >> (k + 1) >= MIN_SIDE:
        k += 1
    return k


def shrink(x):
    """(new file, bytes cut) or (None, 0) when the file is left as it is. The file keeps its size and layout."""
    ts = bntx.parse(x)
    if not ts or len(ts) != 1:
        return None, 0
    t = ts[0]
    k = plan(t)
    if not k:
        return None, 0
    y = bytearray(x)
    b, p0 = t.off, t.ptrs[0]
    cut = t.ptrs[k] - p0
    end = p0 + t.size
    y[p0:end] = x[p0 + cut:end] + bytes(cut)          # level k first, the freed tail zeroed
    nw, nh, nm = max(1, t.w >> k), max(1, t.h >> k), t.mips - k
    nl = bntx.level_gobs(t.h, bntx.fmt_block(t.fmt), t.bh_log2, k).bit_length() - 1
    struct.pack_into('<H', y, b + 0x16, nm)
    struct.pack_into('<ii', y, b + 0x24, nw, nh)
    struct.pack_into('<i', y, b + 0x34, nl)
    struct.pack_into('<I', y, b + 0x50, t.size - cut)
    for i in range(t.mips):
        struct.pack_into('<Q', y, t.ptrs_at + 8 * i, p0 + (t.ptrs[i + k] - t.ptrs[k]) if i < nm else p0)
    n = bntx.parse(bytes(y))[0]
    if (n.w, n.h, n.mips, n.bh_log2) != (nw, nh, nm, nl) or not bntx.model_ok(n):
        raise ValueError('layout check failed')
    return bytes(y), cut


def init(cfg):
    CFG.update(cfg)


def work(f):
    if CFG['romfs_dir']:
        with open(os.path.join(CFG['romfs_dir'], f['path']), 'rb') as r:
            raw = r.read()
    else:
        with open(CFG['romfs_bin'], 'rb') as r:
            r.seek(f['offset'])
            raw = r.read(f['size'])
    try:
        y, cut = shrink(zstd.decompress(raw))
    except Exception as e:   # a file this tool does not understand stays the game's
        return f['path'], 'error', str(e)[:80], 0
    if y is None:
        return f['path'], 'skip', '', 0
    dst = os.path.join(CFG['out'], f['path'])
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, 'wb') as o:
        o.write(zstd.compress(y, level=9))
    return f['path'], 'done', '', cut


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('game', help="NX2navi's game folder (the one holding ocarina.exe and romfs/)")
    ap.add_argument('--name', default='LowVRAM_Textures', help='mod folder name')
    ap.add_argument('--cap', type=int, default=256, help='largest side kept for BC/uncompressed textures')
    ap.add_argument('--cap-astc', type=int, default=512, help='largest side kept for ASTC textures')
    ap.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument('--limit', type=int, default=0, help='only the first N textures (test)')
    a = ap.parse_args()

    romfs = os.path.join(a.game, 'romfs')
    index, romfs_bin = os.path.join(romfs, 'index.json'), os.path.join(romfs, 'romfs.bin')
    out = os.path.join(a.game, 'mods', a.name, 'romfs')
    if os.path.isfile(index) and os.path.isfile(romfs_bin):   # NX2navi: one RomFS image and its index
        files = json.load(open(index, encoding='utf-8'))['files']
        tex = [f for f in files if f['path'].startswith('Tex/') and f['path'].endswith('.bntx.zs')]
        romfs_dir = None
    elif os.path.isdir(os.path.join(romfs, 'Tex')):   # Triforce and emulators: the RomFS unpacked into a folder
        romfs_dir = romfs
        tex = [{'path': 'Tex/' + n} for n in sorted(os.listdir(os.path.join(romfs, 'Tex'))) if n.endswith('.bntx.zs')]
    else:
        sys.exit(f'{romfs} holds neither NX2navi\'s romfs.bin nor an unpacked Tex folder: point to the game folder.')
    if a.limit:
        tex = tex[:a.limit]
    print(f'{len(tex)} texture files, output {out}')
    cfg = dict(cap=a.cap, cap_astc=a.cap_astc, romfs_bin=romfs_bin, romfs_dir=romfs_dir, out=out)
    st, saved, errs = collections.Counter(), 0, []
    with Pool(a.workers, initializer=init, initargs=(cfg,)) as p:
        for i, (path, s, msg, cut) in enumerate(p.imap_unordered(work, tex, chunksize=16), 1):
            st[s] += 1
            saved += cut
            if s == 'error' and len(errs) < 10:
                errs.append((path, msg))
            if i % 1000 == 0 or i == len(tex):
                print(f'{i}/{len(tex)}  shrunk {st["done"]}  left {st["skip"]}  errors {st["error"]}', flush=True)
    print(f'done: {st["done"]} textures shrunk, {saved // 2**20} MiB of texture data cut')
    for e in errs:
        print('  error:', *e)


if __name__ == '__main__':
    main()
