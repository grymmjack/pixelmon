"""PixelArtPalette — turn a 512px SD render into a true, palette-locked sprite.

Pipeline:  downscale (real pixels) -> quantize to palette -> upscale for viewing.

Outputs two images:
  * "pixels"  — the true small sprite (e.g. 64x64). SaveImage this for real assets.
  * "preview" — the same image upscaled with nearest-neighbour, just so you can
                actually see it. PreviewImage / SaveImage this to eyeball results.
"""
import os
import subprocess
import tempfile

import numpy as np
import torch
from PIL import Image, ImageFilter

from .cells import auto_palette, cells
from .palettes import ALL_PALETTES, parse_palette
from .pixel_angles import ANGLE_SETS, snap_angles
from .seamless import TILE_MODES, CircularVAEDecode, SeamlessTile, TilePreview
from .thin_lines import thin_lines

_RESAMPLE = {"nearest": Image.NEAREST, "box (area average)": Image.BOX}


# ---------------------------------------------------------------------------
# Image <-> ComfyUI tensor helpers. ComfyUI IMAGE = float32 [B,H,W,C] in [0,1].
# ---------------------------------------------------------------------------
def _tensor_to_pil(img):
    arr = (img[0].cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _pil_to_tensor(pil):
    if pil.mode not in ("RGB", "RGBA"):     # keep alpha if present; else RGB
        pil = pil.convert("RGB")
    arr = np.asarray(pil, dtype=np.float32) / 255.0
    return torch.from_numpy(arr)[None, ]


# ---------------------------------------------------------------------------
# >>> THE COLOR-MAPPING DECISION lives here <<<
#
# Given every pixel of the downscaled image and the palette, decide which
# palette color each pixel becomes. This is the heart of "locking" an image to
# a palette, and there are real trade-offs in HOW you measure "closest color":
#
#   - Plain RGB Euclidean (implemented below): fast, simple, but RGB distance
#     doesn't match how the eye perceives color, so it can pick a technically-
#     close-but-visually-off swatch (e.g. a muddy brown over a cleaner one).
#   - Perceptual weighting: the human eye is most sensitive to green, least to
#     blue. Weighting the channels (or using the cheap "redmean" approximation)
#     usually picks colors that *look* more right.
#
# `pixels` is an (N, 3) int array of RGB values; `palette` is (P, 3) int.
# Return an (N,) int array of indices into `palette` — one per pixel.
# ---------------------------------------------------------------------------
# How "nearest palette color" is measured; PixelArtPalette.process sets it per render.
#   oklab   — distance in OKLab, a perceptual color space: keeps hue and lightness the way the eye sees them,
#             so a color the palette lacks lands on the closest-looking swatch (default)
#   redmean — the older cheap RGB approximation: green weighted most, red/blue weights shift with redness
COLOR_METRIC = "oklab"


def _oklab(rgb):
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lms = np.cbrt(c @ np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                                [0.2119034982, 0.6806995451, 0.1073969566],
                                [0.0883024619, 0.2817188376, 0.6299787005]]).T)
    return lms @ np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                           [1.9779984951, -2.4285922050, 0.4505937099],
                           [0.0259040371, 0.7827717662, -0.8086757660]]).T


def nearest_indices(pixels, palette):
    px = np.asarray(pixels).reshape(-1, 3).astype(np.float64)   # (N,3)
    pal = np.asarray(palette).astype(np.float64)                # (P,3)
    out = np.empty(len(px), np.int64)
    step = 16384                                                # chunks: the (N,P) table stays small for big palettes
    if COLOR_METRIC == "oklab":
        P = _oklab(pal)
        for i in range(0, len(px), step):
            a = _oklab(px[i:i + step])
            out[i:i + step] = ((a[:, None, :] - P[None]) ** 2).sum(-1).argmin(1)
        return out
    for i in range(0, len(px), step):
        q = px[i:i + step]
        rmean = (q[:, None, 0] + pal[None, :, 0]) * 0.5
        dr, dg, db = (q[:, None, k] - pal[None, :, k] for k in range(3))
        out[i:i + step] = ((2 + rmean / 256.0) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256.0) * db * db).argmin(1)
    return out


