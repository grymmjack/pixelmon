#!/usr/bin/env bash
# Reproducible setup for pixelmon. Auto-detects the GPU vendor and installs the
# matching PyTorch: NVIDIA (CUDA) / AMD (ROCm) / CPU. Idempotent — safe to re-run.
# Does NOT download models (run ./download-models.sh after).
#
# Force a vendor with  PIXELMON_GPU=nvidia|amd|cpu ./install.sh  if needed.
# Pick a specific interpreter with  PYTHON=python3.11 ./install.sh
#
#   ./install.sh --client                 only the pixelmon commands: another ComfyUI does the rendering
#   ./install.sh --windows-comfyui DIR    --client, and set up the ComfyUI portable in DIR on Windows
#                                         (run it in WSL; DIR like /mnt/c/ComfyUI_windows_portable_amd)
set -euo pipefail

CLIENT=0 WIN=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --client) CLIENT=1 ;;
        --windows-comfyui) CLIENT=1; WIN="${2:-}"; WIN="${WIN%/}"; shift
            if [ ! -f "$WIN/ComfyUI/main.py" ] || [ ! -f "$WIN/python_embeded/python.exe" ]; then
                echo "No ComfyUI portable in '$WIN' (it should hold ComfyUI/ and python_embeded/)"; exit 1
            fi ;;
        -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
        *) echo "unknown option: $1 (see --help)"; exit 1 ;;
    esac
    shift
done

REPO="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
COMFY="${COMFYUI_DIR:-$HOME/ComfyUI}"

# Python: prefer 3.10, but accept any 3.10–3.12 (Debian 12 ships 3.11, 13 ships 3.13).
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
    for c in python3.10 python3.11 python3.12 python3; do
        command -v "$c" >/dev/null 2>&1 && { PY="$c"; break; }
    done
fi
command -v "$PY" >/dev/null 2>&1 || {
    echo "Need Python 3.10–3.12 (e.g. sudo apt install python3.11 python3.11-venv)"; exit 1; }

detect_gpu() {
    case "${PIXELMON_GPU:-}" in nvidia|amd|cpu|mps) echo "$PIXELMON_GPU"; return;; esac
    if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ]; then
        echo mps               # Apple Silicon -> PyTorch Metal (MPS) backend
    elif command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
        echo nvidia
    elif [ -x /usr/lib/wsl/lib/nvidia-smi ] && /usr/lib/wsl/lib/nvidia-smi -L >/dev/null 2>&1; then
        echo nvidia            # WSL2: driver libs live in /usr/lib/wsl/lib (not on PATH)
    elif [ -e /dev/kfd ] || command -v rocminfo >/dev/null 2>&1; then
        echo amd
    else
        echo cpu
    fi
}
if [ "$CLIENT" = 1 ]; then GPU=client; else GPU="$(detect_gpu)"; fi
if [ "$GPU" = amd ]; then . "$REPO/amd-gpu.sh"; fi

echo "==> repo:    $REPO"
echo "==> ComfyUI: $COMFY"
echo "==> python:  $PY ($("$PY" --version 2>&1))"
echo "==> GPU:     $GPU${AMD_GFX:+ ($AMD_GFX)}"
if [ "$GPU" = cpu ] && [ -e /dev/dxg ]; then
    echo "   ⚠  WSL, and no NVIDIA card. With an AMD card, stop here (Ctrl-C) and follow README-WINDOWS-AMD.md:"
    echo "      going on installs the CPU version, which is very slow."
    sleep 5
fi

# 1. ComfyUI engine
if [ "$CLIENT" = 0 ] && [ ! -d "$COMFY/.git" ]; then
    if [ -e "$COMFY/.pixelmon-client" ]; then
        echo "$COMFY only holds a --client install. Move it away, then run this again."; exit 1
    fi
    echo "==> cloning ComfyUI"
    git clone https://github.com/comfyanonymous/ComfyUI.git "$COMFY"
fi

# 2. venv + the right PyTorch + ComfyUI deps
if [ ! -x "$COMFY/.venv/bin/python" ]; then
    echo "==> creating venv ($PY)"
    "$PY" -m venv "$COMFY/.venv"
