# NX2navi / Triforce – Low VRAM Textures

A small tool that builds a **low-VRAM texture mod** for *The Legend of Zelda: Ocarina of Time* (Switch 2) running on
**NX2navi** or **Triforce** on PC, from **your own game files**.

Made for laptops and GPUs with little video memory (tested on an RTX 2050, 4 GB): fewer VRAM overflows, fewer
stutters and lows, for slightly softer textures up close.

> This repository contains **no game files**. The mod is generated locally from the game you own.

## How it works

For every 2D texture in `Tex/`, the tool drops the largest mip levels so the texture starts at a smaller level that the
file already contains. Nothing is re-encoded: the kept levels are byte for byte the game's own. Textures larger than
the cap (256 px for BC/uncompressed, 512 px for ASTC by default) are reduced; everything else is left untouched.

## Requirements

Python **3.14+** (for `compression.zstd`). Easiest is the Python that ships with the launcher:

- Triforce: `%LOCALAPPDATA%\Programs\Triforce\tools\python\python.exe`
- NX2navi: the `python.exe` bundled with NX2navi

## Usage

Point the script at the game folder (the one with `romfs/`):

```powershell
# Triforce (unpacked romfs/Tex)
& "$env:LOCALAPPDATA\Programs\Triforce\tools\python\python.exe" shrink.py "$env:USERPROFILE\Games\Triforce"

# NX2navi (romfs/romfs.bin + index.json)
python shrink.py "C:\Users\<you>\AppData\Local\Programs\NX2navi\game"
```

The mod is written to `<game>/mods/LowVRAM_Textures/romfs`. Enable it in the game's Mods menu, then restart the game.

Options:

| Option | Default | Meaning |
|---|---|---|
| `--name` | `LowVRAM_Textures` | mod folder name |
| `--cap` | `256` | largest side kept for BC / uncompressed textures |
| `--cap-astc` | `512` | largest side kept for ASTC textures |
| `--workers` | CPU count − 2 | parallel processes |
| `--limit` | `0` | only the first N textures (quick test) |

Lower caps (e.g. `--cap 128`) save more VRAM but look blurrier.

## Uninstall

Disable the mod in the Mods menu, or delete `<game>/mods/LowVRAM_Textures`.

## Tips for low-end GPUs (Triforce)

- Texture detail **Low** in the Graphics tab stacks with this mod.
- If DLSS shimmers, raise Render resolution (Quality) before anything else; the GPU is rarely the bottleneck.
- Close browsers / Discord overlays while playing: they eat VRAM.

## License

MIT for the scripts in this repository. *The Legend of Zelda* is a trademark of Nintendo; this project is not affiliated
with Nintendo, NX2navi or Triforce.