def _quantize_flat(small_rgb, palette_rgb):
    """Map each pixel to its nearest palette color (no dithering)."""
    h, w, _ = np.asarray(small_rgb).shape
    flat = np.asarray(small_rgb).reshape(-1, 3)
    pal = np.array(palette_rgb, dtype=np.int32)
    idx = nearest_indices(flat, pal)
    out = pal[idx].reshape(h, w, 3).astype(np.uint8)
    return Image.fromarray(out, "RGB")


# ---------------------------------------------------------------------------
# Dithering against the palette. Two families:
#   ordered  — a fixed threshold matrix nudges each pixel before the nearest-
#              color pick, giving the regular cross-hatch patterns of EGA/VGA-era
#              art (Bayer) or print-style dots (clustered).
#   error diffusion — each pixel's quantization error is pushed onto unvisited
#              neighbours by a kernel; scanned serpentine (alternate row
#              direction) so the error doesn't drag into diagonal "worms".
# `amount` (0..1) scales the effect: the ordered threshold spread, or the share
# of error diffused. Kernels are the canonical published ones (dx, dy, weight).
# ---------------------------------------------------------------------------
_DIFFUSION = {
    "floyd-steinberg": (16, [(1, 0, 7), (-1, 1, 3), (0, 1, 5), (1, 1, 1)]),
    "jarvis": (48, [(1, 0, 7), (2, 0, 5), (-2, 1, 3), (-1, 1, 5), (0, 1, 7), (1, 1, 5), (2, 1, 3),
                    (-2, 2, 1), (-1, 2, 3), (0, 2, 5), (1, 2, 3), (2, 2, 1)]),
    "stucki": (42, [(1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4), (0, 1, 8), (1, 1, 4), (2, 1, 2),
                    (-2, 2, 1), (-1, 2, 2), (0, 2, 4), (1, 2, 2), (2, 2, 1)]),
    "burkes": (32, [(1, 0, 8), (2, 0, 4), (-2, 1, 2), (-1, 1, 4), (0, 1, 8), (1, 1, 4), (2, 1, 2)]),
    "sierra": (32, [(1, 0, 5), (2, 0, 3), (-2, 1, 2), (-1, 1, 4), (0, 1, 5), (1, 1, 4), (2, 1, 2),
                    (-1, 2, 2), (0, 2, 3), (1, 2, 2)]),
    "sierra2": (16, [(1, 0, 4), (2, 0, 3), (-2, 1, 1), (-1, 1, 2), (0, 1, 3), (1, 1, 2), (2, 1, 1)]),
    "sierra-lite": (4, [(1, 0, 2), (-1, 1, 1), (0, 1, 1)]),
    "atkinson": (8, [(1, 0, 1), (2, 0, 1), (-1, 1, 1), (0, 1, 1), (1, 1, 1), (0, 2, 1)]),  # diffuses 6/8
}


def _bayer(n):
    m = np.array([[0]])
    while m.shape[0] < n:
        m = np.block([[4 * m, 4 * m + 2], [4 * m + 3, 4 * m + 1]])
    return m


_ORDERED = {
    "bayer2": _bayer(2), "bayer4": _bayer(4), "bayer8": _bayer(8), "bayer16": _bayer(16),
    "clustered": np.array([[12, 5, 6, 13], [4, 0, 1, 7], [11, 3, 2, 8], [15, 10, 9, 14]]),
}

DITHER_METHODS = ["none"] + list(_ORDERED) + list(_DIFFUSION)


def _palette_lut(pal):
    """Nearest-palette-index lookup table over a 64^3 RGB cube (same redmean
    metric as nearest_indices), so per-pixel error diffusion stays fast."""
    lv = np.arange(64) * 4 + 2
    cube = np.stack(np.meshgrid(lv, lv, lv, indexing="ij"), -1).reshape(-1, 3)
    return nearest_indices(cube, pal).reshape(64, 64, 64)


