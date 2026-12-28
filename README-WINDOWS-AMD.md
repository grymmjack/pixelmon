# pixelmon on Windows + AMD

For a Windows 11 PC with a recent Radeon, such as an RX 9070 XT. **ComfyUI runs on Windows itself**, where the
graphics driver already works, and the `pixelmon` commands run in WSL and send it the work.

> **Not tested on real hardware yet.** The installer and the WSL-to-ComfyUI connection were tested against a
> stand-in ComfyUI (an NVIDIA box). Nobody has run this on a Radeon in Windows. Please report what happens.

## What you need

- Windows 11 (22H2 or newer) and a current [AMD Adrenalin driver](https://www.amd.com/en/support)
- About 40 GB free on `C:`: 18 GB of pixelmon models, 14 GB more for soundmon, and ComfyUI itself
- [7-Zip](https://www.7-zip.org/)

Everything renders on your own PC. ComfyUI's "API" or "partner" nodes are the ones that want a paid account;
pixelmon doesn't use them. Civitai, where a couple of small style files come from, sometimes asks for a free login: see
step 4.

## 1. ComfyUI on Windows

1. Download [ComfyUI_windows_portable_amd.7z](https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_amd.7z)
   and extract it to `C:\`, so you have `C:\ComfyUI_windows_portable_amd`.
2. Double-click `run_amd_gpu.bat`. When it says `To see the GUI go to: http://127.0.0.1:8188`, it works. Look for
   your card's name in the text above that.
3. Close that window. Later steps make their own start file.

If this step fails, stop here: it's between ComfyUI and your card, and nothing below will fix it.

## 2. WSL

In PowerShell **as administrator**, then restart the PC:

```powershell
wsl --install
```

Let WSL reach programs on Windows. Create `C:\Users\<you>\.wslconfig` with:

```ini
[wsl2]
networkingMode=mirrored
```

Then run `wsl --shutdown` in PowerShell and open **Ubuntu** from the Start menu. Don't install a Linux graphics driver
or ROCm in it.

## 3. pixelmon

In the Ubuntu window:

```bash
sudo apt update && sudo apt install -y git curl python3-venv python3-pip
git clone https://github.com/grymmjack/pixelmon.git ~/pixelmon
cd ~/pixelmon
./install.sh --windows-comfyui /mnt/c/ComfyUI_windows_portable_amd
```

Use exactly that option: plain `./install.sh` would build a second ComfyUI in WSL that can't see your card. This one
installs the commands, copies pixelmon's node into the Windows ComfyUI, and makes `run_pixelmon.bat` there.

## 4. Models

```bash
COMFYUI_DIR=/mnt/c/ComfyUI_windows_portable_amd/ComfyUI ./download-models.sh --klein
```

About 18 GB: SDXL and the newer FLUX.2 klein. If a Civitai file fails, make a free API key at
https://civitai.com/user/account and run it again with `CIVITAI_TOKEN=<key>` in front. Finished files are skipped.

## 5. Make something

Start `C:\ComfyUI_windows_portable_amd\run_pixelmon.bat` and leave it open. In Ubuntu, open a new window first so it
finds the commands, then:

```bash
pixelmon "a goblin warrior" --size 128
pixelmon "a knight on a bridge" --engine klein --out 320x200 --no-sprite-suffix
pixelmon-gui          # the same in a browser: http://127.0.0.1:8190
```

## soundmon too

[soundmon](https://github.com/grymmjack/soundmon) uses the same ComfyUI. Its
[Windows + AMD guide](https://github.com/grymmjack/soundmon/blob/main/README-WINDOWS-AMD.md) carries on from here.

## Not set up by this guide

Steering, depth lock and 3D need extra ComfyUI node packs and models. `--animate` finds the moving part by itself only with
PyTorch in WSL. Start with plain renders.

## Updating

```bash
cd ~/pixelmon && git pull && ./install.sh --windows-comfyui /mnt/c/ComfyUI_windows_portable_amd
```

Then restart `run_pixelmon.bat`.

## Troubleshooting

| Problem | Fix |
|---|---|
| pixelmon can't reach the server | Is `run_pixelmon.bat` open? In Ubuntu, `curl http://127.0.0.1:8189/system_stats` should answer. If not, check `.wslconfig` and run `wsl --shutdown` |
| `pixelmon: command not found` | Open a new Ubuntu window. Still missing: `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc` and open another |
| An unknown node, `PixelArtPalette` | Restart `run_pixelmon.bat`: ComfyUI loads nodes when it starts |
| Out of memory | Add `--lowvram` to the `main.py` line in `run_pixelmon.bat` |
| It renders on the CPU, or the card isn't named at startup | Update the AMD driver, then try `run_amd_gpu.bat` alone |

ComfyUI's own notes for AMD on Windows: [installation.md](https://github.com/Comfy-Org/ComfyUI/blob/master/docs/installation.md).