fi
VENV_PY="$COMFY/.venv/bin/python"
# Always invoke pip as `python -m pip` — robust even when the venv's bin/pip
# wrapper was never created (e.g. a venv made with --without-pip). Bootstrap the
# pip *module* first if it's missing, so we can reuse a pre-existing venv.
"$VENV_PY" -m pip --version >/dev/null 2>&1 || {
    echo "==> bootstrapping pip into the venv (ensurepip)"
    "$VENV_PY" -m ensurepip --upgrade
}
pip() { "$VENV_PY" -m pip "$@"; }
pip install --upgrade pip wheel
if [ "$CLIENT" = 1 ]; then
    [ -d "$COMFY/.git" ] || touch "$COMFY/.pixelmon-client"
    pip install pillow numpy opencv-python-headless
else
echo "==> installing torch for '$GPU' — the big one"
case "$GPU" in
    nvidia)
        # CUDA build. Pascal (Titan Xp, sm_61) is still supported by current wheels;
        # if a future wheel drops it, pin an older cuXX index here.
        pip install torch torchvision torchaudio \
            --index-url https://download.pytorch.org/whl/cu124 ;;
    amd)
        if [ "$AMD_FAMILY" = legacy ]; then   # RX 6000 series: the build pixelmon is tested on
            pip install torch==2.5.1+rocm6.2 torchvision==0.20.1+rocm6.2 torchaudio==2.5.1+rocm6.2 \
                --index-url https://download.pytorch.org/whl/rocm6.2
        else                                  # RX 7000 / 9000 series: rocm6.2 is older than the 9000s
            pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/rocm7.2
        fi ;;
    mps)
        # Apple Silicon: the default macOS arm64 wheels include the Metal (MPS) backend.
        pip install torch torchvision torchaudio ;;
    cpu)
        echo "   ⚠  no GPU detected — installing CPU torch (generation will be very slow)"
        pip install torch torchvision torchaudio ;;
esac
pip install -r "$COMFY/requirements.txt"
pip install opencv-python-headless        # --pixel-angles (pixel-art angle snapping) in the palette node
pip install --no-deps unfake               # --snap-pixels grid finder (--no-deps: it wants the desktop opencv, which needs libGL)
fi

# 3. link our files into place (this repo stays the source of truth)
link() { ln -sfn "$1" "$2"; echo "   linked $2 -> $1"; }
mkdir -p "$HOME/.local/bin" "$COMFY/custom_nodes"
chmod +x "$REPO/bin/pixelmon" "$REPO/launch-comfyui.sh"
link "$REPO/pixelmon.py"                   "$COMFY/pixelmon.py"
link "$REPO/custom_nodes/pixelart_palette" "$COMFY/custom_nodes/pixelart_palette"
if [ "$CLIENT" = 0 ]; then       # the rest is for the machine that renders
# IPAdapter node (for --steer reference-image steering). Models are optional and
# large, so they're fetched separately: ./download-models.sh --steer
IPADIR="$COMFY/custom_nodes/ComfyUI_IPAdapter_plus"
[ -d "$IPADIR/.git" ] || git clone --depth 1 https://github.com/cubiq/ComfyUI_IPAdapter_plus.git "$IPADIR" || true
# ControlNet preprocessors (Depth Anything V2 for --depth). Its requirements pull opencv-python, which
# needs libGL (absent on servers / WSL); the headless build of the same version works everywhere.
AUXDIR="$COMFY/custom_nodes/comfyui_controlnet_aux"
if [ ! -d "$AUXDIR/.git" ] && git clone --depth 1 https://github.com/Fannovel16/comfyui_controlnet_aux.git "$AUXDIR"; then
    grep -v -E '^(torch|torchvision)$' "$AUXDIR/requirements.txt" > "$AUXDIR/.pixelmon-req.txt"
    pip install -r "$AUXDIR/.pixelmon-req.txt" || echo "   ⚠ controlnet_aux requirements failed — --depth preprocessing unavailable"
    pip uninstall -y opencv-python opencv-contrib-python >/dev/null 2>&1 || true
    pip install opencv-contrib-python-headless || true