def _quantize_dither(small_rgb, palette_rgb, method="floyd-steinberg", amount=1.0):
    """Dither `small_rgb` down to `palette_rgb` with an ordered or error-diffusion method."""
    pal = np.array(palette_rgb, dtype=np.int32)
    src = np.asarray(small_rgb.convert("RGB"), dtype=np.float64)
    h, w, _ = src.shape
    amount = float(max(0.0, min(1.0, amount)))

    if method in _ORDERED:
        m = _ORDERED[method]
        n = m.size
        thr = (m + 0.5) / n - 0.5                                   # centred, in -0.5..0.5
        tile = np.tile(thr, (h // m.shape[0] + 1, w // m.shape[1] + 1))[:h, :w]
        spread = 255.0 / max(1.0, len(pal) ** (1 / 3)) * amount     # ~ one palette step
        nudged = np.clip(src + tile[..., None] * spread, 0, 255)
        idx = nearest_indices(nudged.reshape(-1, 3).astype(np.int32), pal)
        return Image.fromarray(pal[idx].reshape(h, w, 3).astype(np.uint8), "RGB")

    div, kernel = _DIFFUSION.get(method, _DIFFUSION["floyd-steinberg"])
    lut = _palette_lut(pal)
    buf = src.copy()
    out = np.zeros((h, w), dtype=np.int32)
    for y in range(h):
        rev = y % 2 == 1                                            # serpentine
        xs = range(w - 1, -1, -1) if rev else range(w)
        for x in xs:
            old = np.clip(buf[y, x], 0, 255)
            i = lut[int(old[0]) >> 2, int(old[1]) >> 2, int(old[2]) >> 2]
            out[y, x] = i
            err = (old - pal[i]) * (amount / div)
            for dx, dy, wt in kernel:
                nx, ny = (x - dx if rev else x + dx), y + dy
                if 0 <= nx < w and ny < h:
                    buf[ny, nx] += err * wt
    return Image.fromarray(pal[out].astype(np.uint8), "RGB")


def _despeckle(pixels_rgb, max_size, passes=2):
    """Remove stray noise: every same-color island of <= max_size pixels
    (8-connected, so 1px diagonal lines survive as one component) is recolored
    to the most common color touching it. Runs after palette quantization, where
    anti-aliased SDXL edges leave lone pixels of whichever palette color was
    nearest."""
    from collections import Counter, deque

    arr = np.asarray(pixels_rgb.convert("RGB"), dtype=np.int32)
    h, w, _ = arr.shape
    nbrs = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for _ in range(passes):
        ids = (arr[..., 0] << 16) | (arr[..., 1] << 8) | arr[..., 2]
        seen = np.zeros((h, w), dtype=bool)
        out = ids.copy()
        changed = False
        for y0 in range(h):
            for x0 in range(w):
                if seen[y0, x0]:
                    continue
                c = ids[y0, x0]
                comp, border = [], Counter()
                q = deque([(y0, x0)])
                seen[y0, x0] = True
                while q:
                    y, x = q.popleft()
                    comp.append((y, x))
                    for dy, dx in nbrs:
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < h and 0 <= nx < w:
                            if ids[ny, nx] == c:
                                if not seen[ny, nx]:
                                    seen[ny, nx] = True
                                    q.append((ny, nx))
                            else:
                                border[ids[ny, nx]] += 1
                if len(comp) <= max_size and border:
                    fill = border.most_common(1)[0][0]
                    for y, x in comp:
                        out[y, x] = fill
                    changed = True
        arr = np.stack([(out >> 16) & 255, (out >> 8) & 255, out & 255], axis=-1)
        if not changed:
            break
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def _make_transparent(pixels_rgb, tolerance):
    """Flood-fill from the borders to cut out a solid background -> RGBA.

    Only background-colored pixels CONNECTED to the image edge are cleared, so
    same-colored pixels *inside* the subject are kept. Produces hard (1-bit)
    alpha — what pixel-art sprites want, no soft matte fringe.
    """
    from collections import deque

    arr = np.asarray(pixels_rgb.convert("RGB"), dtype=np.int16)
    h, w, _ = arr.shape

    # Background color = the most common color along the four borders.
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]]).reshape(-1, 3)
    colors, counts = np.unique(border, axis=0, return_counts=True)
    bg = colors[counts.argmax()]
    is_bg = np.abs(arr - bg).sum(axis=2) <= tolerance

    # BFS inward from every border pixel that matches the background.
    visited = np.zeros((h, w), dtype=bool)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg[y, x] and not visited[y, x]:
                visited[y, x] = True
                dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg[ny, nx]:
                visited[ny, nx] = True
                dq.append((ny, nx))

    alpha = np.where(visited, 0, 255).astype(np.uint8)
    rgba = np.dstack([arr.astype(np.uint8), alpha])
    return Image.fromarray(rgba, "RGBA")


