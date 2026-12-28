# pixelmon — pixel-art sprite generator (NVIDIA · AMD · CPU)

Generate game-ready pixel-art sprites from a text prompt with **one command**,
using ComfyUI + Stable Diffusion XL + the *Pixel Art XL* LoRA. Setup
**auto-detects your GPU** — NVIDIA (CUDA), AMD (ROCm), or CPU — and configures
itself. Built and battle-tested on an **AMD Radeon RX 6600** (Debian 13, ROCm);
see [GPU support](#gpu-support-nvidia--amd--cpu) for the NVIDIA path.

```bash
pixelmon "a fierce dragon"                     # full-quality sprite
pixelmon "a goblin" -n 8 --fast                # 8 quick variations
pixelmon "a knight" --palette PICO-8 --size 32 --transparent
```

<p>
  <img src="examples/knight.png" width="180" alt="knight sprite">
  <img src="examples/wizard-endesga.png" width="180" alt="wizard sprite, ENDESGA-32 palette">
  <img src="examples/portrait-dosrpg.png" width="180" alt="DOS CRPG portrait, dosrpg style">
  <img src="examples/spider-1.png" width="150" alt="spider sprite">
</p>

*(`pixelmon "a knight in armor"` · `--palette ENDESGA-32` · `--style dosrpg` (Ultima/Wasteland portrait) · `"a spider"`)*

## Features

**Making pictures**
- **Pixel art that's really pixel art**: SDXL + the Pixel Art XL LoRA (or any LoRA you pick), then a
  true downscale to the size you ask for (`--size`, `--out` up to 4096), palette-locked and cleaned up.
- **A second engine, FLUX.2 klein** (`--engine klein`): follows long prompts (who, where, doing what), draws
  better, 4 steps; each picture in a palette made for it (`--colors`). See [Engines](#engines--sdxl-or-flux2-klein---engine).
- **Game portraits that move** (`--portrait wasteland --animate blink,smoke`): the small EGA / VGA portraits of old
  role-playing games. Or make a picture you have blink, talk and smoke (`--animate-from`).
- **Layers** (`--layers "the knight, the gate"`): lifts things off a picture and paints what was behind, saved as a
  layered DRAW / Photoshop / Krita / GIMP file plus a parallax GIF.
- **Paint out, paint in** (`--paint-out scene.png --mask leftover.png`): takes away what you marked and paints what was
  behind it, or paints something new there (`--paint-in`). Every other pixel stays as it is.
- **Maps from depth** (`--maps-from scene.png --maps-depth`): height, normal, roughness and AO for lighting a
  scene, a face or a sprite in a game, with a GIF of a lamp going round it.
- **56 bundled palettes** (PICO-8, NES, ENDESGA-32, DawnBringer, EGA, C64, Game Boy…), a custom hex
  palette, or **an old sprite's own colours** (`--palette-from`). Perceptual (OKLab) colour matching.
- **13 dithers** (Bayer 2–16, clustered, Floyd-Steinberg, Jarvis, Stucki, Atkinson, Sierra…) with an
  amount; **despeckle**, **1-px outlines**, **pixel-art angles** on DRAW's grids (pixel, square,
  diagonal, isometric, hex, triangle), and **grid snapping** for extra-crisp edges (`--snap-pixels`).
- **Style guides** (`--style`): 38 tested looks, from hardware (8bit, Game Boy, EGA, Wasteland) to
  game styles (Dead Cells, Stardew, Zelda, Undertale, Darkest Dungeon…), combined freely.
- **Art mode** (`--art`): full-resolution paintings and wallpapers (up to 4K), optionally tinted and
  dithered to a palette. **Raw** mode keeps the LoRA's own picture.
- **Transparent sprites** and **cut-outs** (BiRefNet) that **fit an old sprite's footprint**, so a
  game's sprites can be remade at exactly the same size and ground line (`--cutout`, `--fit-to`).
- **Seamless tiles** (`--tile`, either or both axes), **fill frame** for tiny sprites, `--fast` LCM
  previews, locked seeds, steps / CFG / sampler / scheduler / checkpoint.
- **🧱 Textures** (`--surface`): material swatches for 3D models — the surface square on, evenly lit, on a
  photographic checkpoint; `--flatten` evens out the light, `--maps` (or `--maps-from` for pictures you
  have) adds **height, normal, roughness and AO** maps that tile with the picture.
- **🗂 Contact sheets** (`--sheet`): every picture of a run on one page, seed under each.
- **🔍 JPEG repair and upscaling** (`--upscale`, `--repair`): any picture or folder through
  [OpenModelDB](https://openmodeldb.info/?t=jpeg) models — remove JPEG blocks and ringing, enlarge 2x / 4x,
  or restore a big scan at its own size. `--fix-jpeg sprites.jpg --pixel-art` turns a JPEG of pixel art
  back into clean flat pixels at its own size. `./download-models.sh --upscale` fetches a tested set,
  `--openmodeldb ID` any other.

**Steering and editing**
- **Image steering** (IPAdapter) toward reference pictures, with strength, weight type and a start/end window.
- **Depth lock** (`--depth`): keep a reference's camera angle and geometry, the prompt sets the rest.
- **img2img** (`--init`, `--denoise`), and **⚗ Lab**: turn any picture into pixel art with ControlNet,
  adjust it first (brightness, contrast, posterize, crop…), and **inpaint** part of it — paint the mask
  or rough in colours, select / move / transform, layered `.draw` / `.ora` / `.psd` input.
- **🧬 Evolve** variations of any result; **sweeps** of one setting side by side at the same seed;
  a **combo sweep** that renders once and applies every grid × dither × amount.
- **🏃 Sprite animation** (`--moves`, `--effect`): walk, run, idle, attack, hurt, death and jump cycles of
  one character, posed by stick-figure skeletons, in 1, 4 or 8 directions, side-on or top-down; turnarounds
  (`--moves stand --directions 8`); looping fire, explosions, sparkles and smoke. Strip PNGs + GIFs.
- **Animation** (experimental): looping portrait-gesture GIFs, Wasteland style — only a masked part
  (found by words: "the cigar") moves.

**3D**
- **Models from a picture** (`--mesh`, Hunyuan3D 2) as `.glb`, or built straight from its outline
  (`--shape extrude` / `lathe`) for clean low-poly props; **textured** models with a UV map
  (`--texture`), **low-poly** versions (`--lowpoly`), Blender previews.
- **Turnarounds** (`--turnaround`): rotation sprites from a picture or a model, each view painted to match.

**Lists, games and the farm**
- **Batches** (`--batch`, `--batch-file`): a game's whole sprite list (`key | style | size | prompt`),
  each file named by key, resumable (`--skip-existing`).
- **Render farm**: fan jobs across several GPUs (`--server gpubox,local`), NVIDIA, AMD (ROCm),
  Apple Silicon or CPU; setup auto-detects the GPU. `--list-servers` shows who's up and able.
- `--dry-run`, `--print-graph` and `--show-prompt` show exactly what would be sent.

**The GUI (`pixelmon-gui`)**
- **The whole tool in a browser**: every setting on one form, with the exact `pixelmon …` command
  under RENDER (COPY CLI), a **setup check** that catches settings that fight each other, hover help
  from `--help`, and the [settings atlas](docs/settings-atlas.html) and [3D guide](docs/3d-guide.html).
- **Presets** in folders, each with a sample picture: 65 factory ones (scenes, sprites, CGA, Tandy,
  C64, ZX, Game Boy, Apple II, a demo of every style), plus game assets: **GAME TEXTURES** (64 px
  walls, floors, ceilings that tile; doors, paintings, posters, banners, stained glass),
  **GAME TEXTURES HD** (512 px tiling materials with height / normal / rough / AO maps) and
  **GAME ANIMATION** (🎞 Animate presets: platformer heroes and enemies, 4-way RPG walkers, an 8-way
  turnaround, fire / explosion / smoke / sparkle effects, portraits that blink, talk and smoke), and **KLEIN** (36 presets
  for the FLUX.2 klein engine: scenes, old machines, sprites, icons, portraits, layers, maps, characters that move);
  import/export as `.zip`.
- **Gallery** with search, filter chips, ★ ratings, **Load** / **Again**, and backups;
  **Queue** with live progress, logs and real cancelling on the GPU.
- **🎚 Sets**: N takes per sprite beside the one the game has now — pick, flag, re-roll, then
  **export picks** into the game folder (replaced files are backed up first).
- **🔎 Find** pictures that look like one you drop; **🔬 Analyze** compares pictures against a
  reference (difference mask, shared loupe, histograms, unique colours) and exports them as layers
  of a PSD, XCF, DRAW or ORA file.
- **📌 Corkboard**: mood boards of images collected from anywhere, sent to steering in one click.
- **Open in** DRAW, Kaleidotron, GIMP, Aseprite, Krita, Blender, your file manager… from any image
  or folder; **Browse…** on every path; folders outside home when you allow them.
- Shares ComfyUI, the render farm and its conventions with [soundmon](https://github.com/grymmjack/soundmon),
  the same tool for sound.

## Screenshots

| | |
|:-:|:-:|
| ![Presets: 208 presets in folders, each with a sample picture](docs/screenshots/pixelmon-presets.png) | ![Gallery: searched for "village", filter chips, palettes and actions on each card](docs/screenshots/pixelmon-gallery.png) |
| **Presets** — the form on the left, presets with sample pictures on the right | **Gallery** — search, filter chips, each render's palette, Load / Again |
| ![Analyze: two dwarf portraits compared against a reference with a difference mask and loupe](docs/screenshots/pixelmon-analyze.png) | ![Gallery with the corkboard open beside it](docs/screenshots/pixelmon-corkboard.png) |
| **🔬 Analyze** — compare takes against a reference, export them as layers | **📌 Corkboard** — boards of images collected from anywhere |
---

## Platform setup guides

Pick your machine — each is a self-contained walkthrough:

| Platform | Guide |
|---|---|
| **Linux + AMD (ROCm)** | [README-LINUX-AMD-ROCM.md](README-LINUX-AMD-ROCM.md) |
| **Linux + NVIDIA (CUDA)** | [README-LINUX-NVIDIA.md](README-LINUX-NVIDIA.md) |
| **Windows + NVIDIA (WSL2)** | [README-WINDOWS-NVIDIA.md](README-WINDOWS-NVIDIA.md) |
| **Windows + AMD** (new, not yet tested on a Radeon) | [README-WINDOWS-AMD.md](README-WINDOWS-AMD.md) |
| **macOS (Apple Silicon / MPS)** | [README-MACOS-APPLE-SILICON.md](README-MACOS-APPLE-SILICON.md) |
| **Multi-GPU render farm** | [README-RENDER-FARM.md](README-RENDER-FARM.md) |
| **Let friends draw with your pixelmon** (a password-protected link) | [README-FRIENDS.md](README-FRIENDS.md) |

`install.sh` auto-detects your GPU, so the core is the same everywhere
(`./install.sh` → `./download-models.sh` → `pixelmon "…"`); the guides just cover
each platform's quirks (drivers, networking, persistence). Mixed fleets work great
together — see [Render farm](#render-farm--fan-jobs-across-multiple-gpus).

---

## What this is

A thin, friendly CLI (`pixelmon`) over a local **ComfyUI** server, plus a custom
ComfyUI node (`pixelart_palette`) that turns the model's output into a true,
small, palette-locked sprite. You type a prompt; you get a PNG. The visual
node-graph is handled behind the scenes.

**The single most important lesson:** real pixel art needs a model *trained on
pixel art*. A general model (SD 1.5 / SDXL base) downscaled just looks like a
crushed photo. The **Pixel Art XL LoRA on SDXL** is what makes it genuinely
sprite-shaped — see [Lessons learned](#lessons-learned-the-gotchas).

---

## GPU support (NVIDIA · AMD · CPU)

`install.sh` and `launch-comfyui.sh` **auto-detect the GPU vendor** and configure
the matching PyTorch wheel + launch flags — the same repo runs on any of these
with no flags. The CLI itself (`pixelmon.py`, `animate.py`) is vendor-agnostic: it
talks to ComfyUI over HTTP and runs CLIPSeg on CPU, so only those two setup
scripts are GPU-specific.

| Vendor | PyTorch | Launch config applied |
|---|---|---|
| **NVIDIA (CUDA)** | `cu124` wheel | none — ComfyUI auto-manages VRAM (12 GB+ runs SDXL fully loaded) |
| **AMD (ROCm), RX 6000** | `2.5.1+rocm6.2` | `HSA_OVERRIDE_GFX_VERSION=10.3.0` · `render` group · `--lowvram` |
| **AMD (ROCm), RX 7000 / 9000** (untested) | `rocm7.2` wheel | `render` group (RX 7600: `HSA_OVERRIDE_GFX_VERSION=11.0.0`) |
| **CPU** | cpu wheel | `--cpu` (works, but very slow) |

Detection: `nvidia-smi` present → NVIDIA; `/dev/kfd` present → AMD ROCm; else CPU.
Override with `PIXELMON_GPU=nvidia|amd|cpu`; pick an interpreter with `PYTHON=python3.11`.

### Tested / target machines

| | GPU | OS · stack | Notes |
|---|---|---|---|
| **Dev box** (battle-tested) | AMD Radeon RX 6600 (Navi 23, **gfx1032**, 8 GB) | Debian 13 · ROCm 6.2 · torch 2.5.1+rocm6.2 · Py 3.10 · 62 GB RAM | needs the gfx1032→gfx1030 override + `render` group + `--lowvram` |
| **NVIDIA box** (port target) | NVIDIA Titan Xp (**Pascal**, 12 GB) | Debian 12 · CUDA | no override / group / lowvram needed |

Other AMD cards likely work too: `amd-gpu.sh` picks the settings by card, and an
`HSA_OVERRIDE_GFX_VERSION` you set yourself always wins.

### Performance note

Raw SDXL speed tracks the GPU's **fp16 throughput**, not its age or VRAM. Measured
on the two machines above — one 128px sprite (SDXL + Pixel-Art-XL, 25 steps, warm):

| GPU | per sprite |
|---|---|
| AMD RX 6600 (RDNA2, 8 GB) | ~49 s |
| NVIDIA Titan Xp (Pascal, 12 GB) | ~66 s |

The newer RDNA2 card is ~1.35× faster here — Pascal has weak native fp16. An older
big-VRAM card's edge is **headroom** (runs SDXL fully loaded, bigger batches/res)
and **stability** (CUDA, no ROCm driver hangs), not throughput. Benchmark your own:
`pixelmon "a dragon" --size 128` and read the `all done in …s` line (use a fresh
`--seed` each run — identical prompts hit ComfyUI's cache and report ~0s).

### Running on an NVIDIA box

Simplest model: run pixelmon **on** the NVIDIA machine (everything local — no
network or filesystem plumbing). With the NVIDIA driver installed so `nvidia-smi`
works:

```bash
sudo apt install -y python3.11-venv git          # if needed (Debian 12)
git clone https://github.com/grymmjack/pixelmon.git ~/pixelmon
cd ~/pixelmon && ./install.sh                     # auto-detects nvidia → CUDA wheel
./download-models.sh --all                        # every model (or no flag = core only)
# confirm CUDA actually sees the card:
~/ComfyUI/.venv/bin/python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
~/launch-comfyui.sh                               # banner should read "NVIDIA CUDA (…)"
pixelmon "a fierce dragon"
```

> **Pascal caveat (Titan Xp = sm_61).** Current PyTorch still ships Pascal kernels.
> If the `torch.cuda` check above ever errors about an unsupported architecture,
> pin an older CUDA wheel — swap `cu124` → `cu121` on the torch line in `install.sh`.

**Keep it running headless.** A ComfyUI you start over SSH gets killed when the
session ends — unless you (a) enable lingering once so your processes survive
logout, and (b) run it under `tmux`:

```bash
loginctl enable-linger "$USER"
tmux new-session -d -s comfy '~/launch-comfyui.sh 2>&1 | tee ~/comfyui.log'
# watch it:   tmux attach -t comfy        (detach: Ctrl-b then d)
# or the GUI: http://<gpu-host-ip>:8188   (ComfyUI shows live generation progress)
```

### Render from another machine (`--server`)

Once ComfyUI is up on the GPU box, drive it from **any other machine** on the LAN —
pixelmon submits over HTTP and **fetches the results back to you** (no NFS/SSHFS):

```bash
pixelmon "a dragon" --server 192.168.1.50            # raw host (defaults to :8188)
pixelmon "a dragon" --server http://192.168.1.50:8188
pixelmon "a dragon" --server gpubox                  # a named alias (below)
```

Name your machines in **`servers.json`** (copy `servers.example.json`) so you can
use short aliases — it's gitignored, so your IPs stay out of the repo:

```json
{ "_default": "gpubox", "local": "http://127.0.0.1:8188", "gpubox": "http://192.168.1.50:8188" }
```

**`"_default"`** is where renders go when you don't pass `--server` (an alias, host/URL or
comma-list farm; leave it out for `local`). `$PIXELMON_SERVER` works too, and beats `"_default"`. The remote box just needs ComfyUI + models running;
the client only needs this repo (no GPU/torch). Results land in your local
`~/ComfyUI/output/pixelmon/` (or wherever `--output-to` points). The `pixelmon`
wrapper only starts a local ComfyUI when the target **is** this machine's default one
(`127.0.0.1:8188`, the `local` alias, or a farm list that includes it) — never for a remote
box, another local port, `--version`, `--help`, the `--list-*` flags or `--dry-run`.
With no target at all pixelmon uses the `local` alias, so pointing `"local"` at another
address in `servers.json` moves the default everywhere.

Before sending work, pixelmon **checks the server has what the render needs** — every
node, every node input (an outdated `pixelart_palette` on a farm box would silently
ignore `--thin-lines`, `--pixel-size`, oklab …) and every model file (checkpoint,
LoRAs, ControlNets, IPAdapter, BiRefNet) — and says what to run if not (`provision it:
./download-models.sh --lab`, `update its pixelmon … then restart its ComfyUI`).
`pixelmon --list-servers [your usual flags]` shows every box: up or down, its GPU, its
queue, and whether it can render that command. `--no-check` skips the check.

If ComfyUI rejects a request anyway, the error names the node and the input
(`node 15 (LoraLoader): Value not in list: lora_name …`). A server that breaks
(the `model_size` / `is_dynamic` errors that fail every prompt until a restart) is
restarted with its `"_restart"` command from `servers.json` when it has one, and the
render is sent again once it's back.

**Stopping a run cleans up after it.** Ctrl-C, the GUI's Cancel (SIGTERM) or any early
exit takes *this run's* queued prompts off every server's queue and interrupts the one
rendering — only if it's ours, so a shared ComfyUI keeps rendering soundmon's, the
GUI's or another pixelmon's work. A job that fails is reported (`✗ [3/8] … — the
node's error`) and the batch carries on; pixelmon exits non-zero if any job produced
nothing.

### Render farm — fan jobs across multiple GPUs

Pass `--server` a **comma-list** and pixelmon turns into a render farm: it spreads
the work across every box and fetches all results back to you.

```bash
pixelmon --batch "bat,skeleton,spider" -n 30 --server rtx,titan,local
#   -> 90 sprites fanned across 3 GPUs; all land in your local output
```

It uses **dynamic dispatch** — each GPU is handed its next job the moment it goes
free, so faster cards automatically do more (no manual balancing) and nobody idles.
Unreachable boxes are skipped, and so are boxes missing a model or an up-to-date node
(with the command that fixes them). If a box stops answering for 20 s mid-run its job
goes to another; a job that fails is tried once more **on another box**; a box that
fails 2 jobs in a row is dropped (a broken box fails fast, frees up first and would
otherwise eat the queue). The run exits non-zero if any job produced nothing.
Throughput scales ~linearly with the number of boxes. (Each ComfyUI still runs one
job at a time, so parallelism = number of boxes.) More in [README-RENDER-FARM.md](README-RENDER-FARM.md).

> **Windows + NVIDIA?** See **[README-WINDOWS-NVIDIA.md](README-WINDOWS-NVIDIA.md)**
> for the WSL2 setup (GPU passthrough + the networking needed to join the farm).

---

## Quickstart (already installed)

```bash
pixelmon "a cute slime monster"     # generate (auto-starts the server)
pixelmon --help                     # friendly, colorized help — all options
pixelmon --list-palettes            # available palettes
```

Output PNGs land in `~/ComfyUI/output/pixelmon/`:
- `*_sprite_*.png` — the **true-size** sprite (e.g. real 128×128) — your game asset
- `*_preview_*.png` — an **enlarged** copy to eyeball easily — only with `--preview`
- `*_painting_*.png` — the model's own **full-size** picture, before any pixel step — only with `--keep-painting`

The seed is in every filename, so to make a full-quality version of a fast draft
you liked, just re-run that seed:
```bash
pixelmon "a dragon" --fast            # prints e.g. seed=12345
pixelmon "a dragon" --seed 12345      # same dragon, full quality
```

---

## Install from scratch

Everything pixelmon needs, start to finish. Steps 1–3 are all a single machine needs; step 5
is for rendering on a second, faster GPU box.

**1. Get the code and build the engine**
```bash
git clone https://github.com/grymmjack/pixelmon.git ~/pixelmon
cd ~/pixelmon
./install.sh
```
`install.sh` clones ComfyUI into `~/ComfyUI`, builds its Python venv with the right PyTorch for
your GPU, installs OpenCV, the IPAdapter node and the pixel-snapper, links pixelmon's node and
commands into place (`pixelmon`, `pixelmon-gui`), and copies the shipped preset folders
(`presets/`, with their images) into `~/pixelmon-gallery/gui-presets/`. It's safe to re-run.

**2. Download the models**
```bash
./download-models.sh --list     # what you have / what's missing
./download-models.sh            # core: SDXL + the style LoRAs              (~7.9 GB)
./download-models.sh --all      # + LAB, steering, klein, Juggernaut XL …  (~40 GB)
```
Pick groups with `--lab`, `--steer`, `--depth`, `--juggernaut`, `--klein` instead of `--all`. Files you already have are
skipped. If a Civitai download asks for a login, make a free key at civitai.com (Account → API
keys) and run `CIVITAI_TOKEN=<key> ./download-models.sh`.

| Group | File (in `~/ComfyUI/models/…`) | Size | Used by |
|---|---|---|---|
| core | `checkpoints/sd_xl_base_1.0.safetensors` — [SDXL base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) | 6.9 GB | everything |
| core | `loras/pixel-art-xl.safetensors` — [Pixel Art XL](https://huggingface.co/nerijs/pixel-art-xl) | 171 MB | pixel art (the default LoRA), most style guides |
| core | `loras/lcm-lora-sdxl.safetensors` — [LCM-LoRA SDXL](https://huggingface.co/latent-consistency/lcm-lora-sdxl) | 394 MB | `--fast`, LAB live preview |
| core | `loras/dosegafx.safetensors` — [EGA retro style](https://civitai.com/models/290771) | 82 MB | the `dosega` style |
| core | `loras/retro-game-art.safetensors` — [Retro Game Art](https://civitai.com/models/553027) | 218 MB | the `r3tr0` style |
| core | `loras/pixelartredmond.safetensors` — [PixelArtRedmond](https://huggingface.co/artificialguybr/PixelArtRedmond) | 163 MB | the `pixelartredmond` style |
| `--lab` | `controlnet/controlnet-union-sdxl-promax.safetensors` — [ControlNet union](https://huggingface.co/xinsir/controlnet-union-sdxl-1.0) | 2.4 GB | LAB convert, `--control`, "keep shape & direction" |
| `--lab` | `unet/sdxl-inpainting-0.1.fp16.safetensors` — [SDXL inpainting](https://huggingface.co/diffusers/stable-diffusion-xl-1.0-inpainting-0.1) | 5.1 GB | LAB edits that paint something new, `--inpaint-model` |
| `--steer` | `ipadapter/ip-adapter-plus_sdxl_vit-h.safetensors` — [IP-Adapter](https://huggingface.co/h94/IP-Adapter) | 848 MB | Steering tab, evolve, `--steer` |
| `--steer` | `clip_vision/CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` | 2.5 GB | the image encoder for IP-Adapter |
| `--depth` | `controlnet/controlnet-depth-sdxl-1.0.safetensors` — [ControlNet depth SDXL](https://huggingface.co/diffusers/controlnet-depth-sdxl-1.0) | 2.5 GB | Steering tab depth lock, `--depth` |
| `--depth` | `background_removal/birefnet.safetensors` — [BiRefNet](https://huggingface.co/ZhengPeng7/BiRefNet) | 444 MB | `--depth-mask-bg` |
| `--juggernaut` | `checkpoints/juggernautXL_v9.safetensors` — [Juggernaut XL v9](https://huggingface.co/RunDiffusion/Juggernaut-XL-v9) | 6.6 GB | optional alternative checkpoint (⚙ Advanced) |
| `--klein` | `diffusion_models/flux-2-klein-4b-fp8.safetensors` — [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8) | 4.1 GB | `--engine klein` |
| `--klein` | `loras/pixelart_klein4b.safetensors` — [pixel-art LoRA for klein](https://huggingface.co/adirik/pixel-art-lora-flux.2-klein-4B) | 370 MB | `--engine klein`, pixel art |
| `--klein` | `text_encoders/qwen_3_4b_fp8_mixed.safetensors` ([Qwen3 4B](https://huggingface.co/Comfy-Org/z_image_turbo)), `vae/flux2-vae.safetensors` | 5.9 GB | `--engine klein` |
| automatic | Depth Anything V2 (via [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux)) | ~1.3 GB | `--depth`; fetched on first use |
| automatic | CLIPSeg ([CIDAS/clipseg-rd64-refined](https://huggingface.co/CIDAS/clipseg-rd64-refined)) | ~600 MB | LAB "select by words", `--animate`; fetched on first use |

The GUI only offers what the render server actually has: LoRAs, checkpoints, ControlNet,
IPAdapter and inpainting models are read live from ComfyUI, so a missing group just means that
feature's menu is empty.

**3. Render**
```bash
pixelmon "a fierce dragon" --no-open     # the CLI
pixelmon-gui                             # the web GUI → http://127.0.0.1:8190
```
Both render on `local` (this machine's ComfyUI, port 8188) unless told otherwise, and `pixelmon`
starts that ComfyUI by itself the first time it's needed (~15 s; log in `~/ComfyUI/server.log`).
To keep it running yourself, use `~/launch-comfyui.sh`. On **AMD/ROCm**, log out and back in once
first (so the `render` group sticks).

**4. Your own LoRAs (optional)**
The `ega-art-v2` and `dosart-vga` LoRAs in the GUI's LoRA list were trained on a private art
collection and aren't downloadable. Any SDXL LoRA works: drop the `.safetensors` into
`~/ComfyUI/models/loras/` (on the render server) and it appears in the LoRA menu. To give it a
trigger word, default strength and palette in the GUI, add it to `gui/presets.json`.

**5. A separate render server (optional)**
Run steps 1–2 on the GPU box and start ComfyUI there with `~/launch-comfyui.sh` (it listens on the
network). On your desk machine, copy `servers.example.json` to `servers.json` and name the box:
```json
{ "local": "http://127.0.0.1:8188", "gpubox": "http://192.168.1.50:8188" }
```
Then `pixelmon … --server gpubox` renders there. For the GUI, pick `gpubox` in 🛠 Setup ›
**Render server** (the default is `local`). Model files live on the render server, so run
`download-models.sh` there. Details: [render farm guide](README-RENDER-FARM.md).

> **GPU auto-detection.** `install.sh` and `launch-comfyui.sh` detect your card —
> **NVIDIA (CUDA)**, **AMD (ROCm)**, or **CPU** — and configure the matching
> PyTorch wheel and launch flags automatically. The `render`-group + HSA-override
> + `--lowvram` steps are **AMD-only**; NVIDIA skips them. Force a vendor with
> `PIXELMON_GPU=nvidia|amd|cpu`, and pick an interpreter with `PYTHON=python3.11`.
> Per-OS guides: [Linux AMD](README-LINUX-AMD-ROCM.md) · [Linux NVIDIA](README-LINUX-NVIDIA.md) ·
> [Windows NVIDIA (WSL2)](README-WINDOWS-NVIDIA.md) · [macOS Apple Silicon](README-MACOS-APPLE-SILICON.md)

---

## Usage

Run `pixelmon --help` for the full, colorized list. The essentials:

| Flag | What it does | Default |
|---|---|---|
| `-n, --number N` | how many to make, each a different seed | `1` |
| `--size N\|WxH` | square `N` (128 = sharpest), or non-square `WxH` e.g. `32x48` for tall character sprites | `128` |
| `--palette NAME` | `none` (model's colors), `random` (a different one per image), one of **56 bundled** (PICO-8, DAWNBRINGER-16, ENDESGA-32, NES, …, `--list-palettes`), or `Custom` | `none` |
| `--engine NAME` | the image model: `sdxl`, or `klein` (FLUX.2 klein 4B) — see [Engines](#engines--sdxl-or-flux2-klein---engine) | `sdxl` |
| `--colors N` | with no `--palette`: draw the picture in its own N best colours (dither works with it); 0 = keep every colour | 32 with klein, else 0 |
| `--style NAMES` | append proven style guide(s), comma-separated (e.g. `geometric,detailed`) — `--list-styles` | — |
| `--batch "a,b,c"` | round-robin subjects, one of each per pass, each into its own folder (`-n` = how many of each) | — |
| `--batch-file FILE` | a sprite list, one per line: `key \| prompt` (or `key \| style \| size \| prompt`); files are named by key — see [Batches](#batches--organizing-output) | — |
| `--skip-existing` | with `--batch`/`--batch-file`/`-n`: only make the takes that aren't there yet (resume a stopped list) | off |
| `--palette-from IMG` | lock to a reference picture's own colours: all of them up to 64 (pixel art), else its 32 main colours — the GUI's pick; `--palette-max N` caps it | — |
| `--out N\|WxH` | exact final canvas size, up to 4096 (sampling still follows `--size`, which defaults to `--out`); also forces the size with `--snap-pixels`. Pixel art past 1024 is made at 1/2–1/16 of the size and enlarged by exactly that factor (crisp square pixels) | `--size` |
| `--art` | digital art instead of pixel art — see [Art mode](#art-mode---art) | off |
| `--raw` | the LoRA's own full-res picture: same prompt + LoRA as a pixel render, no downscale / palette / cleanup | off |
| `--palette-strength F` | with `--art` and a `--palette`: how far colors move toward the palette, 0–1 (1 = exact palette colors) | `0.6` |
| `--post-sweep SPEC` | render **once**, then save every combination of post-processing settings — e.g. `'angle_grid=pixel,hex;dither=none,bayer4;dither_amount=0.5,1'` (fields: `angle_grid`, `dither`, `dither_amount`, `pixel_angles`, `thin_lines`, `despeckle`, `palette`); ~1–2 s per picture after the render | — |
| `--snap-pixels` | snap to a perfect grid with the [pixel-snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper) — extra crisp (picks its own grid; add `--out` for an exact size) | off |
| `--snap-method M` | `--snap-pixels` engine: `unfake` finds the grid the model really drew and reduces it to `--out` (sharpest); `snapper` = pixel-snapper | `unfake` |
| `--fit-subject` | **fill frame**: crop the full-res render to its subject before shrinking, so tiny sprites (16–32 px) spend their pixels on the subject, not the background | off |
| `--color-match M` | how the palette lock picks each pixel's nearest color: `oklab` (perceptual: keeps hue and lightness as the eye sees them) or `redmean` (the pre-1.9 RGB approximation) | `oklab` |
| `--init IMG` / `--denoise F` | img2img: start from a picture (keeps its composition; `--denoise` 0–1 = how much changes). Without `--size`/`--out` the result takes the picture's shape (a 320×200 screen → 128×80) | — / `0.6` |
| `--depth IMG` | **depth lock**: keep a reference's camera angle + geometry, the prompt sets the rest — see [Depth lock](#depth-lock--camera-angle--geometry-from-a-reference---depth) | — |
| `--despeckle N` | after the palette lock, recolor stray same-color islands of ≤ N px (removes speckle noise); 0 = off | `2` (0 with klein) |
| `--transparent` | cut out the background → transparent PNG | off |
| `--cutout` | cut the subject out with BiRefNet (a background-removal model on the render server); copes with any background — see [Cut-outs](#cut-outs--remake-a-games-sprites-at-the-same-size---cutout---fit-to) | off |
| `--cutout-key [TOL]` | with `--cutout`, also keep anything further than TOL from the background colour (parts as grey as the backdrop) | off (34 when given) |
| `--fit-to OLD.png` | fit the cut-out into an old picture's footprint: same width-or-height, centred, standing on the same line; implies `--cutout` | — |
| `--fit-scale N` | `--fit-to` canvas = the old picture's size × N | 4 with `--art`/`--raw`, 1 for pixel art |
| `--mesh IMG` | make a 3D model (`.glb`) of the picture's subject with Hunyuan3D 2, plus a Blender preview — see [3D](#3d-models-turnarounds-and-low-poly---mesh---turnaround---lowpoly) | — |
| `--turnaround SRC` | rotation sprites from a picture (or a `.glb/.gltf/.obj/.stl/.ply/.fbx` model): N views, each painted to match | — |
| `--angles N` / `--elev DEG` | `--turnaround`: how many views around the model / camera height above eye level | 8 / 0 |
| `--shape SPEC` | build the model straight from the picture's outline instead of Hunyuan3D: `extrude[:DEPTH[,SHARE:DEPTH…]]` (its outline pushed out DEPTH × its width; boxes 0.5–0.8, guns 0.08, cards 0.04) or `lathe[:SEGMENTS]` (spun round its middle: barrels, tanks, jars). A clean, solid low-poly model wearing the picture, crisp, as `NAME_textured.glb` (+ `.gltf`/`.bin`/`_texture.png`); no render server | off |
| `--shape-grid N` | `--shape`: cells across the outline (8–256); fewer = blockier, fewer triangles | 64 |
| `--lowpoly FACES` | also make a faceted low-poly model of about FACES faces; a turnaround renders and paints that one | off |
| `--texture` | also make a clean, **textured** model: quads, a UV map and the picture baked into a texture (`NAME_textured.glb`, plus `.gltf`/`.bin`/`_texture.png` to paint) — about 6000 quads, or `--lowpoly FACES` flat shaded | off |
| `--texture-size PX` / `--texture-elev DEG` | `--texture`: the texture's size (256–8192) / how far above the subject the picture was seen from (0–80) | 1024 up to 1500 faces, else 2048 / guessed (0, 30 or 55) |
| `--blender CMD` | how to run Blender (3D) | `$PIXELMON_BLENDER`, `blender`, the `org.blender.Blender` flatpak, or a usual install folder |
| `--tile [x\|y]` | **seamless tileable texture**: the model and VAE wrap at the edges (circular padding) and the pixel pass filters across them, so the result repeats with no seam (both axes, or just `x` / `y`). Drops the sprite wording and adds an edge/object negative. Also saves a 3×3 `_tiled_` preview for checking seams. Needs the updated `pixelart_palette` nodes on the render server | off |
| `--preview` | also save an enlarged, zoomed-in PNG (else only the true-size sprite) | off |
| `--keep-painting` | also save the model's full-size painting (`*_painting_*.png`) next to the pixel art, to shrink or touch up yourself | off |
| `--output-to DIR` / `--move-to-dirs` / `--create-dirs` | where finished files go — see [Batches](#batches--organizing-output) | — |
| `--dither [NAME]` | dither between palette colors: `bayer2/4/8/16`, `clustered`, `floyd-steinberg`, `jarvis`, `stucki`, `burkes`, `sierra`, `sierra2`, `sierra-lite`, `atkinson` (bare = floyd-steinberg) | off |
| `--dither-amount F` | dither strength 0..1 | `0.75` |
| `--exact-prompt` | send the prompt and `--negative` word for word: no added prefix/suffix, style guides or default negative (the GUI's ✎ edit the full prompt) | off |
| `--show-prompt` | print the exact positive + negative prompts sent to the model (after styles and pixelmon's additions) | off |
| `--no-sprite-suffix` | don't append `game sprite, simple flat colors, solid background` (automatic when the prompt contains `scene background`) | off |
| `--fast` | LCM mode: ~5× faster (8 steps), slightly softer | off |
| `--server NAME\|host` | render on a remote ComfyUI (alias from `servers.json`, or `host[:port]`/URL); results fetched back over HTTP — see [Render from another machine](#render-from-another-machine---server) | `servers.json` `"_default"`, else local |
| `--seed N` | lock / repeat a result | random |
| `--steps`, `--cfg` | refinement steps / prompt adherence | 25 / 7 (klein: 4 / —) |
| `--lora-strength N` | how strongly to pixelate | 1.0 |
| `--custom-hex "…"` | colors for `--palette Custom` | — |
| `--dry-run` / `--print-graph` | show the jobs, prompts and destinations / print the ComfyUI API graph (JSON) — nothing is sent | — |
| `--list-servers` | every render server: up?, GPU, queue, can it render this command? | — |

### Engines — SDXL or FLUX.2 klein (`--engine`)

```bash
./download-models.sh --klein          # once, on the render box (~10.4 GB)
pixelmon "a knight holding a bridge against three trolls, storm clouds, a burning village behind" \
         --engine klein --out 320x200 --no-sprite-suffix
pixelmon "a goblin archer drawing a bow" --engine klein --size 64 --cutout
```

| | `sdxl` (default) | `klein` (FLUX.2 klein 4B) |
|---|---|---|
| Long prompts: several figures, actions, places | gets some of it | gets most of it |
| LoRAs, styles with their own LoRA, steering, depth lock, ControlNet, LAB, tiles, effects, 3D | all of it | none (refused with a message) |
| Sprite animation (`--moves`) | ~20 s a frame | ~10 s a frame, and the character stays itself far better: [how](#sprite-animation---moves---effect) |
| Negative prompt, `--cfg`, `--fast` | yes | not used: always 4 steps |
| 1024 render on an RTX 3070 8 GB | ~13 s | ~7 s; a 512×512 canvas ~30 s |

Write klein's prompt as a plain sentence. `--style` words, palettes, dither, `--cutout`, `--fit-to`, `--fit-subject`,
`--art`, `--raw`, batches and the farm work as usual. It sometimes signs a picture or adds lettering: try another seed.

Klein paints the *look* of pixels, in blocks that drift off any fixed grid. So its renders go through `--smooth cells`:
the grid's lines move onto the edges it really drew and each cell takes its main colour. With no `--palette` the
picture is then drawn in its own 32 best colours (`--colors 16` suits small sprites, 48–64 rich scenes). Both work
with SDXL too. They need this version's `custom_nodes/pixelart_palette` on the render box.

Klein also draws its outlines 2–3 px thick, in several near-blacks, so with klein **1-px outlines are on by default**:
every shade darker than 40/255 (`--thin-dark`) is thinned as outline, strokes up to 3 px (`--thin-lines`). Dark
pixels touching near-white (pupils, the edge of a glint) and a cut-out's outer outline are kept; dark areas thicker
than 3 px (shadows) are left alone. On a 320×200 scene that about doubles the 1-px outline runs. `--thin-lines 0`
keeps klein's lines as it drew them. This only tidies what klein drew: lines that are 1 px from the start would
need a klein LoRA trained on true 1:1 pixel art.

Painting at the canvas's own size (`--res 320`) doesn't give finer pixels: klein works in 16 × 16 blocks and was
trained near a megapixel, so it smudges the details and leaves parts unpainted. To shrink it yourself, take the
painting: `--raw` (the painting only) or `--keep-painting` (the painting *and* the pixel art).

### Style guides (`--style`)

Style guides are proven prompt snippets appended to your prompt to steer the
look — they live in editable `styles.json` (`--list-styles` shows all). Combine
them: `--style geometric,detailed`. The `geometric` guide is built to fight
"too tame / rounded" output — it emphasizes `(sharp angular geometric:1.3)` and
pushes *rounded, smooth, organic, blobby* into the negative prompt:

```bash
pixelmon "a spider" --style geometric           # angular, spiky
pixelmon "a hero" --style 16bit,outline          # detailed + bold outline
pixelmon "a temple" --style blasphemous           # "in the style of" a game
```
Push harder with `--lora-strength 1.3` or a higher `--cfg`. Add your own guides
by editing `styles.json` (`{"name": {"prompt": "...", "negative": "..."}}`).

**Workflow tip:** explore with `--fast`, then re-run the `--seed` you liked
*without* `--fast` for the full-quality keeper.

### Game portraits, still and moving (`--portrait`)

The small encounter portraits of old role-playing games, painted by FLUX.2 klein.

```bash
pixelmon "a raider with an eyepatch and a cigar in the mouth" --portrait wasteland --animate blink,smoke
pixelmon "a green dragon" --portrait bardstale --animate "blink; a jet of fire comes out of the mouth"
pixelmon "a stern dwarf fighter" --portrait goldbox -n 6                      # six stills to pick from
pixelmon --animate-from dwarf_s12.png --animate look,blink                    # then move the one you like
```

| Look | Size | Colours |
|---|---|---|
| `wasteland` | 96×84 | EGA, hard black shadows, bright flat backdrop |
| `bardstale` | 112×88 | EGA, glowing pink / violet / cyan light |
| `goldbox` | 88×88 | EGA, clean and flat |
| `vga` | 96×96 | its own 32 |
| `plain` | `--size` (128) | `--palette`, or its own 32 |

`--size` and `--palette` override a look's own.

**How it moves.** The portrait is painted once. For each gesture klein looks at it and paints the same picture with
one change ("the eyes are closed"); only the pixels that really changed are kept, as a layer over the portrait. So
nothing else flickers, and each gesture runs on its own clock: a blink now and then, smoke all the time.

- **Gestures:** `blink talk look smoke glow growl breathe`, several with commas. Your own words work too, with `;`
  between them: `--animate "blink; the candle flame flickers"`. Each picture is a render of about 10 s on an RTX 3070
  (blink 1, smoke 2, talk 2, your own 2, breathe none).
- **`--animate-from PICTURE`** moves a picture you have: a portrait made here, or any pixel art (one saved enlarged is
  read at its true size). A picture over 256 px is made small first.
- **Saved:** `NAME_sSEED.png`, and with gestures a `.gif`, a bigger `_x4.gif` and `_frames.png` (every picture in a
  row, for a game). klein's full-size painting stays in a hidden `.full/` folder beside them, for `--animate-from`.
- **Look it over:** pale skin often turns plain white in EGA (say "tanned"), and klein sometimes ignores a change; it
  tries three times, then leaves that picture out and says so.

### Layers (`--layers`)

A picture split into layers, ready for DRAW, parallax scrolling, or a game where somebody walks behind the gate.

```bash
pixelmon "a red dragon on a rock above a village, green hills, clouds" --out 320x180 \
         --layers "the dragon, the rock, the village, the hills, the clouds"
pixelmon --layers-from scene.png --layers "the detective, the street lamp, the cars"     # a picture you have
pixelmon --layers-from raider.png                                                        # just the main figure
```

Name the things from the nearest to the furthest. FLUX.2 klein paints the picture again without the first one; what
disappeared becomes its layer, and klein's idea of what was behind it goes on to the next step. Everything else keeps
the picture's own pixels, so the layers on top of each other are the picture again, exactly. About 15 s per thing.

- **Saved:** `NAME.png`, every layer as a see-through PNG (`NAME_0-background.png`, `NAME_1-…`), `NAME.draw` with all
  of them, and `NAME_parallax.gif`. `--layers-format draw,psd,ora,xcf` for Photoshop, Krita and GIMP.
- **Limits:** pixel art up to 640 px, up to 8 things. Things count as one layer when you name them together ("the cars").
- **Look it over:** shadows and glows go with the thing that cast them. Dark things in front of dark things, and things
  that fill the picture (a forest), are the hardest; when nothing (or everything) disappears after three tries, that
  layer is left out and it says so. Wording helps: name it as it looks, and list what's really in front first (the
  cauldron before the witch behind it).

In the GUI: with Engine on FLUX.2 klein, tick **🧅 in layers** and name the things; or click a picture you have, then **🧅 Layers**.

### Paint out, paint in (`--paint-out`, `--paint-in`)

klein left a reindeer's head hanging in the sky? Mark it and take it away.

```bash
pixelmon --paint-out scene.png --mask leftover.png                                       # no words needed
pixelmon "a small pine tree covered in snow" --paint-in scene.png --mask place.png       # something new there instead
```

The mask is a picture as big as the other one, white where it should change (a loose shape round the thing, its shadow
and outline included). FLUX.2 klein sees that place as a flat hole, so it never knows what was there and can't put it
back. About 10 s each.

- **Saved:** the whole picture, and `NAME_patch.png` with just the new pixels, see-through around them. `--patch-only`
  saves only that one. `-n 4` paints four, each with its own seed.
- **What changes:** with `--paint-out` only the marked pixels, everything else is the same to the pixel. With `--paint-in`
  a tip that sticks out of the mark (a tree a little taller) comes along. A picture of up to 256 colours keeps to its own;
  `--palette` picks others.
- **See-through pictures** stay so: where nothing was behind the thing, the picture becomes see-through.
- **Any size:** klein looks at the marked place and what's around it, not at the whole of a big picture.
- **In [DRAW](https://github.com/grymmjack/DRAW):** select it, then AI > Paint Out Selection or Paint In Selection. The new
  pixels come in on their own layer.

### EGA / Wasteland portrait look (SDXL)

The vibrant 16-color **EGA / Wasteland** aesthetic — bold black outlines,
*purposeful* ordered dithering, saturated colors, like the 1988 game *Wasteland* —
comes from a dedicated LoRA, **EGA retro style SDXL**
([Civitai 290771](https://civitai.com/models/290771/ega-retro-style-sdxl), fetched
by `download-models.sh` as `dosegafx.safetensors`). Use it via `--lora` plus the
`dosega` style, which injects its `dosegagfx style` trigger word:

```bash
pixelmon "a grizzled raider" --lora dosegafx.safetensors --style dosega,portrait --palette EGA --size 128
```

Pair with `--palette EGA` to hard-lock the authentic 16 colors. Companion styles:
`ega` (palette/dither descriptors), `wasteland` (full Wasteland portrait look),
`portrait` (head-and-shoulders bust framing). Generate at **128–256px** so the
dithering reads — it averages out at tiny sizes.

### Steering with reference images (`--steer`)

Nudge output toward the *look* of a folder of reference images — palette, texture,
mood — via **IPAdapter** (a CLIP-vision "image prompt" injected alongside your text
prompt and the pixel LoRA). Great for matching a target art style, or a feedback loop
("make more like the sprites I already liked").

```bash
pixelmon "a knight" --steer ~/refs/wasteland --steer-strength 0.5
```

- `--steer DIR|IMG` — a folder (blended) or a single image. pixelmon uploads them to the
  target ComfyUI (so it works on remote/farm boxes too) and batches them in.
- `--steer-strength` (0.7) — **~0.5 keeps your subject and just borrows the look; 0.8+
  starts dictating composition.**
- `--steer-combine` (`concat`) — `average` blends many refs into one style centroid
  (best for big folders); `--steer-max` (16) caps how many are sampled.
- Animated GIFs: extract a static first frame first (`magick in.gif[0] out.png`) —
  ComfyUI's loader otherwise explodes a GIF into all its frames.

**Setup:** the `ComfyUI_IPAdapter_plus` node (cloned by `install.sh`) + the IPAdapter
models (`./download-models.sh --steer`, ~3.4 GB). **VRAM:** the CLIP-ViT-H encoder is
heavy — on an 8 GB card launch ComfyUI with `--lowvram` or it OOMs; 12 GB+ is fine.

### Cut-outs — remake a game's sprites at the same size (`--cutout`, `--fit-to`)

`--cutout` cuts the subject out with **BiRefNet**, a background-removal model on the render
server. It runs on the full-size picture, before pixelation, so it copes with busy backgrounds
and with a subject the palette later turns the same colour as its backdrop. Pixel art gets
hard-edged whole pixels. Art mode gets a soft edge whose see-through pixels carry the edge colour,
so a game that smooths sprites shows no dark halo. `--cutout-key` adds a colour key for parts
as grey as the background, which BiRefNet drops.

`--fit-to OLD.png` then fits the cut-out into an old picture's **footprint**: the same
width-or-height, centred the same way, standing on the same line, on a canvas the old picture's
size × `--fit-scale` (4 for art, 1 for pixel art). Remade monsters stay the same size and stand
on the same line in the game.

```bash
pixelmon "a sci-fi supply crate, plain grey backdrop" --art --fit-to ~/game/crate.png   # 64x64 -> 256x256
```

In **pixelmon-gui**: ✂ **cut out** and **+ colour key** sit with the canvas options. The
**Batch** tab's **✂ fit into the old sprites' footprints** fits every row into
`<old sprites folder>/<row path>.png` (rows with no old picture just render). Export to a
different folder, or a second run would fit into the new pictures.

**Setup:** `./download-models.sh --depth` fetches BiRefNet (444 MB), together with the depth model.

### JPEG repair and upscaling (`--upscale`, `--repair`, `--fix-jpeg`, `--pixel-art`)

`--upscale PICTURE` runs a finished picture (or every picture in a folder) through **upscale models**
from [OpenModelDB](https://openmodeldb.info/?t=jpeg) on the render server — ComfyUI's own
UpscaleModelLoader, in tiles, so big pictures fit in the card. A **1x** model only repairs: JPEG's
8×8 blocks, ringing round edges, colour smear. A **2x / 4x** model also enlarges. `--repair` puts a
JPEG-repair pass first. A see-through picture keeps its alpha. The result is a new PNG beside the
others (`NAME_x4.png`, `NAME_repaired.png`, `NAME_restored.png`), with how it was made stamped inside.

```bash
pixelmon --upscale photo.jpg --repair                     # fix the JPEG damage, then 4x bigger
pixelmon --upscale photo.jpg --repair --upscale-to 1x     # repair only, same size
pixelmon --fix-jpeg photo.jpg                             # repair only, same size (= the line above)
pixelmon --fix-jpeg sprites.jpg --pixel-art               # a JPEG of pixel art -> clean flat pixels, same size
pixelmon --upscale old-scans/ --upscale-to 1x --upscale-model 4x-UltraSharpV2   # restore every scan in a folder
pixelmon --upscale art.png --upscale-model anime --upscale-to 2048               # drawings; long side 2048
pixelmon --list-upscalers                                  # what each render server has
```

- `--upscale-model M[,N]` picks the model(s), run in order; the extension and case can be left off,
  and a unique part of a name is enough (`anime`). `none` = no enlarging (with `--repair`).
- `--upscale-to` sets the finished size: `2x`, a long side (`2048`), or `WxH` to fit inside. A model
  that would make something huge gets the picture **smaller** and rebuilds the detail: a 6758×8525
  scan with a 4x model and `--upscale-to 1x` goes in at 1690×2131 and comes back full size, restored
  (54 s on an RTX 3070).
- Which model: **4x-realesrgan-x4plus** (the default) is fast and clean but smooths faces into wax;
  **4x-UltraSharpV2** keeps skin, grain and texture (2x slower; non-commercial licence);
  **4x-Nomos2-otf-esrgan** is for photos with JPEG, noise and blur; **4x-realesrgan-x4plus-anime-6b**
  for drawings and flat colour. For repair, **1x-DeJPG-realplksr-otf** (the default) is gentle and
  **1x-NMKD-Jaywreck3-Lite** crisper but shifts colours.
- These models smooth hard pixels, so for pixel art add **`--pixel-art`** (below).

**Pixel art from a JPEG (`--pixel-art`).** A JPEG of sprites comes back at its **own size** in flat
colours: no ringing, no colour smear, one colour per pixel. Saved as `NAME_clean.png`. It clears the JPEG
damage by itself, so it needs no `--repair` (and `--fix-jpeg` leaves it out): on the demo sheet a repair model
first gave 2.6× as many wrong pixels, smearing small sprites and turning greys lavender.

- The picture goes through **2x-AnimeSharpV4-Fast-RCAN-PU**, which redraws the edges sharp at 2x with
  no ringing. Each pixel then snaps to a palette colour that is really there within a couple of pixels,
  and each 2×2 block takes its main colour. A 1-pixel detail the JPEG smeared (a checker, a stripe, an
  arm) comes back as 1 pixel.
- Then each sprite goes onto **its own art-pixel grid**. Sheets mix sizes and offsets: Atari-style 4×2
  wide pixels, 5×3, even 4.5×2.25 where a sprite was scaled by an odd amount. The grid is the coarsest one
  nearly all the sprite's edges sit on, and every cell of it takes one colour, by a vote of the model's
  pixels in it. A speck can't be smaller than an art pixel, so there are none, and features the JPEG
  smudged come back (the black buttons on a coat).
- Last, the leftover outliers: a colour a sprite hardly uses that is close to a colour it touches (a pale
  rim overshot on yellow, a dark fringe by black) becomes that colour, and so does a 1–2 pixel blob inside
  one close colour. A black eye in a face is far from the face's colour, so it stays. On an 800×600 sheet
  of 163 Atari sprites, the 1,700 blobs of 1–2 pixels the colour snap left go down to 2.
- The palette is found from the picture's flat areas. When nearly all of them fit a bundled palette,
  that palette is used, so a sheet of Atari-style sprites snaps to exact **WEB-SAFE** colours. A colour
  the palette has nothing near (a yellow key when only the reds fit) is kept as itself, not lost.
  `--palette NAME` / `--palette-from IMG` sets it instead.
- If the server doesn't have the model, or with `--upscale-model none`, the clean runs on this computer
  alone, with no server. It's a little rounder: thin details on a strong colour suffer most, and on a small
  sprite the colours can drift (JPEG's colour blur leaves too few clean pixels to tell orange from pink).
- `--upscale-to 2x` / `4x` enlarges the result with hard pixel edges.
- A big picture that **isn't pixel art** is refused before anything is sent: over a megapixel and under
  half flat colour (pixel art measures 60–80 %; a photo, a scan or a wall of box art about 35 %). The clean
  is made for sprite sheets; on a 2592×1728 wall of Atari box art (211 colours) it once ran the computer out
  of memory. The message says what to use instead, **`--repair 1x-NMKD-Jaywreck3-Lite --upscale-model
  2x-AnimeSharpV4-Fast-RCAN-PU`** (the **JPEG-to-JPEG-CLEAN-LARGE** preset, all on the server);
  `--pixel-art-anyway` cleans it as pixel art regardless.
- An 800×600 sheet takes about 20 s with the model (RTX 3070), or 6 s alone.

**Setup:** `./download-models.sh --upscale` on the render box (the nine models above, ~410 MB).
`./download-models.sh --openmodeldb 4x-Nomos8kSC` fetches any other model by the ID at the end of
its page's address (checked against the site's checksum); `--openmodeldb jpeg` lists the models with
a tag and marks the ones that download directly (Google Drive / Mega links need a browser; drop the
file into `models/upscale_models/`).

In **pixelmon-gui**: the lightbox's **🔍 Upscale** row works on any picture in the gallery, and the
⚗ **Lab**'s **🔍 Upscale / JPEG repair** box on any picture from disk (Browse…, or drop it in;
inputs up to 400 MB), as cropped and adjusted there. Pick **repair JPEG**, **model** and **size**, or tick
**pixel art** for `--pixel-art` (its own model, size and **palette** choices, and **even if it doesn't look
like pixel art** for `--pixel-art-anyway`; **🔍 clean pixels**). Its
**extra JPEG repair model** stays off: pixel art fixes the JPEG itself.
**then** chains a second model, and **size › custom…** takes any `--upscale-to` value, so every CLI
option of this feature is there. The result lands in the Queue and gallery (filter **🔍 upscaled**).
Three presets ship in **Presets › UPSCALE AND REPAIR**: **JPEG-to-PIXEL-ART** and **UPSCALE-4x** load an
example picture into the Lab and set these controls, leaving the prompt alone: press 🔍, or drop in your
own picture first (▶ on the card runs it straight away). **JPEG-to-JPEG-CLEAN-LARGE** keeps your Lab
picture and sets repair JPEG **1x-NMKD-Jaywreck3-Lite** and model **2x-AnimeSharpV4-Fast-RCAN-PU**: a big
JPEG (a photo, a scan, a wallpaper) cleaned and enlarged 2x, all on the server. Every preset now saves the 🔍 settings
too, and **Save as preset** (or 💾) on a 🔍 result saves it as a 🔍 preset: its settings, and its Lab picture
when it came from the Lab.

### 3D models, turnarounds and low-poly (`--mesh`, `--turnaround`, `--lowpoly`)

One picture → a **3D model** → **rotation sprites** that all match: the same monster, the same
size, from every side (Doom-style 8 directions, or 4, or 16).
New to 3D? Start with the [3D field guide for 2D artists](docs/3d-guide.html).

```bash
pixelmon --mesh monster.png                         # -> monster.glb + a 4-view preview
pixelmon "a green battle mech" --turnaround monster.png --art              # 8 painted angles
pixelmon "a green battle mech" --turnaround monster.glb --steer monster.png \
    --lowpoly 1500 --angles 4 --palette EGA --out 64                        # low-poly, pixel-art angles
pixelmon --mesh monster.png --lowpoly 400 --texture  # + monster_textured.glb, wearing the picture
pixelmon --mesh crate.png --shape extrude:0.8         # a prop built from its outline: crate_textured.glb
pixelmon --mesh barrel.png --shape lathe             # ... spun round: barrel_textured.glb
```

1. **The model**: Hunyuan3D 2 on the render server turns the picture's subject into a mesh
   (`.glb`, about a minute). An opaque picture is cut out first with BiRefNet. Best from a full-body,
   front-on picture on a plain background.
2. **The angles**: Blender, on the machine running pixelmon, renders the model from `--angles`
   directions with one camera size, so the model is the same size in every view. Each view gets
   an exact depth map. Azimuth 0 is the side the picture showed. `--elev` raises the camera.
3. **The sprites**: each view is painted by pixelmon with **depth lock** on that view's depth map,
   **steering** from the picture (its colours and style), **✂ cut out**, and one seed for all. Every
   other flag applies, so `--palette`, `--out`, `--art`, `--fit-to` and the rest work as usual.
   Files are `<name>_a000…`, `<name>_a045…`, and so on. The Blender renders and depth maps are kept
   in `turn/`.

`--lowpoly FACES` remeshes and decimates the model to about that many faces with flat shading.
That's the faceted low-poly look: 400 is chunky, 1500 detailed. The low-poly `.glb` is kept, and
a turnaround renders and paints it, so the sprites come out faceted too.

`--texture` also makes a **textured model** you can paint, the way the neon-caster 3D set was made:
Blender guesses how high the picture was seen from (by matching the model's outline from 0°, 30° and
55° up; `--texture-elev` sets it), projects the picture onto the model from there, rebuilds the model
as clean quads (QuadriFlow; about 6000, or the `--lowpoly` count with flat shading; plain triangles
for shapes QuadriFlow refuses), unwraps it (Smart UV Project) and bakes the projected colours into a
texture, the picture's pixels kept crisp (and a `--lowpoly` model's texture filtered *nearest*, old-school
Quake style); the backdrop's tint is taken out of the cut-out's edge first, so a magenta backdrop
doesn't fringe the model. The front is the picture, the back its colours seen through, the sides stretched. Files:
`NAME_textured.glb` (texture inside), `NAME_textured.gltf` + `.bin` + `NAME_textured_texture.png`
(paint the PNG, reopen the `.gltf`, and your paint is on the model) and a 4-view
`NAME_textured_s<seed>_views.png`. A turnaround of a model needs `--steer PICTURE` for `--texture`.

`--shape` skips the AI guess for **props seen face-on**, where the outline already holds the shape: a
model from one picture has to invent the depth and the back, so props come out lumpy and leaning and
thin parts split off (a gun painted at a diagonal is the worst case). Built on this machine in about a
second, as one solid, connected, straight-edged model that matches the picture exactly from the front:

- `extrude:DEPTH` pushes the outline out DEPTH × its width. Front and back are the picture; each side
  shows the picture's colours just inside that edge, so it reads as panelling. `,SHARE:DEPTH` makes the
  top SHARE of it that deep instead, with a step down: `extrude:0.55,0.42:0.18` is a desk with a monitor
  on it. Depths that work: crate 0.8, vending machine 0.7, locker 0.55, screens 0.12, guns 0.08–0.1,
  keycard 0.06, map 0.04.
- `lathe` spins each row's half-width round the outline's middle (16 segments; `lathe:24` for more):
  steps where the width jumps (a lid, a rim), tapers elsewhere, capped top and bottom. The picture
  wraps round from the front, mirrored behind.

The picture is the texture (nothing baked): cells of the outline grid sit on whole art pixels and the
`.glb` asks for nearest filtering, so it stays crisp and blocky. Typically 50–700 flat-shaded
triangles. It writes the same files as `--texture` (`NAME_textured.glb`, `.gltf` + `.bin` +
`_texture.png` to paint, a 4-view preview), and `--turnaround PICTURE --shape …` paints its angles
from that model. Organic, irregular things (a plant, a creature) still suit `--mesh` alone.

In **pixelmon-gui**, the **🧊** button on any picture opens its 🧊 3D row. **make 3D model** makes
the model; **turnaround** makes the sprites, with angles, camera height, low-poly and **texture**
(off · on · on with the picture at eye level / a little above / above) options. **shape** builds it from
the outline instead: 📐 box (deep / normal), slab, thin, flat, sheet, round, or custom (`extrude:…` / `lathe`). A model's card (and
the lightbox of its preview) has a row per model (**🧊 model**, **🔺 low-poly**, **🎨 textured**):
the `.glb` to download, **👁 Kaleidotron**, **🧊 Blender** (Blender starts with the model imported,
framed and in Material Preview; 🛠 Setup › **3D editor** picks another program), and **🧊 turnaround**
from that model. The textured one adds **🖌 texture**, which opens its texture in DRAW; save, and
Kaleidotron / Blender show the paint (they open the `.gltf`, which reads the PNG).

**Setup:** `./download-models.sh --3d` (Hunyuan3D 2, 4.9 GB) plus `--steer` and `--depth`, and
**Blender** on the machine running pixelmon (found on the PATH, as the `org.blender.Blender` flatpak,
or in the usual install folders: an unpacked `~/blender-*` or `/opt/blender-*`, the Snap, Steam,
`/Applications`, Program Files; it runs headless on the CPU). An 8 GB card is enough.

### Depth lock — camera angle + geometry from a reference (`--depth`)

Keep the *shape* of a reference — camera angle, pose, what's near and far — while the prompt
decides the subject, backdrop and style. The reference becomes a depth map with
**Depth Anything V2** and drives the SDXL **depth ControlNet**. Built for things like FPS weapon
viewmodels: one render that has the angle right locks every variation to it.

```bash
pixelmon "a laser pistol held in a right hand, plain solid magenta backdrop" --art \
  --depth gun-from-behind.png --depth-mask-bg -n 6
```

- `--depth IMG` — the reference. The depth map is made **once**, at the native SDXL render size
  (e.g. 1024×1024 — not the `--out` size), saved to `<output>/depth/`, and every render (on any
  farm GPU) gets that exact map.
- `--depth-mask-bg` — finds the subject (BiRefNet) and sets all background depth to black, so a
  reference's scenery (a Mars landscape behind the gun) doesn't come back — only the subject's shape.
  **Automatic** for a picture on a plain backdrop (3 of its 4 sides one colour or see-through: a sprite
  padded with black, a cut-out): left as is, Depth Anything reads the empty space as a wall or ceiling
  and the image model paints it, often as a second copy of the subject stacked on the first.
  `--depth-keep-bg` turns that off.
- `--depth-strength` (0.7), `--depth-start` / `--depth-end` (0 / 0.65) — how hard, and for which
  part of the sampling steps; ending early leaves the last steps free for detail.
- `--depth-raw` — the image already *is* a depth map (white = near): no preprocessing.
- `--depth-only` — make and save the depth map, then stop (the GUI's preview uses this).
- Works alongside `--steer` (look) and `--control` (edges) in the same run; not with `--mask` / `--animate`.

**Setup:** the `comfyui_controlnet_aux` node pack (cloned by `install.sh`) + `./download-models.sh --depth`.

### Sprite animation (`--moves`, `--effect`)

Game-ready animation strips. `--size` is one frame (default 64).

```bash
pixelmon "a knight in blue armour with a red cape" --moves walk,attack           # side-on, facing right
pixelmon "a green goblin with a club" --moves walk,idle --directions 8 --view topdown   # an RPG's 8 ways
pixelmon "a robot" --moves stand --directions 8                                   # a turnaround
pixelmon "a knight holding one longsword" --moves walk,attack --engine klein      # FLUX.2 klein: better, twice as fast
pixelmon "green magic fire" --effect fire --size 48                               # a looping effect
```

**With `--engine klein`** (the form's Engine in the GUI):

1. The character is painted once, standing with its hands in front (`NAME_ref.png`).
2. Every frame is painted new while klein looks at two pictures: the pose as a stick figure, and the character
   cropped tight and enlarged. At the same size and place as the frame, klein kept the old arm and weapon there
   and added new ones; with the seed the character was painted with, too, so frames never use it.
3. Walk and run: the leg further away is darkened, or the left and right steps look the same.
4. Idle breathes by a pixel, made from the standing picture, so it doesn't shimmer; it costs no renders.
5. `--directions 4` / `8`: the left-facing sides are the right-facing ones flipped, as old games did. A shield
   changes hands; the weapon stays the same weapon.
6. Every frame is drawn in the character's own colours (32, `--colors N`), or your `--palette`. A frame with a limb
   too many at the feet, hardly any character, feet off the floor, or cut off below is painted again, up to three tries.

Say what it holds in the prompt ("holding one longsword"). Look the frames over: now and then one has a second weapon,
or the weapon changes length (more often with `--directions`; another `--seed` helps), and the stick figure gives every
character human proportions.
`--pose-strength` and `--pose-end` do nothing here; `--fill` is 0.7.

**One frame came out wrong?** Paint just that one again:

```bash
pixelmon --redo knight_attack_e.png:3       # a new frame 3 (from 1; 2,5 for two): ~10 s
pixelmon --redo knight_attack_e.png:undo    # back to the strip before (again: forward)
```

The other frames stay as they are, your own touch-ups too. The GIFs and the mirrored direction follow. It works from a
hidden `.anim/` folder beside the strips, so keep that with them. In the GUI: click a strip or its GIF, then **🎞 Frames**.
A fault in the standing picture (`NAME_ref.png`, `NAME_turnaround.png`) is in every frame: start over with another `--seed`.

**With SDXL**, how a character stays one character:

1. **The character is painted once, standing** (`NAME_ref.png`), at full size on a grey backdrop.
2. **Each frame is painted beside it**: a two-cell picture with the full-size reference on the left and
   the new pose on the right, only the room round the new pose drawn (inpainting) - the rest of the cell
   stays backdrop, so nothing else turns up in it. The model copies the character it can see; each frame's
   prompt says what that moment is ("knees buckling", "lying flat on the ground", "leaping up").
3. **Pixels are made here, not by the server**: each sprite pixel takes the main colour of its block of
   the full-size render, and BiRefNet's mask (shrunk the same way) cuts the backdrop away. Shrinking on
   the server averaged thin legs and arms out of existence.
4. **Poses come from a 3D stick figure** (`poses.py`) moved through the move and drawn as an OpenPose
   skeleton for the union ControlNet — the same figure turned 45° at a time gives the 8 directions, and
   tilted 30° gives the top-down view. Every move uses one scale and one floor line, so a character is the
   same size in all its strips and the walk's bob is kept.
5. **Checked**: a frame with hardly any character in it (once, a reference came out as just the club) or
   painted past the frame's bottom edge is painted again with another seed, up to three tries.
6. **One palette**: every frame is snapped to the reference's colours (`--no-lock-palette` to skip).

With `--directions 4` / `8` the character is first painted standing in each direction, each beside the
nearest one already made (front, then round both sides), saved as `NAME_turnaround.png` / `.gif`; every
direction's frames then copy their own side's picture, so a back view has no face. `--moves stand
--directions 8` makes just the turnaround.

Each move saves `NAME_MOVE[_DIR].png` (a strip, true size), `.gif` and `_x4.gif` (a bigger, crisp
preview). Moves: `walk run idle attack hurt death jump stand`; directions are named `s se e ne n nw w sw`.
Speeds are per move (walk 8 fps, run 12…) unless `--anim-fps`; `--anim-frames` changes the frame count.
A frame takes about 20 s on an RTX 3070, so a 6-frame walk is ~2 minutes and an 8-way walk ~19
(48 frames plus 7 turnaround pictures). With klein: ~10 s, and an 8-way walk is 35 pictures, about 6 minutes.

Effects (`fire`, `explosion` — plays once —, `sparkle`, `smoke`) are drawn as one sheet steered by depth
shapes that loop (rising flame tongues, a growing fireball, twinkling stars, a rising puff), each frame
with its own prompt for its moment (`--cell-strength`); bright parts stay, black goes see-through
(pixel art: each pixel solid or gone, so the GIF matches the PNG). Saves `NAME_EFFECT.png` / `.gif` /
`_x4.gif`.

Knobs: `--pose-strength` (0.9; too high and the skeleton's colours leak into the art), `--pose-end`,
`--fill` (how tall a standing character is in its frame), `--sprite-bg` (the backdrop that gets cut away).

### Textures (`--surface`, `--flatten`, `--maps`)

Material pictures for 3D models (bu1ld0r's props) and tiles.

```bash
pixelmon "worn red painted wood, grain running up and down" --surface --out 512x1024
pixelmon "chipped white enamel over rusty metal" --surface --tile --maps        # repeats, + 4 maps
pixelmon --maps-from crate.png --tile                                           # maps for a picture you have
```

- `--surface` is an `--art` render with a surface prompt ("seen straight on, even soft diffuse light, no
  shadows, fills the frame…"), a negative against perspective / objects / shadows, the photographic
  **juggernautXL** checkpoint with **heun + karras** and CFG 5.5 — each still overridable.
- `--flatten F` divides out the picture's broad light-to-dark sweep (0.6 by default with `--surface`).
- `--maps` writes `_height`, `_normal` (OpenGL, +y up), `_rough` and `_ao` beside each picture; with
  `--tile` they wrap too. `--maps-strength` (normal steepness), `--maps-detail` (broad shapes vs. grain),
  `--maps-invert` (light seams).
- **Scenes, faces, sprites:** add `--maps-depth`. Plain maps read the height off the brightness, which suits a wall but
  only embosses a face. With it the shapes come from the picture's real depth (Depth Anything V2 on the render server,
  about 5 s) and only the small relief from its pixels. Works on pixel art at its own size; see-through parts stay flat.
  Also saves `NAME_lamp.gif`. With a new render: `--maps --maps-depth`. In the GUI: click a picture, then
  **🗺 Maps from depth**; or ⚙ Advanced › Maps from depth for every render.
  ```bash
  pixelmon --maps-from scene.png raider.png --maps-depth
  ```
- Non-square art (and `--tile` strips) is painted at about one megapixel in its own shape and resized —
  a 1024×256 strip is painted at 2048×512. (It used to be painted at 1024×256, far under SDXL's size,
  which made burnt, blobby textures.) A tiling picture is resized with its edges wrapped, so the seam
  survives, and its 3×3 check is made after.

### Animation with SDXL (experimental)

For portraits, [`--portrait`](#game-portraits-still-and-moving---portrait) with klein draws small motion far better.
Without it (and without `--engine klein`), `--animate` makes a **looping portrait-gesture GIF**, the way the original Wasteland
portraits animated: generate one base portrait, then re-paint *only* a small masked
region across a few frames while the rest stays frozen. It auto-masks the region
with text-prompted segmentation (CLIPSeg), so it understands `"the cigar"` /
`"the gun"` / `"the dog's mouth"` — not just human faces.

```bash
pixelmon "a mutant" --animate glow --anim-region "the eyes"          # eye-glow pulse
pixelmon "a mayor" --animate "smoke rising" --anim-box 0,0,0.5,0.62   # custom gesture + manual mask box
```

Knobs: `--anim-fps` (speed), `--anim-hold`, `--anim-frames`, `--anim-denoise`,
`--anim-loop`, and `--anim-region` / `--anim-box` (auto-mask vs. manual). Presets:
`blink`, `talk`, `glow`, `smoke`, `breathe`. Full list in `pixelmon --help`.

> ⚗ **Experimental.** At sprite scale the model can't author crisp 2-pixel motion —
> glow/light gestures read well, but subtle ones (blink, small mouths, rising smoke)
> often misread. For production sprites, render a **static** image and hand-animate
> it. Fully opt-in: nothing runs unless you pass `--animate`.

### Art mode (`--art`)

A full-resolution painting instead of pixel art: no pixel LoRA, no pixelation.

```bash
pixelmon "a spaceship above a ringed planet" --art --out 1024x576
pixelmon "…" --art --out 256x224 --palette PINEAPPLE-32 --palette-strength 0.6     # tinted by a palette
pixelmon "…" --art --out 3840x2160 --palette 1BIT --palette-strength 1 --dither bayer8   # dithered 4K wallpaper
```

- **Size:** SDXL paints at 1024 on the long side. A smaller `--out` is a smooth resize of that
  picture (SDXL can't draw at 256 px — it makes abstract blobs); a bigger one (wallpapers up to
  4096) is painted at about 1 megapixel in that shape and resized up, so it's a little soft.
- **Palette:** `--palette` pulls every color toward its nearest palette color without pixelating.
  `--palette-strength` 0.4–0.7 keeps smooth shading in the palette's colors; `1` = only exact
  palette colors, a posterized painting you can open in DRAW with the palette.
- **Dither:** `--dither` / `--dither-amount` work with the palette too (strongest at strength 1):
  bayer is instant, error diffusion takes ~7 s per megapixel.

### Batches & organizing output

By default files stay in `~/ComfyUI/output/pixelmon/`. To organize a run into a
folder **relative to where you run the command**, use `--move-to-dirs` (one
folder per prompt) or `--output-to DIR` (a specific folder); add `--create-dirs`
to make missing folders.

**`--batch` is the overnight workhorse.** Give it several subjects and it
round-robins — one of each per pass — so every folder fills *evenly* instead of
finishing one subject before starting the next:

```bash
cd ~/sprites
pixelmon --batch "bat,skeleton,spider" -n 128 --fast
#  -> ./bat/ ./skeleton/ ./spider/, each filling up 1-at-a-time as it runs
```
Every other flag still applies (`--style`, `--palette random`, `--transparent`,
`--snap-pixels`, …). An interrupted run is still organized — files are moved out
of ComfyUI's output as each one finishes.

**`--batch-file` is for a game's sprite list.** `--batch` splits on commas, so it can't
hold real prompts ("a goblin, red cloak, holding a torch"). A list file can — one
sprite per line, the same lists the GUI's **Sets** tab reads:

```text
# sprites.txt
[Enemies]
enemies/bat | a cave bat, wings spread, red eyes
enemies/rat | geometric | 32x48 | a sewer rat holding a dagger     <- its own --style and --size
door | 64 | a wooden door                                          <- its own size
a glowing potion bottle                                            <- named by its slug
```

```bash
cd ~/mygame/sprites
pixelmon --batch-file sprites.txt -n 4 --palette EGA
#  -> ./enemies/bat_128x128_EGA_s…_sprite_00001_.png (4 takes), ./enemies/rat_32x48_…, ./door_64x64_…, …
pixelmon --batch-file sprites.txt -n 4 --palette EGA --skip-existing   # after a stop: only what's missing
```

Each row's files start with its key (a key with a folder goes into that folder),
rows round-robin like `--batch`, and `-n` is takes per row. `--skip-existing` counts
what each key already has (`-n 4` with 2 made → 2 more; with `--seed`, a seed whose
file exists is skipped). Rows prefixed with another medium (`ansi-art/…`) are skipped.

**Every PNG says how it was made.** ComfyUI embeds its graph in each PNG (a `prompt`
text chunk) and pixelmon adds a `pixelmon` chunk: version, prompt, seed, server and
the command line — kept through every resize, cut-out and palette pass.

**Match an old sprite's colours** with `--palette-from old.png`: the picture's own
colours become the palette lock — all of them when it has up to 64 (pixel art), else its
32 main colours, exactly as the GUI picks them (`--palette-max N` caps it at N). With
`--art` it's a colour pull at `--palette-strength`.

### Extra crispness (`--snap-pixels`)

`--snap-pixels` runs the render through [Hugo-Dz/spritefusion-pixel-snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper)
(bundled, built by `install.sh` — needs the Rust toolchain). It auto-detects the
true pixel grid and snaps every pixel to it, removing the faint speckle/drift AI
output has. The snapper picks its own native resolution; add `--out WxH` to force
the exact final canvas. Pair with `--palette` to then lock the snapped result to
specific colors.

---

## GUI (`pixelmon-gui`)

A local web front end for everything above.

```bash
pixelmon-gui                 # http://127.0.0.1:8190
pixelmon-gui --lan           # also reachable from other devices on your LAN
pixelmon-gui --server gpubox # render somewhere else for this run
```

**Where it renders:** 🛠 Setup › **Render server**. Left empty it uses `servers.json`'s
`"_default"`, else `local` (ComfyUI on this machine, port 8188). Type a `servers.json` name, `host`, `host:port` or URL, and **test** shows
whether it answers. A comma list (`gpubox,local`) spreads batches across several. The choice is
saved in `gui-setup.json`; `--server` or `PIXELMON_SERVER` override it for one run.

If the render server stops answering, the center pane blacks out with a notice (check now /
setup / hide) and clears by itself when it's back; a `local` ComfyUI that isn't running yet
just starts with your first render.

A ComfyUI can also answer and still be broken. Either its prompt worker died, so prompts wait and
nothing runs (**stuck**, after 20 seconds). Or its model manager broke, so every prompt fails at
once with `'NoneType' object has no attribute 'model_size'` (**broken**). The status bar calls out
both. Give the server a restart command in `servers.json` and pixelmon-gui restarts it by itself,
when it's stuck, broken, or hasn't answered for 30 seconds, at most once every 3 minutes:

```json
"_restart": {"gpubox": "ssh gpubox 'sudo systemctl restart comfyui'"}
```

Renders waiting on it ride out the restart, and one the server forgot is sent again.

**⛔ CANCEL AND ABORT** (left end of the status bar, while anything is queued or rendering) stops
everything this GUI started: every queued job, the running render, and any batch still being sent.
The running pixelmon takes its own prompts off ComfyUI's queue (and interrupts the one sampling if
it is its own), so a ComfyUI shared with soundmon keeps soundmon's work. **Shift-click** also
empties the render servers' whole queues. A job's own **Cancel** stops its GPU work the same way.

**Everywhere:**
- **Browse… and ↗ Open on every file and folder.** Every path field and drop zone (steering,
  depth, LAB, batch lists and folders, Sets' game folder, Setup's programs…) has **Browse…**, a
  picker over your home folder with thumbnails and shortcuts; every picture has a visible **↗**
  (the same menu as right-click): open it in DRAW, Kaleidotron, a program from Setup or the
  system default, or **📂 Show in folder**. With `--lan`, browsing and opening only work from
  the machine running the GUI.
- **Folders outside home.** The GUI only touches files in your home folder, plus up to 20
  folders you list in Setup → **Folders outside home** (a picture library on another disk):
  Browse… shows each as a ⇱ shortcut, and Find, Batch, Sets, LAB and steering can use them.
  Not a whole drive or a system folder (/etc, /usr…); the list is only changed from the machine
  running the GUI. (A symlink in home to another disk doesn't count — its real place is checked.)
- **Gallery:** search (every word must match), filter chips with counts (pixel / art / raw / LAB /
  3D / sets / sweeps / steered, LoRAs), ★ ratings, ⬇ downloads, **Load** / **Again** on each
  card and the render time. The tab is kept in the address, so Back/Forward move between tabs.
- **🔎 Find:** index folders of pictures, then find the ones that look like a picture you drop,
  browse to or right-click (shape, colours, proportions; Pillow only). Steer with a result,
  send it to LAB, or open it.
- **Jobs** keep a `log.txt` and the node's own error; a job that made some pictures and lost
  others says "done · N failed"; jobs a stopped GUI left behind are marked when it starts.
- **Setup** lists every `servers.json` box with whether it's up and has the models each feature
  needs; chips under RENDER spread one render over chosen boxes; COPY CLI is built by the same
  code the job runs, and hovering a field shows pixelmon's own `--help` text for it.
- The GUI only answers its own page: requests from another site, or to a name that isn't this
  machine, are refused.

**📖 DOCS** (top of the form) opens the [settings atlas](docs/settings-atlas.html):
every GUI control, CLI flag and ComfyUI node input with its range, default and an
example, plus a picture-by-picture walkthrough of how a render is built. The GUI also
serves it locally at `/docs/settings-atlas.html`.

**🧊 3D GUIDE** (next to it) opens the [3D field guide for 2D artists](docs/3d-guide.html):
meshes, the X/Y/Z axes, moving and modeling, modifiers and booleans, UVs and textures,
low-poly, cameras and light, and pixelmon's 3D tools in the GUI and on the command line,
with pictures throughout ([online](https://claude.ai/artifact/XpPiZXs79wUHHXJ2zTq8ou);
local copy at `/docs/3d-guide.html`).

**The form (left):**
- **Prompt:** LoRA picker (live list from the render server) with strength.
  dos-art LoRA presets add their trigger + Kind/Genre/Era caption tags for you, the
  exact prompt sent is shown under the style-guide chips, 🎲 invents a subject and
  🕘 recalls old ones. Weighting like `(castle:1.3)` works in both prompts (see the ⓘ).
- **Setup check:** a yellow box warns when settings fight each other (a style that bans
  a word in your subject, outlines too thick for a small sprite…) with one-click fixes.
- **Canvas / palette / dither:** exact output size from grouped presets — DOS screens,
  text-mode grids, squares, **retro computers** (Apple II, C64, ZX Spectrum, Amiga,
  Atari 400/800; `@` presets also set the machine's pixel shape, like C64 multicolor's 2×1)
  and **wallpapers & displays** up to 4K — pixel size (1×1, 2×1 wide pixels…), palette with
  swatches, dither method + amount, despeckle, 1-px outlines, pixel-art angles with DRAW's
  grids (pixel, square, diagonal, isometric, hex, triangle). In **art mode** the palette,
  **Palette strength** and dither tint the painting instead.
- **Seed & batch:** lock / reroll seeds, `-n` counts, steps / CFG / sampler / scheduler /
  checkpoint, and **sweeps**: the same seed across several values of one setting, side by side —
  tick the values from a list, or one click: **sweep samplers / schedulers / checkpoints / grids /
  dithers**. The **combo** sweep (grid × dither × amount) renders the picture once and applies
  every combination to it, each captioned with its settings.

**The tabs (right):**
- **Presets:** full snapshots of the form, steering, evolve, LAB and Advanced settings, each
  with a sample picture and its palette, organized in **folders** (FACTORY, TUNED FACTORY,
  USER… create/rename/delete your own). Drag cards to reorder them or onto a folder to move
  them; drag folders to reorder. Right-click a card to **rename** it, edit its note, or move it
  to the top / bottom / another folder; hover its picture for the zoomed preview. 65 factory presets ship: scenes, sprites, hardware looks
  (CGA, Tandy, C64, ZX, Game Boy, Apple II) and a **demo for every `--style`**; the GAME TEXTURES,
  GAME TEXTURES HD and GAME ANIMATION folders hold game assets (▶ on an animation preset runs it on
  the 🎞 Animate tab), and KLEIN has a preset for each thing FLUX.2 klein does well. A preset or a whole folder exports/imports as a `.zip`.
- **⚗ Lab:** convert any picture into pixel art with ControlNet (shape or layout+colors),
  adjust the source first (brightness, contrast, sharpen, posterize, crop…) — the whole picture, only your 🎨 strokes, or just
  a selected part — then **✓ apply now** to stack adjustments (with undo / redo), and **edit** part of an
  image (inpainting): paint the mask with brush / line / rectangle / ellipse / polygon tools
  (undo, brush-shaped cursor) — or **🎨 paint in color** (color picker + 💧 screen picker, hard / soft
  tip, opacity) to rough in what you want, e.g. a brown cigar with an orange lit tip; **⬚ select (box, ➰ lasso or ⬠ polygon), ✥ move
  and ⤡ transform** (scale / rotate around an anchored or free pivot) what you've drawn; select by words, or load a layered `.draw` / `.ora` / `.psd`
  whose `mask` layer is the mask and `art` layer the input. Edits can keep the picture's
  colors, light & shadow, and shape, and **paint it in first** (fill the mask with the new
  thing's color — guessed from your words — so a masked eye becomes a patch instead of coming
  back as an eye); the edit box has an **avoid** field (edit-only negative) and **checkpoint / sampler / scheduler
  overrides**, and shows (and picks) which model draws the
  edit — the SDXL inpainting model or your checkpoint. **🎯 Refine** makes a result the new
  target, a docked **zoom loupe** (600 / 300 / 200 / 50 / 33 / 10 %) follows your pointer, and
  **use as thumbnail** picks the saved preset's picture.
- **Steering:** push renders toward reference images (IPAdapter), with strength, weight
  type and a start/end window. Its **🗺 depth lock** slot takes one reference (drop a file, drag
  in a render / ref / corkboard item, or press 🗺 on a ref) and shows the depth map the sampler
  will get; the run folder keeps it in `depth/`, next to `steer/`.
- **🔬 Analyze:** right-click any image anywhere → **Send to Analysis**, tick two or more and
  compare them against a ★ reference: a difference mask (color / tolerance / opacity, as in
  Kaleidotron) with the % of pixels that differ, a loupe that shows the same spot in every
  picture, R/G/B/brightness histograms with the differences shaded, the colors unique to each
  picture, and brightness / contrast / saturation stats. **Export** the ticked pictures as layers
  of a PSD, XCF, DRAW or ORA file, with ☐ **Include difference layer**, and open it in GIMP,
  Photoshop, Krita or DRAW.
- **Batch:** a list of prompts (`path | style | size | prompt`) queued in one go.
- **🎚 Sets:** for a game's sprite list when one take per row isn't enough. It's soundmon-gui's Sets,
  for pictures.
  1. Paste a list in the Batch formats (with `[Group]` lines if you like), or press
     **🎚 Make this list a Set** in the Batch tab. The form's current settings become the set's
     **theme**.
  2. Every sprite renders **N takes**, shown as thumbnails beside **NOW**, the sprite the game has
     today in the set's game folder. Look at them (keys `1`–`0`, `N`) and **PICK** one or
     **Keep old** (`P`). Flag bad ones (`F`), render more (**＋N**), render a take again from its
     seed, or edit a sprite's prompt. Optionally ✂ fit every take into the old sprite's footprint.
  3. **Export picks** copies each pick to `<game folder>/<path>.png`. Anything it replaces goes to
     `.pixelmon-backup/<date>/` first, and picks already exported are skipped.

  A set is a frozen copy of the list, its theme and your picks, kept in
  `~/pixelmon-gallery/sets/<set>/set.json`. Its takes are ordinary gallery renders tagged with the
  set and sprite (`gui/sets.py`).
- **🎞 Animate:** game sprite animation in its own tab. Pick a mode:
  - **🏃 Character:** describe the character (or **↓ from the prompt**), tick the moves (walk, run,
    idle, attack, hurt, death, jump, stand), and choose directions (1 / 4 / 8), facing, camera (side or
    top-down) and frame size. It shows how many pictures that is and about how long it takes.
  - **💥 Effect:** fire, explosion, sparkle or smoke, with an optional look ("green magic fire").
  - **🙂 Portrait loop:** pick a **look** (Wasteland, Bard's Tale, Gold Box, VGA) and tick what moves (blink, talk,
    smoke…), or say it in your own words: FLUX.2 klein paints whoever is in the prompt box. Tick nothing for a still.
    "The form's settings (SDXL)" is the older way, one gesture with the form's LoRA.

  In the picture viewer, **🎞 Make it move** brings any picture here, and **🎞 Frames** (on a klein strip or its GIF)
  repaints the frames you pick, with undo. **🧅 Layers** there splits a picture into layers for DRAW.

  **Fine tuning** holds frames, speed, character height, backdrop, colour lock and pose strength.
  Characters are painted by the form's Engine (FLUX.2 klein is better and twice as fast). Character and effect jobs
  use the form's LoRA (SDXL) and palette and nothing else (tiles, steering and cut-outs don't go with them). Press **🎞 Animate**; the strips and GIFs land in the Queue and Gallery.
- **Gallery / Queue:** every render with its settings and CLI command; hover for a
  blown-up preview, 🧬 to **evolve** variations of any result, reload or re-run a seed.
- **⚙ Advanced:** every remaining pixelmon setting (sampler, scheduler, checkpoint,
  generation resolution, pixel-pipeline internals, ControlNet/inpaint tuning, IPAdapter
  models, animation). Blank = default; the tab shows how many overrides are active.
- **📌 Corkboard:** collect images from anywhere into boards and lay them out like a mood
  board: drag an image onto another to move it, drag its corner to make it span more or
  fewer grid cells (↺ layout resets); right-click an image to move it to the top, the bottom
  or another board. Hover to preview, rename or delete boards, zip a board or send it to steering.
- **Layout:** drag the edge of the settings pane or the corkboard to make it wider or narrower
  (double-click the edge to reset); dragging near the top or bottom of a list scrolls it.
- **🛠 Setup:** where pixelmon hands your images and folders to other programs. It finds
  [DRAW](https://github.com/grymmjack/DRAW) and [Kaleidotron](https://github.com/grymmjack/kaleidotron)
  (or set their paths), and **➕ add program** lists what's installed on your OS: image editors
  and viewers (GIMP, Aseprite, Krita, Inkscape… / Photoshop, Illustrator, Paint / Preview, Pixelmator)
  and file managers (Dolphin, Files, Thunar… / Explorer / Finder). **Right-click any image** for
  *Open in DRAW / Kaleidotron / …*, and **right-click any 📂 button** for *Open folder in …*; the
  lightbox and hover preview have ✎ DRAW and *Open in…* buttons too. Open in DRAW also loads the
  image's own colors as DRAW's palette (`DRAW.run art.png --palette art.gpl`). Pick what 📂 buttons open
  by default (e.g. Kaleidotron). **3D editor** is what a model's **🧊 Blender** button opens: Blender,
  found automatically (or set its path, or another 3D program); a Blender set here also renders the
  🧊 3D views. Saved in `~/pixelmon-gallery/gui-setup.json`.
- **Housekeeping:** each tab has its own clear/reset (✕ clear queue, ↺ reset lab, ✕ clear
  steering, ✕ clear batch, ↺ reset defaults in Advanced). **🗄 backup…** in the Gallery zips
  your whole `~/pixelmon-gallery` (renders, presets, corkboards, LAB inputs) into
  `~/pixelmon-gallery/backups/pixelmon-gallery-<keyword>-<date>.zip`; **♻ restore…** puts back
  whatever is missing from a backup (never overwrites), **📂 backups** opens that folder, and
  **✕ clear gallery…** deletes every render after making a backup first (type CLEAR to confirm). **⚡** next to reset
  puts the entire app back to first-launch state (with a typed confirmation); no files are
  ever deleted by it.

Every render is kept in `~/pixelmon-gallery/gui/<job>/` with a `job.json`.
LoRA presets (trigger tags, default strength and palette) live in `gui/presets.json`.
The factory presets are built by `~/ComfyUI/.venv/bin/python gui/make_starter_presets.py`
into `~/pixelmon-gallery/gui-presets/FACTORY/`; hand-tuned preset folders ship in [`presets/`](presets/README.md)
(copied in by `install.sh`) (`--try 4 NAME` renders candidate seeds to pick from;
presets you save yourself are never touched). The game-asset folders are built by
`~/ComfyUI/.venv/bin/python gui/make_game_presets.py` (only the missing ones; `--force NAME` redoes one).

---

## Full command reference (`pixelmon --help`)

The complete, self-documenting CLI — every flag, default in `[brackets]`:

```text
pixelmon — generate pixel-art sprites from a text prompt

USAGE
  pixelmon "a prompt" [options]

EXAMPLES
  pixelmon "a fierce dragon"                     best quality (the default)
  pixelmon "a knight on a bridge" --engine klein  FLUX.2 klein: follows the prompt better
  pixelmon "a fierce dragon" --art               full-res digital art, not pixels
  pixelmon "a spider" --style geometric          sharp, angular style guide
  pixelmon "a goblin" -n 8 --palette random      8 variations, random palettes
  pixelmon "a knight" --transparent --preview    transparent + zoomed preview
  pixelmon --batch "bat,skeleton,spider" -n 128  128 of each → own folders
  pixelmon --batch-file sprites.txt -n 4         a game's sprite list: 'key | prompt' rows
  pixelmon "a slime" --palette-from old.png      use an old sprite's colours
  pixelmon "a bandit" --animate "smoke from cigar"  looping animated GIF
  pixelmon --upscale photo.jpg --repair          fix JPEG damage, then 4x bigger
  pixelmon --fix-jpeg sprites.jpg --pixel-art    a JPEG of pixel art -> clean flat pixels, same size

OPTIONS
  prompt              what to draw (in quotes)
  -n, --number N      how many to make, each a different seed  [1]
  --batch "a,b,c"     round-robin subjects → a folder each (N of each)
  --batch-file FILE   a sprite list: 'key | prompt' rows (+ 'key | style | size | prompt'), files named by key
  --skip-existing     --batch/--batch-file/-n: only make the takes that aren't there yet (resume a list)
  --size N|WxH        square N, or non-square WxH e.g. 32x48  [128]
  --out N|WxH         exact final canvas size (default: --size); also with --snap-pixels
  --art               DIGITAL ART (not pixels): full-res illustration, no downscale  [1024]
  --raw               the LoRA's own full-res picture: pixel prompt + LoRA, no palette / downscale step
  --palette-strength F --art + --palette: pull colors toward the palette, 1 = exact (+ --dither)  [0.6]
  --post-sweep SPEC   render once, save every combination: 'angle_grid=pixel,hex;dither=none,bayer4;dither_amount=0.5,1'
  --palette NAME      none / random / a name (--list-palettes)  [none]
  --palette-from IMG  lock to a reference picture's own colours (sets --palette Custom)
  --palette-max N     --palette-from: most colours to take  [all up to 64, else 32]
  --engine NAME       sdxl, or klein = FLUX.2 klein: follows the prompt better, draws better, 4 steps  [sdxl]
  --colors N          no --palette: draw it in its own N best colours (0 = keep all)  [32 klein / 0]
  --style NAMES       append proven style guide(s) — see --list-styles
  --transparent       cut out background -> transparent PNG
  --cutout            cut out the subject with BiRefNet on the render server (any background)
  --cutout-key [TOL]  --cutout: also keep what's far from the bg colour (grey-on-grey parts)  [34]
  --cutout-model FILE background-removal model (models/background_removal/)  [birefnet]
  --fit-to OLD.png    fit the cut-out into an old sprite's footprint (same size + ground line)
  --fit-scale N       --fit-to canvas = old size x N  [4 art / 1 pixel]
  --mesh IMG          make a 3D model (.glb) of the picture's subject (Hunyuan3D 2 + Blender preview)
  --turnaround SRC    rotation sprites from a picture or a model: 3D -> N views -> painted to match
  --angles N          --turnaround: views around the model  [8]
  --elev DEG          --turnaround: camera height above eye level  [0]
  --shape SPEC        --mesh/--turnaround: build it from the outline: extrude[:DEPTH[,SHARE:DEPTH]] | lathe
  --shape-grid N      --shape: cells across the outline  [64]
  --lowpoly FACES     --mesh/--turnaround: faceted low-poly model (e.g. 400 faces)
  --texture           --mesh/--turnaround: + a clean, textured model (quads, UVs, baked picture)
  --texture-size PX   --texture: texture size  [1024 up to 1500 faces, else 2048]
  --texture-elev DEG  --texture: how high the picture was seen from  [guessed: 0/30/55]
  --blender CMD       Blender for 3D  [blender / org.blender.Blender flatpak]
  --mesh-model FILE   Hunyuan3D 2 checkpoint (models/checkpoints/)  [hunyuan3d-dit-v2_fp16]
  --upscale IMG|DIR   repair / enlarge a picture (or a folder) with an upscale model, e.g. a JPEG
  --upscale-model M   --upscale: model(s) in models/upscale_models/, M,N = a chain; none = no enlarging  [4x-realesrgan-x4plus]
  --repair [M]        --upscale: a JPEG-repair pass first (blocks, ringing, noise)  [1x-DeJPG-realplksr-otf]
  --upscale-to SIZE   --upscale: finished size: 2x, a long side (2048) or WxH; 1x + --repair = same size  [the model's]
  --fix-jpeg IMG|DIR  clean JPEG damage, same size (--upscale + --upscale-to 1x + --repair)
  --pixel-art         --upscale / --fix-jpeg: pixel art -> flat palette colours again (--palette to pick)
  --pixel-art-anyway  --pixel-art on a big picture that doesn't look like pixel art (refused otherwise)
  --list-upscalers    the upscale models each render server has
  --tile [x|y]        seamless tileable texture (+ a 3x3 _tiled_ preview)
  --dither [NAME]     dither between palette colors: bayer2/4/8/16, clustered, floyd-steinberg,
                        jarvis, stucki, burkes, sierra, sierra2, sierra-lite, atkinson  [floyd-steinberg]
  --dither-amount F   dither strength 0..1  [0.75]
  --snap-pixels       find the model's own pixel grid instead of shrinking to --out — extra crisp
  --snap-method M     unfake (model's own grid, reduced to --out) or snapper  [unfake]
  --color-match M     palette lock: oklab (perceptual) or redmean (classic)  [oklab]
  --fit-subject       crop to the subject first so it fills the frame — tiny sprites stay readable
  --despeckle N       remove stray color islands of <= N px (0 = off)  [2 / 0 klein]
  --pixel-angles F    EXPERIMENTAL: clean pixel-art edge angles (0 off, ~1.5)  [0]
  --angle-grid G      pixel / square / diagonal / isometric / hex / triangle  [pixel]
  --pixel-size WxH    exact art pixel size: 1x1, 2x1, 2x2, 4x1 … (fixes huge snapped pixels)  [auto]
  --thin-lines N      1-px outlines: thin dark strokes up to N px (0 off, ~4)  [0 / 3 klein]
  --thin-dark L       with --thin-lines: every shade darker than L (0-255) is outline  [0 / 40 klein]
  --fast              LCM mode: ~5x faster, slightly softer
  --seed N            lock / repeat a result (re-run a favorite)  [random]
  --steps N           refinement steps (more = slower)  [25 / 4 klein]
  --cfg N             prompt adherence (higher = stricter)  [7]
  --lora-strength N   how strongly to pixelate  [1.0]
  --bg-tolerance N    bg color match for --transparent  [16]
  --custom-hex "..."  colors for --palette Custom
  --list-palettes     show every palette name
  --list-styles       show every style guide
  --list-servers      each render server: up?, GPU, queue, has what this command needs?
  -h, --help          show this help
  --version           print the pixelmon version

ADVANCED
  --server NAMES      render on a remote ComfyUI (alias/host/URL); comma-list = render farm across GPUs  [local]
  --no-check          don't check the server has every node / input / model first
  --dry-run           show the jobs, prompts and where files go; send nothing
  --print-graph       print the first job's ComfyUI API graph (JSON) and exit
  --smooth MODE       render -> art pixels: mode / median / none, or cells (grid fitted to the picture)  [mode / cells klein]
  --filter MODE       downscale: nearest (crisp) / box (soft)  [nearest]
  --preview           also save an enlarged zoomed-in PNG
  --view-scale N      enlarge factor for --preview  [8]
  --negative "..."    negative prompt (what to avoid)
  --name NAME         output filename base  [from prompt]
  --res N             generation resolution, long side  [1024 / klein: by size]
  --pixel-grid N      art-grid long side before the resize to --size (0 = auto)  [0]
  --snap-colors N     colour cap for --snap-pixels (0 = auto)  [0]
  --sampler NAME      ksampler sampler  [euler / lcm]
  --scheduler NAME    ksampler noise schedule (karras, exponential …)  [normal / sgm_uniform]
  --base FILE         base model for the --engine  [sd_xl_base_1.0 / flux-2-klein-4b-fp8]
  --lora FILE         pixel-art LoRA for the --engine  [pixel-art-xl / pixelart_klein4b]
  --lcm-lora FILE     LCM LoRA (used with --fast)  [lcm-lora-sdxl]
  --no-lora           base model only (skip pixel LoRA)
  --steer DIR         steer toward a folder of reference images (IPAdapter)
  --steer-max N       most references taken from the folder (evenly sampled)  [16]
  --steer-weight-type T IPAdapter weight type (linear, composition …)  [style transfer]
  --steer-combine M   blend the refs: concat / average / norm average / add / subtract  [concat]
  --steer-model FILE  IPAdapter model (models/ipadapter/)  [ip-adapter-plus_sdxl_vit-h]
  --steer-clip FILE   CLIP-vision model (models/clip_vision/)  [CLIP-ViT-H-14-laion2B]
  --steer-start/--steer-end F when (fraction of steps) the refs apply  [0 / 1]
  --depth IMG         depth ControlNet: lock the camera angle + geometry of an image; the prompt sets the rest
  --depth-strength F  how strictly to follow the depth map, 0..2  [0.7]
  --depth-start/--depth-end F when (fraction of steps) the depth map applies  [0 / 0.65]
  --depth-raw         the --depth image is already a depth map (skip Depth Anything V2)
  --depth-mask-bg     cut out the foreground: all background depth goes black (no scenery)
  --depth-keep-bg     keep a plain backdrop's depth (it's blacked out automatically)
  --depth-only        make and save the processed depth map, then stop
  --depth-model FILE  depth ControlNet (models/controlnet/)  [controlnet-depth-sdxl-1.0]
  --depth-bg-model FILE background-removal model for --depth-mask-bg  [birefnet]
  --init IMG          img2img: start from an image (keeps its composition and, without --size, its shape)
  --control IMG       ControlNet: keep an image's shape, restyle it (--control-mode canny|tile)
  --control-strength F how strictly to follow the --control image, 0..2  [0.8]
  --control-end F     fraction of the steps the control applies for  [0.8]
  --control-model FILE ControlNet (models/controlnet/)  [controlnet-union-sdxl-promax]
  --canny-low/--canny-high F canny edge thresholds (lower = more edges)  [0.3 / 0.7]
  --inpaint-model FILE with --mask: an SDXL inpainting UNet (models/unet/) — paints new things far better
  --mask IMG          inpaint with --init: redraw only the mask's white area
  --mask-mode M       fill (draw something new) / blend (tweak what's there)  [fill]
  --mask-grow PX      blend margin around the mask  [6]
  --no-inpaint-crop   --mask: render the whole picture, not just the area around the mask
  --no-keep-outside   --mask: don't paste the result back onto the original
  --denoise F         with --init: how much to change, 0..1  [0.6]
  --steer-strength N  how strongly the refs influence the result  [0.7]
  --no-open           don't auto-open the result
  --show-prompt       print the exact positive/negative prompts sent to the model
  --exact-prompt      send the prompt + --negative word for word: no added prefix/suffix/styles/default negative
  --no-sprite-suffix  drop 'game sprite … solid background' (auto for 'scene background')
  --output-to DIR     move outputs into DIR (relative to cwd)
  --move-to-dirs      put a run in its own ./<prompt>/ folder
  --create-dirs       create output folders if missing
  --no-subdirs        with --batch/--output-to: dump all into one flat folder

ANIMATION  (EXPERIMENTAL — looping portrait gestures → GIF; best for glow/light. for crisp sprites, hand-animate a static render)
  --animate GESTURE   preset (blink/talk/glow/smoke/breathe) or free text
  --anim-region WHAT  what to auto-mask, e.g. "the cigar" (CLIPSeg)  [guessed]
  --anim-frames N     2 = toggle (blink); 3-5 = motion (smoke)  [preset]
  --anim-fps N        loop SPEED (frames/sec during the gesture)  [6]
  --anim-hold S       seconds the resting pose lingers  [1.2]
  --anim-denoise D    region change strength 0.3 subtle .. 0.9 strong  [0.65]
  --anim-loop MODE    pingpong / cycle / once-return  [preset]
  --anim-box L,T,R,B  manual mask box (fractions) if auto-mask misses
  --anim-res N        base/inpaint gen resolution (detail)  [768]

OUTPUT
  ~/ComfyUI/output/pixelmon/
  true-size _sprite_ PNG  (add --preview for an enlarged _preview_ PNG)

  TIP  explore with --fast, then re-run the --seed you liked (without --fast) for the full-quality keeper.
```

---

## How it works

```
prompt ──► ComfyUI API
            CheckpointLoader (SDXL base)
              └─ LoraLoader (Pixel Art XL / ega-art / dosart-vga …)  [─ LoraLoader (LCM) if --fast]
                   └─ [IPAdapter --steer] ─ [ControlNet --control] ─ [depth ControlNet --depth] ─ KSampler ─► VAEDecode ─► PixelArtPalette ─► SaveImage
                                                                        ▲
                                                   [--init img2img / --mask inpaint]
```

The custom **`PixelArtPalette`** node (`custom_nodes/pixelart_palette/`) is the
finishing pass that makes output a *true* sprite. Everything in it runs after the model
is done, so none of it changes what gets drawn:

1. **smooth** (mode/median filter) — flattens soft gradients so backgrounds don't
   shatter into speckle when quantized.
2. **downscale**, grid-aware, to the art grid (output size ÷ `--pixel-size`) — this
   is what keeps edges **crisp** instead of soft. (`--filter box` gives a soft look.)
3. **palette** lock — perceptual (redmean) color matching to a palette, optionally with
   **dithering** (Bayer, clustered or error diffusion) done in palette space.
4. **despeckle** — stray single-color islands of ≤ N px take their surroundings' color.
5. **1-px outlines** (`--thin-lines`) — strokes of the darkest color (with `--thin-dark L`, of every
   shade darker than L) are skeletonized to single-pixel lines; wider dark areas are kept. On by default
   with klein.
6. **pixel-art angles** (`--pixel-angles`, `--angle-grid`) — region edges are redrawn
   along clean integer-ratio angles (1:1, 2:1, 3:1 …, as in DRAW).
7. **transparent** (optional) — border flood-fill removes the background (hard 1-bit alpha).
8. **final resize** — each art pixel is scaled up to its `--pixel-size` (e.g. 2×1 wide
   pixels) to land exactly on `--out`.

The [settings atlas](docs/settings-atlas.html) shows each of these layers with real renders.

Palettes **auto-load** from `custom_nodes/pixelart_palette/gpl/*.GPL` — 56 are
bundled (PICO-8, DAWNBRINGER, ENDESGA, NES, Game Boy, C=64, VGA, QUAKE, and more).
To add one, drop a GIMP `.GPL` file (export from GIMP/Aseprite, or grab one from
[lospec.com](https://lospec.com/palette-list)) into that folder and restart — the
filename minus its ` (N)` count becomes the palette name. You can also add hex
lists directly to the `MY_PALETTES` dict in `palettes.py`.

---

## Lessons learned (the gotchas)

These cost real time; they're why the setup looks the way it does. **Items 1, 2,
4, 5 are AMD/ROCm-specific** — `install.sh`/`launch-comfyui.sh` handle them
automatically on AMD and skip them on NVIDIA. Item 3 applies to every vendor.

1. **`render` group, not just `video`.** ROCm talks to the GPU through `/dev/kfd`,
   which is owned by the `render` group. Without membership, `torch.cuda.device_count()`
   is `0` and `rocminfo` says *"not a member of render group"*. Fix:
   `sudo usermod -aG render $USER` then **log out/in**.
2. **`HSA_OVERRIDE_GFX_VERSION=10.3.0`.** The RX 6600 is **gfx1032**, which ROCm
   doesn't officially support — only gfx1030. This *runtime* env var makes it
   masquerade as gfx1030. (`PYTORCH_ROCM_ARCH` is build-time and does nothing here.)
3. **The model is everything.** SD 1.5 / SDXL-base downscaled = crushed photo, not
   pixel art. The **Pixel Art XL LoRA on SDXL** is what produces genuine sprites.
4. **SDXL can crash an 8 GB card.** A full-load run hung the `amdgpu` driver and
   green-screened the machine (a known RDNA2 + ROCm risk under sustained load).
   Fix/cushion: launch ComfyUI with **`--lowvram`** (streams the model from the
   62 GB of system RAM). Slightly slower, much safer. Remove it once you trust it.
5. **Enable persistent logs** so the *next* GPU hang is diagnosable:
   `sudo mkdir -p /var/log/journal && sudo systemctl restart systemd-journald`,
   then on a crash: `journalctl -k -b -1 | grep -i amdgpu`.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Wrong vendor detected | force it: `PIXELMON_GPU=nvidia\|amd\|cpu ./install.sh` (and same env for `launch-comfyui.sh`) |
| **(AMD)** `torch.cuda.is_available()` False / 0 devices | not in `render` group, or missing `HSA_OVERRIDE_GFX_VERSION=10.3.0` |
| **(AMD)** `rocminfo`: *"not a member of render group"* | `sudo usermod -aG render $USER`, log out/in |
| **(AMD)** machine hangs / green-screens during generation | run with `--lowvram` (auto on AMD in `launch-comfyui.sh`); prefer `--fast` |
| **(NVIDIA)** `torch.cuda.is_available()` False | NVIDIA driver not installed/loaded (`nvidia-smi` must work), or you got a CPU torch wheel — re-run `install.sh` |
| **(NVIDIA)** torch errors about unsupported arch (old card) | pin an older CUDA wheel: `cu124` → `cu121` on the torch line in `install.sh` |
| Output looks like a blurry photo, not pixels | you're not using the Pixel Art XL LoRA (`--no-lora` is on, or base model only) |
| First generation is slow | normal — it loads the 6.9 GB SDXL model; later runs reuse it |
| `Illegal instruction (core dumped)` when ComfyUI starts (older CPU) | a prebuilt wheel uses CPU instructions (e.g. AVX2) your CPU lacks. Find the culprit (`python -c "import kornia"` etc.) and remove it if optional — e.g. `pip uninstall -y kornia kornia_rs` (only used by ComfyUI post-processing nodes pixelmon doesn't need) |
| Server dies when you log out / close SSH | `loginctl enable-linger "$USER"` once, then run ComfyUI under `tmux` (see [Keep it running headless](#running-on-an-nvidia-box)) |
| `--server` job runs but no file appears locally | the result is fetched to `~/ComfyUI/output/pixelmon/` on the *client*; make sure that path is writable, or pass `--output-to DIR` |
| `… can't render this: PixelArtPalette doesn't know inputs …` | that box runs an older `pixelart_palette` node (or its ComfyUI wasn't restarted after an update): update `custom_nodes/` there and restart its ComfyUI. `pixelmon --list-servers` shows every box at once |
| `… isn't installed (LoraLoader)` / `(ControlNetLoader)` | the model isn't on that render server: run the `./download-models.sh --…` line printed under it on that box |
| `[pixelmon] ComfyUI exited while starting` | the end of `~/ComfyUI/server.log` is printed with it (a missing venv, the port taken, a bad flag) |
| a stopped run keeps the GPU busy | it shouldn't any more: Ctrl-C / Cancel clears this run's prompts. Prompts from runs killed with `kill -9` stay — clear them from the GUI's ⛔ or ComfyUI's queue |

---

## Repo layout

```
pixelmon/
├── README.md
├── README-WINDOWS-NVIDIA.md   Windows + NVIDIA (WSL2) setup guide
├── install.sh                 reproducible setup — auto-detects NVIDIA/AMD/CPU (venv + torch + links)
├── download-models.sh         fetch SDXL + Pixel Art XL + LCM + EGA-style LoRA (HF + Civitai)
├── pixelmon.py                the CLI brains (talks to ComfyUI's API); `pixelmon --version`
├── animate.py                 experimental --animate engine (region inpaint + CLIPSeg auto-mask → GIF)
├── sprites.py                 --moves / --effect: sprite animation (SDXL: per-frame inpaint; klein: pose + character pictures; strips + GIFs)
├── portrait.py                --portrait / --animate with klein: game portraits, still and moving
├── layers.py                  --layers: a picture taken apart into layers with klein
├── paintout.py                --paint-out / --paint-in: a marked place painted anew with klein
├── poses.py                   the 3D stick figure: moves, directions, OpenPose drawing
├── textures.py                --surface / --flatten / --maps: seam-safe resize, even light, material maps
├── sheet.py                   --sheet: contact sheets
├── colors.py                  a picture's colours (--palette-from, and the GUI's palette pick / .gpl export)
├── manifest.py                sprite lists (--batch-file, and the GUI's Sets tab)
├── tools/selfcheck.py         offline invariants (no server): run after touching pixelmon.py / animate.py / bin/
├── turnaround.py              --mesh / --turnaround: picture → 3D model (Hunyuan3D 2) → N angles → painted sprites
├── upscale.py                 --upscale / --repair / --pixel-art: JPEG repair, pixel-art clean, upscaling
├── tools/openmodeldb.py       download-models.sh --openmodeldb: find a model's direct download + checksum
├── blender/turnaround.py      the Blender side: renders a model from every angle (+ depth maps), low-poly, .glb export
├── shapes.py                  --shape: a model built from the picture's outline (extrude / lathe), glTF writer, preview
├── blender/texture.py         --texture: retopology, UV map, the picture baked into a texture
├── blender/open_model.py      the GUI's 🧊 Blender button: imports a model into Blender, framed
├── styles.json                --style guide snippets (edit / add your own)
├── servers.example.json       template for --server aliases (copy to servers.json, gitignored)
├── bin/pixelmon               wrapper: ensures the server is up, then runs pixelmon.py
├── bin/pixelmon-gui           launches the web GUI (gui/server.py)
├── gui/                       pixelmon-gui: server.py (stdlib), index.html, sets.py (Sets tab), presets.json (LoRA presets),
│                              make_starter_presets.py (builds the factory presets), presets_sync.py (tuned
│                              presets ↔ repo), layered.py (reads/writes layered PSD · XCF · ORA · DRAW files)
├── native/                    build_dataset.py: native-pixel EGA training sets from the LoRA dataset (experimental, not used by pixelmon yet)
├── docs/                      settings-atlas.html (every setting + how a render is built) and its pipeline/ images;
│                              3d-guide.html (3D for 2D artists) and its 3d-guide/ images
├── launch-comfyui.sh          ComfyUI launcher — auto-detects vendor (AMD: gfx override + render group + lowvram)
├── custom_nodes/
│   └── pixelart_palette/       the finishing node (smooth→downscale→palette/dither→cleanup→outlines→angles→transparent)
│       ├── nodes.py
│       ├── palettes.py         palette registry — add your own here
│       ├── thin_lines.py       1-px outlines (Zhang–Suen thinning)
│       ├── pixel_angles.py     pixel-art angle snapping + grids
│       ├── seamless.py         --tile: circular-padding UNet / VAE decode + 3x3 seam preview
│       └── web/                ComfyUI extension: loads the running pixelmon job onto the canvas
└── examples/                   sample sprites + the full style gallery (examples/README.md)
```

---

## Credits & licenses

- [ComfyUI](https://github.com/comfyanonymous/ComfyUI) — the engine (GPL-3.0)
- [SDXL base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) — Stability AI (CreativeML Open RAIL++-M)
- [Pixel Art XL](https://huggingface.co/nerijs/pixel-art-xl) — nerijs
- [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8) — Black Forest Labs (Apache-2.0), with adirik's [pixel-art LoRA](https://huggingface.co/adirik/pixel-art-lora-flux.2-klein-4B) (Apache-2.0)
- [LCM-LoRA SDXL](https://huggingface.co/latent-consistency/lcm-lora-sdxl) — Latent Consistency
- [EGA retro style SDXL](https://civitai.com/models/290771/ega-retro-style-sdxl) — the EGA/Wasteland look (commercial use + derivatives OK, no credit required)
- [CLIPSeg](https://huggingface.co/CIDAS/clipseg-rd64-refined) — CIDAS, text-prompted segmentation for `--animate` auto-masking
- [OpenModelDB](https://openmodeldb.info) — the upscale models `--upscale` uses; each keeps its own licence; [2x-AnimeSharpV4-Fast-RCAN-PU](https://openmodeldb.info/models/2x-AnimeSharpV4-Fast-RCAN-PU) by Kim2091 does `--pixel-art` (CC-BY-NC-SA)
  (Real-ESRGAN: BSD-3; 1x-DeJPG / 4x-Nomos2: CC-BY-4.0; Jaywreck3: WTFPL; UltraSharpV2: CC-BY-NC-SA-4.0)
- [spritefusion-pixel-snapper](https://github.com/Hugo-Dz/spritefusion-pixel-snapper) — Hugo Duprez (MIT), used by `--snap-pixels`

The code in this repo (the CLI, wrapper, launcher, and custom node) is released
under the MIT License — see `LICENSE`.

---

## Style gallery

Every `--style` rendered against the **same 12 subjects** (`castle, knight, dragon,
spaceship, starbase, alien, cowboy, bandit, banker, thug, treasure, halloween`) — and
crucially, with the **same seed per subject across every style**, so the *only* variable
between sheets is the style itself. `castle` in `dark` and `castle` in `mario` share an
identical seed/composition; the difference you see is purely the style. Full details +
the regenerate scripts: [`examples/`](examples/README.md).

> Hardware-palette looks (Game Boy, EGA, NES) are *exact* color sets — a text prompt
> can only nudge hue, so those styles **lock to a real palette** via `--palette`; the
> prompt just sets the vibe. Prompt-driven styles keep the model's own colors.

### Palette-locked (true hardware palettes)

| | |
|---|---|
| **8bit** — NES palette | **gameboy** — Game Boy DMG 4-shade green |
| ![8bit](examples/styles/8bit.png) | ![gameboy](examples/styles/gameboy.png) |
| **ega** — 16-color IBM EGA | **wasteland** — EGA, 1988 Wasteland CRPG |
| ![ega](examples/styles/ega.png) | ![wasteland](examples/styles/wasteland.png) |

### LoRA-driven

| | |
|---|---|
| **dosega** — dosegafx EGA LoRA + EGA palette | **r3tr0** — retro-game-art LoRA |
| ![dosega](examples/styles/dosega.png) | ![r3tr0](examples/styles/r3tr0.png) |
| **pixelartredmond** — PixelArtRedmond LoRA | |
| ![pixelartredmond](examples/styles/pixelartredmond.png) | |

### Prompt-driven (default Pixel Art XL LoRA)

| | |
|---|---|
| **clean** — crisp, flat shading | **detailed** — intricate shading, rich color |
| ![clean](examples/styles/clean.png) | ![detailed](examples/styles/detailed.png) |
| **minimal** — few colors, open space | **16bit** — vibrant SNES-era sprite |
| ![minimal](examples/styles/minimal.png) | ![16bit](examples/styles/16bit.png) |
| **geometric** — sharp angular forms | **outline** — bold outline, strong silhouette |
| ![geometric](examples/styles/geometric.png) | ![outline](examples/styles/outline.png) |
| **cute** — chibi mascot | **dark** — gritty, muted, ominous |
| ![cute](examples/styles/cute.png) | ![dark](examples/styles/dark.png) |
| **horror** — creepy, grotesque | **hyperlight** — Hyper Light Drifter neon |
| ![horror](examples/styles/horror.png) | ![hyperlight](examples/styles/hyperlight.png) |
| **deadcells** — fluid, glowing rim light | **blasphemous** — gothic, ornate, dark |
| ![deadcells](examples/styles/deadcells.png) | ![blasphemous](examples/styles/blasphemous.png) |
| **owlboy** — polished hi-bit, colorful | **stardew** — cozy farm-RPG |
| ![owlboy](examples/styles/owlboy.png) | ![stardew](examples/styles/stardew.png) |
| **dosrpg** — MS-DOS CRPG portrait, VGA | **darkest** — Darkest Dungeon ink gothic |
| ![dosrpg](examples/styles/dosrpg.png) | ![darkest](examples/styles/darkest.png) |
| **undertale** — simple, white-outline | **mario** — bright Nintendo platformer |
| ![undertale](examples/styles/undertale.png) | ![mario](examples/styles/mario.png) |
| **zelda** — SNES top-down action-RPG | **hollowknight** — inky monochrome gothic |
| ![zelda](examples/styles/zelda.png) | ![hollowknight](examples/styles/hollowknight.png) |
| **metroid** — moody sci-fi, armored | **finalfantasy** — 16-bit JRPG sprite |
| ![metroid](examples/styles/metroid.png) | ![finalfantasy](examples/styles/finalfantasy.png) |
| **pokemon** — cute creature, bold outline | |
| ![pokemon](examples/styles/pokemon.png) | |

*Combine styles with modifiers like `solo` (one centered subject), `item` (object icon),
or `portrait` (head-and-shoulders) — e.g. `--style "dark,solo"`. Full list: `pixelmon --list-styles`.*