fi
fi
link "$REPO/bin/pixelmon"                  "$HOME/.local/bin/pixelmon"
link "$REPO/bin/pixelmon-gui"              "$HOME/.local/bin/pixelmon-gui"
link "$REPO/launch-comfyui.sh"             "$HOME/launch-comfyui.sh"
# curated preset folders (presets/<folder>/ + the images they use) -> the GUI; never overwrites
python3 "$REPO/gui/presets_sync.py" install || true
# (animate.py lives next to pixelmon.py in this repo and is imported by path —
#  no symlink needed; the realpath of the linked pixelmon.py points back here.)

# 4. render group — AMD/ROCm only (compute needs /dev/kfd, gated behind this group)
if [ "$GPU" = amd ] && [ -e /dev/kfd ]; then
    if ! id -nG | tr ' ' '\n' | grep -qx render; then
        echo "==> adding $USER to the 'render' group (ROCm GPU access)"
        sudo usermod -aG render "$USER"
        echo "   ⚠  LOG OUT AND BACK IN for this to take effect."
    fi
fi

if [ -n "$WIN" ]; then
    echo "==> setting up the ComfyUI in $WIN"
    NODE="$WIN/ComfyUI/custom_nodes/pixelart_palette"
    mkdir -p "$NODE"
    (cd "$REPO/custom_nodes/pixelart_palette" && tar --exclude=__pycache__ -cf - .) | tar --no-same-owner -xf - -C "$NODE"
    "$WIN/python_embeded/python.exe" -s -m pip install opencv-python-headless
    "$WIN/python_embeded/python.exe" -s -m pip install --no-deps unfake
    # Port 8189, not 8188: pixelmon expects its own Linux ComfyUI on 8188 and would try to start one
    printf '%s\r\n' '@echo off' 'cd /d "%~dp0"' \
        '.\python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build --port 8189 %*' 'pause' > "$WIN/run_pixelmon.bat"
    echo "   wrote $WIN/run_pixelmon.bat"
    if [ -e "$REPO/servers.json" ]; then
        echo "   you already have servers.json: add  \"windows\": \"http://127.0.0.1:8189\"  to it"
    else
        printf '{\n  "_default": "windows",\n  "windows": "http://127.0.0.1:8189"\n}\n' > "$REPO/servers.json"
        echo "   wrote servers.json: pixelmon renders on Windows by default"
    fi
fi
if [ "$CLIENT" = 1 ]; then
    echo
    echo "✅ pixelmon commands installed; they need a ComfyUI to render on (--server, or _default in servers.json)."
    if [ -n "$WIN" ]; then echo "   Next: COMFYUI_DIR=\"$WIN/ComfyUI\" ./download-models.sh --klein   then start run_pixelmon.bat on Windows"; fi
    echo "   Note: make sure ~/.local/bin is on your PATH."
    exit 0
fi

# 5. (optional) pixel-snapper for --snap-pixels — needs the Rust toolchain
SNAP="$REPO/tools/pixel-snapper"
if command -v cargo >/dev/null; then
    [ -d "$SNAP/.git" ] || git clone --depth 1 \
        https://github.com/Hugo-Dz/spritefusion-pixel-snapper.git "$SNAP"
    echo "==> building pixel-snapper (for --snap-pixels)…"
    (cd "$SNAP" && cargo build --release) && echo "   pixel-snapper ready"
else
    echo "==> no cargo found — skipping pixel-snapper; --snap-pixels will be unavailable"
    echo "    (install Rust via https://rustup.rs then re-run, if you want it)"
fi

LOGIN_NOTE=""
[ "$GPU" = amd ] && LOGIN_NOTE="
   2) log out/in once if you were just added to 'render'"
cat <<EOF

✅ install done ($GPU).
   1) ./download-models.sh        # ~7.9 GB of models (Hugging Face + Civitai)$LOGIN_NOTE
   3) pixelmon "a fierce dragon"

   Note: make sure ~/.local/bin is on your PATH.
EOF