def _wrap_pad(pil, px, py):
    """Pad with the image's own opposite edges (as if tiled), so filters see across the seam."""
    a = np.asarray(pil)
    pad = ((py, py), (px, px)) + ((0, 0),) * (a.ndim - 2)
    return Image.fromarray(np.pad(a, pad, mode="wrap"))


def _wrap_filter(pil, filt, margin, tile):
    """pil.filter(filt), wrap-aware on the axes a seamless texture tiles along."""
    if tile == "off":
        return pil.filter(filt)
    px = margin if tile in ("both", "x") else 0
    py = margin if tile in ("both", "y") else 0
    out = _wrap_pad(pil, px, py).filter(filt)
    return out.crop((px, py, px + pil.width, py + pil.height))


def _snapper_bin():
    """Locate the spritefusion-pixel-snapper binary (env override or repo build)."""
    env = os.environ.get("PIXELMON_SNAPPER")
    if env and os.path.exists(env):
        return env
    # realpath: this file is reached via a symlink (~/ComfyUI/...), resolve to the real repo
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    cand = os.path.join(root, "tools", "pixel-snapper", "target", "release",
                        "spritefusion-pixel-snapper")
    return cand if os.path.exists(cand) else None


def _snap_pixels(pil_img, k_colors, pixel_size=None):
    """Run Hugo-Dz/spritefusion-pixel-snapper on a messy AI image -> clean,
    grid-snapped RGB. Auto-detects the pixel grid; k_colors caps the palette."""
    binp = _snapper_bin()
    if not binp:
        raise RuntimeError(
            "pixel-snapper not built. Build it once with:\n"
            "  cd ~/pixelmon/tools/pixel-snapper && cargo build --release\n"
            "(or run ~/pixelmon/install.sh). Needs the Rust toolchain.")
    with tempfile.TemporaryDirectory() as td:
        ip, op = os.path.join(td, "in.png"), os.path.join(td, "out.png")
        pil_img.convert("RGB").save(ip)
        cmd = [binp, ip, op, str(int(k_colors))]
        if pixel_size:
            cmd += ["--pixel-size", str(pixel_size)]
        subprocess.run(cmd, check=True, capture_output=True, timeout=180)
        return Image.open(op).convert("RGB").copy()


def _unfake_pixels(pil_img):
    """Recover the model's OWN pixel grid with unfake (jenissimo/unfake.py): it measures the block size the
    model drew, snaps to it and keeps each block's dominant color. Colors are left alone (max_colors=256
    skips unfake's quantizer) — the palette step after this does the color work."""
    try:
        from unfake import pixel as unfake_pixel
    except ImportError:
        raise RuntimeError("unfake isn't installed in ComfyUI's Python. Install it once with:\n"
                           "  ~/ComfyUI/.venv/bin/pip install --no-deps unfake   (it needs numpy, pillow and opencv-python-headless)")
    import asyncio
    import concurrent.futures
    import logging
    logging.getLogger("unfake.py").setLevel(logging.WARNING)
    run = lambda: asyncio.run(unfake_pixel.process_image(pil_img.convert("RGB"), max_colors=256,
                                                         downscale_method="dominant"))
    with concurrent.futures.ThreadPoolExecutor(1) as ex:   # own thread: ComfyUI may already run an event loop
        return ex.submit(run).result()["image"].convert("RGB")


def _unfake_tile(pil_img, k, tile):
    """unfake for SEAMLESS tiles: cropping to the grid would cut the wrap, so instead line the model's grid
    up by ROLLING the image (it wraps, nothing is lost), then reduce exactly k x k blocks to the canvas."""
    try:
        from unfake.pixel import find_optimal_crop
    except ImportError:
        raise RuntimeError("unfake isn't installed in ComfyUI's Python. Install it once with:\n"
                           "  ~/ComfyUI/.venv/bin/pip install --no-deps unfake   (it needs numpy, pillow and opencv-python-headless)")
    a = np.asarray(pil_img.convert("RGB"))
    dx, dy = find_optimal_crop(np.asarray(pil_img.convert("L")), k)
    a = np.roll(a, (-dy if tile in ("both", "y") else 0, -dx if tile in ("both", "x") else 0), axis=(0, 1))
    return _block_dominant(Image.fromarray(a), k)


def _fit_subject(pil_img, aspect, tolerance):
    """Crop the full-res render to its subject (the background is flood-filled in from the edges, as for a
    transparent cutout), with a small margin, widened to the canvas aspect — so the subject FILLS the frame
    before the big reduction. A 16px sprite gets twice the pixels on the subject. Unchanged if nothing is found."""
    sw = 256
    small = pil_img.convert("RGB").resize((sw, max(1, round(sw * pil_img.height / pil_img.width))), Image.NEAREST)
    alpha = np.asarray(_make_transparent(small, max(tolerance, 32)))[:, :, 3]
    ys, xs = np.nonzero(alpha)
    if not len(xs) or alpha.all():
        return pil_img
    fx, fy = pil_img.width / small.width, pil_img.height / small.height
    x0, y0, x1, y1 = xs.min() * fx, ys.min() * fy, (xs.max() + 1) * fx, (ys.max() + 1) * fy
    pad = 0.04 * max(x1 - x0, y1 - y0)
    w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    w, h = (h * aspect, h) if w / h < aspect else (w, w / aspect)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bx, by = round(cx - w / 2), round(cy - h / 2)
    border = np.concatenate([np.asarray(small)[0], np.asarray(small)[-1]])
    cols, counts = np.unique(border, axis=0, return_counts=True)
    canvas = Image.new("RGB", (max(1, round(w)), max(1, round(h))), tuple(int(c) for c in cols[counts.argmax()]))
    canvas.paste(pil_img.convert("RGB"), (-bx, -by))           # outside the render = background color
    return canvas


def _block_dominant(img, k):
    """Shrink by an exact integer k: each k x k block becomes its most common color (ties -> first seen)."""
    a = np.asarray(img.convert("RGB"))
    h, w = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    blocks = a[:h, :w].reshape(h // k, k, w // k, k, 3).transpose(0, 2, 1, 3, 4).reshape(h // k, w // k, k * k, 3)
    keys = (blocks[..., 0].astype(np.int32) << 16) | (blocks[..., 1].astype(np.int32) << 8) | blocks[..., 2]
    out = np.empty(keys.shape[:2], np.int32)
    for y in range(keys.shape[0]):
        for x in range(keys.shape[1]):
            v, c = np.unique(keys[y, x], return_counts=True)
            out[y, x] = v[c.argmax()]
    rgb = np.stack([(out >> 16) & 255, (out >> 8) & 255, out & 255], -1).astype(np.uint8)
    return Image.fromarray(rgb)


class PixelArtPalette:
    @classmethod
    def INPUT_TYPES(cls):
        palette_names = ["none"] + list(ALL_PALETTES.keys()) + ["Custom"]
        return {
            "required": {
                "image": ("IMAGE",),
                "downscale_to": ("INT", {"default": 128, "min": 8, "max": 1024, "step": 1}),
                "palette": (palette_names,),
                "dithering": (DITHER_METHODS,),
                "downscale_filter": (list(_RESAMPLE.keys()), {"default": "nearest"}),
                "view_scale": ("INT", {"default": 8, "min": 1, "max": 32, "step": 1}),
            },
            "optional": {
                "smooth": (["mode", "median", "none", "cells"], {"default": "mode"}),   # cells = cells.py
                "pixel_grid": ("INT", {"default": 128, "min": 32, "max": 1024, "step": 8}),
                "transparent_bg": ("BOOLEAN", {"default": False}),
                "bg_tolerance": ("INT", {"default": 16, "min": 0, "max": 128, "step": 1}),
                "snap_pixels": ("BOOLEAN", {"default": False}),
                "snap_colors": ("INT", {"default": 0, "min": 0, "max": 256, "step": 1}),
                "snap_method": (["unfake", "snapper"], {"default": "unfake"}),
                "fit_subject": ("BOOLEAN", {"default": False}),
                "color_match": (["oklab", "redmean"], {"default": "oklab"}),
                "out_width": ("INT", {"default": 0, "min": 0, "max": 1024, "step": 1}),
                "out_height": ("INT", {"default": 0, "min": 0, "max": 1024, "step": 1}),
                "despeckle": ("INT", {"default": 2, "min": 0, "max": 64, "step": 1}),
                "dither_amount": ("FLOAT", {"default": 0.75, "min": 0.0, "max": 1.0, "step": 0.05}),
                "pixel_angles": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 3.0, "step": 0.25}),
                "angle_grid": (list(ANGLE_SETS.keys()), {"default": "pixel"}),
                "thin_lines": ("INT", {"default": 0, "min": 0, "max": 12, "step": 1}),  # 0 = off; max stroke width
                "thin_dark": ("INT", {"default": 0, "min": 0, "max": 255, "step": 1}),  # thin every shade darker than this, not only the darkest
                "pixel_w": ("INT", {"default": 0, "min": 0, "max": 32, "step": 1}),   # 0 = auto
                "pixel_h": ("INT", {"default": 0, "min": 0, "max": 32, "step": 1}),
                "custom_hex": ("STRING", {"default": "", "multiline": True}),
                "auto_colors": ("INT", {"default": 0, "min": 0, "max": 256, "step": 1}),   # palette none: reduce to the picture's own N colours
                "cut_mask": ("IMAGE",),    # smooth = cells: a cut-out mask of the picture, reduced on the same grid
                "tile": (["off"] + TILE_MODES, {"default": "off"}),   # seamless texture: wrap at the edges
            },
        }

    RETURN_TYPES = ("IMAGE", "IMAGE", "IMAGE")
    RETURN_NAMES = ("pixels", "preview", "cut_mask")
    FUNCTION = "process"
    CATEGORY = "image/pixel art"

    def process(self, image, downscale_to, palette, dithering,
                downscale_filter, view_scale, smooth="mode", pixel_grid=128,
                custom_hex="", transparent_bg=False, bg_tolerance=16,
                snap_pixels=False, snap_colors=0, snap_method="snapper", fit_subject=False, color_match="oklab", out_width=0, out_height=0, despeckle=2,
                dither_amount=0.75, pixel_angles=0.0, angle_grid="pixel", pixel_w=0, pixel_h=0, thin_lines_w=0, tile="off", auto_colors=0, cut_mask=None, **kw):
        global COLOR_METRIC
        COLOR_METRIC = color_match if color_match in ("oklab", "redmean") else "oklab"
        palette_rgb = None if palette == "none" else parse_palette(palette, custom_hex)

        pil = _tensor_to_pil(image)
        if fit_subject and tile == "off":
            ow, oh = (out_width, out_height) if out_width > 0 and out_height > 0 else (downscale_to, downscale_to)
            pil = _fit_subject(pil, ow / oh, bg_tolerance)

        # --- Grid-aware, crisp downscale ---------------------------------------
        # Pixel Art XL paints ~8px blocks at 1024 — i.e. a ~128px LOGICAL image.
        # To stay sharp we FIRST recover that native grid (flatten each block to
        # its dominant color, then shrink), THEN integer-reduce to the requested
        # size with nearest. A single big reduction instead samples mid-block
        # noise, which is what made small sprites look fuzzy/speckled.
        def flatten_shrink(src, target_long, resample):
            sw, sh = src.size
            if smooth in ("mode", "median") and max(sw, sh) > target_long:
                block = max(3, int(round(max(sw, sh) / target_long)) | 1)   # odd >= 3
                fil = ImageFilter.ModeFilter if smooth == "mode" else ImageFilter.MedianFilter
                src = _wrap_filter(src, fil(size=block), block, tile)
            scl = target_long / max(sw, sh)
            return src.resize((max(1, round(sw * scl)), max(1, round(sh * scl))), resample=resample)

        # Fixed pixel size (e.g. 2x1 = wide EGA/CGA pixels): the art grid is the output canvas divided by
        # the pixel size, and every art pixel becomes exactly pixel_w x pixel_h output pixels at the end.
        # unfake: first recover the grid the model really drew; the exact canvas is applied after that.
        # A seamless tile needs whole k x k blocks (unfake's grid crop would cut the wrap) — when the canvas
        # doesn't divide the render evenly, the tile falls back to the normal wrap-aware shrink.
        unfake = snap_pixels and snap_method == "unfake"
        tile_k = (pil.width // out_width if unfake and tile != "off" and out_width > 0 and out_height > 0
                  and pil.width % out_width == 0 and pil.height % out_height == 0
                  and pil.width // out_width == pil.height // out_height else 0)
        if unfake and tile != "off" and not tile_k:
            unfake = snap_pixels = False
        uf_small = None
        if unfake and not tile_k:
            uf_small = _unfake_pixels(pil)
            if out_width > 0 and out_height > 0 and max(uf_small.size) < 0.95 * max(out_width, out_height):
                # the grid unfake found is COARSER than the canvas (a model that draws no clean grid, e.g. a
                # photoreal checkpoint, makes it guess big blocks) — stretching it up would lose detail, so
                # step aside and shrink the render to the canvas the normal way
                uf_small, unfake, snap_pixels = None, False, False
        grid = None
        if pixel_w > 0 and pixel_h > 0 and out_width > 0 and out_height > 0 and not unfake:
            grid = (max(1, round(out_width / pixel_w)), max(1, round(out_height / pixel_h)))

        if smooth == "cells" and not snap_pixels:
            # cells: straight to the art grid, its lines moved onto the edges the model drew (cells.py)
            if not grid:
                cw, ch = (out_width, out_height) if out_width > 0 and out_height > 0 else pil.size
                k = min(downscale_to, pixel_grid) / max(cw, ch)
                grid = (max(1, round(cw * k)), max(1, round(ch * k)))
            if cut_mask is None:
                small = cells(pil, *grid)
            else:
                small, small_mask = cells(pil, *grid, mask=_tensor_to_pil(cut_mask))
                cut_mask = _pil_to_tensor(small_mask)
        elif grid:
            gw, gh = grid
            if snap_pixels:
                # the snapper cleans up at our grid instead of guessing its own (often far too coarse) one
                k = snap_colors or (64 if palette != "none" else 24)
                small = _snap_pixels(pil, k, pixel_size=max(1, round(pil.width / gw)))
                small = small.resize((gw, gh), Image.NEAREST)
            else:
                src = pil
                if smooth in ("mode", "median"):
                    block = max(3, int(round(pil.width / gw)) | 1)
                    fil = ImageFilter.ModeFilter if smooth == "mode" else ImageFilter.MedianFilter
                    src = _wrap_filter(pil, fil(size=block), block, tile)
                small = src.resize((gw, gh), resample=_RESAMPLE[downscale_filter])
        elif tile_k:
            small = _unfake_tile(pil, tile_k, tile)        # seamless: exact blocks, no crop
        elif unfake:
            small = uf_small
            if out_width > 0 and out_height > 0 and max(small.size) > max(out_width, out_height):
                # the model drew finer than the canvas (Pixel Art XL: a 128 grid for a 64 sprite): reduce the
                # CLEAN grid, block by block — far sharper than shrinking the raw render
                k = max(small.size) / max(out_width, out_height)
                small = (_block_dominant(small, round(k)) if abs(k - round(k)) < 0.05
                         else flatten_shrink(small, max(out_width, out_height), Image.NEAREST))
        elif snap_pixels:
            # Hand the raw render to the pixel-snapper: it auto-detects the true
            # grid and outputs a perfect, grid-aligned sprite — REPLACING the
            # downscale (the snapper decides the native res; out_width/out_height
            # below still force the final canvas if given).
            # A palette will re-quantize after, so keep colors generous here.
            k = snap_colors or (64 if palette != "none" else 24)
            small = _snap_pixels(pil, k)
        elif downscale_to < pixel_grid:
            grid_img = flatten_shrink(pil, pixel_grid, _RESAMPLE[downscale_filter])  # -> ~128, clean
            gw, gh = grid_img.size
            scl = downscale_to / pixel_grid
            small = grid_img.resize((max(1, round(gw * scl)), max(1, round(gh * scl))),
                                    resample=Image.NEAREST)                          # integer reduce
        else:
            small = flatten_shrink(pil, min(downscale_to, pixel_grid), _RESAMPLE[downscale_filter])

        # Seamless: run the native-grid steps on a 3x3 tiling and keep the middle, so dither error,
        # speckle islands, thin lines and angle snapping all carry across the edges like a real tile.
        if tile != "off":
            nw, nh = small.size
            tx, ty = (nw if tile in ("both", "x") else 0), (nh if tile in ("both", "y") else 0)
            small = _wrap_pad(small.convert("RGB"), tx, ty)

        # Palette, dither, despeckle and cutout all run at the art's NATIVE pixel
        # grid (the snapper's res, or the grid-reduced size), so dither patterns
        # and speckle islands are measured in real art pixels. The exact output
        # canvas is applied last.
        if palette_rgb is None and auto_colors > 1:
            palette_rgb = auto_palette(small, auto_colors, _oklab)
        if palette_rgb is None:
            pixels = small.convert("RGB")          # keep the model's own colors
        elif dithering != "none":
            pixels = _quantize_dither(small, palette_rgb, dithering, dither_amount)
        else:
            pixels = _quantize_flat(small, palette_rgb)

        if despeckle > 0 and dithering == "none":   # dithering is deliberate "noise"
            pixels = _despeckle(pixels, despeckle)

        # Snap region outlines to clean pixel-art angles (integer run:rise ratios, as in DRAW),
        # at the native grid so the steps are real art pixels. 0 = off.
        # 1-px outlines: skeletonize strokes of the darkest color (keeps solid dark fills), before the
        # angle snap so the thinned lines then get clean angles too
        thin_w = kw.get("thin_lines", thin_lines_w)
        if thin_w and thin_w > 0:
            inside = None
            if cut_mask is not None:    # a cut-out keeps its silhouette's outline (cells reduced the mask to this grid)
                m = np.asarray(_tensor_to_pil(cut_mask).convert("L")) > 127
                inside = m if m.shape == (pixels.size[1], pixels.size[0]) else None
            dark = int(kw.get("thin_dark", 0) or 0)
            # near-black mode keeps dark pixels touching near-white: pupils, the edge of a glint
            pixels = thin_lines(pixels, max_width=thin_w, dark_max=dark, inside=inside, keep_by_light=200 if dark else 0)
        if pixel_angles > 0:
            pixels = snap_angles(pixels, strength=pixel_angles, angle_set=angle_grid)

        if tile != "off":
            pixels = pixels.crop((tx, ty, tx + nw, ty + nh))

        if transparent_bg:
            pixels = _make_transparent(pixels, bg_tolerance)

        # Force exact W x H (e.g. 320x200) — the grid reduce preserves aspect and
        # lands within a pixel, and the snapper picks its own res; nearest keeps
        # every art pixel (and its dither) a solid block.
        if out_width > 0 and out_height > 0 and pixels.size != (out_width, out_height):
            pixels = pixels.resize((out_width, out_height), Image.NEAREST)

        pw, ph = pixels.size
        preview = pixels.resize((pw * view_scale, ph * view_scale), Image.NEAREST)
        return (_pil_to_tensor(pixels), _pil_to_tensor(preview),
                image[:1, :, :, :3] * 0 if cut_mask is None else cut_mask)


NODE_CLASS_MAPPINGS = {"PixelArtPalette": PixelArtPalette, "SeamlessTile": SeamlessTile,
                       "CircularVAEDecode": CircularVAEDecode, "TilePreview": TilePreview}
NODE_DISPLAY_NAME_MAPPINGS = {"PixelArtPalette": "Pixel Art + Palette", "SeamlessTile": "Seamless Tile (model)",
                              "CircularVAEDecode": "VAE Decode (seamless)", "TilePreview": "Tile Preview"}
