"""Paint a marked place out of a picture, or something new into it, with the FLUX.2 klein engine.

The marked place is cut out of the picture as a flat hole in a colour the picture doesn't have, and klein is asked to
take the hole away "showing what is behind". It never sees what was there, so it can't put it back, and nobody has to
name it. With words, the same place gets that thing instead.

klein paints the picture again, all of it, so only the marked pixels are taken from its painting: everything else stays
the picture's own, to the pixel (painting in, a tip that sticks out of the mark comes along). It looks at the marked place and what's around it, not at the whole of a big picture.

Called by pixelmon.py for --paint-out / --paint-in, with pixelmon itself as P.
"""
import math
import os
import random

import numpy as np
from PIL import Image

import portrait
import sprites

P = None
AREA = 0.9e6                                         # what klein paints at, in pixels: more is only slower
MAX_SCALE = 8                                        # screen pixels to one of the picture's (klein's own blocks are 5-7)
MIN_SIDE = 96                                        # of what klein is shown, in the picture's pixels: it needs the surroundings
MANY = 256                                           # colours: up to here a picture keeps to its own
HOLES = [("magenta", (255, 0, 255)), ("green", (0, 255, 0)), ("cyan", (0, 255, 255)), ("yellow", (255, 255, 0)),
         ("red", (255, 0, 0))]
EMPTY = [(128, 128, 128), (255, 255, 255), (0, 0, 0), (208, 128, 208)]     # what klein is shown where a picture is see-through
TRIES = 3


def load_mask(path, size):
    """The marked place: a picture as big as the other one, white (or, in a see-through one, solid) where to paint."""
    im = Image.open(path)
    if im.size != size:
        raise ValueError(f"the mask is {im.width}x{im.height}, the picture {size[0]}x{size[1]}: they have to be the same size")
    im = im.convert("RGBA")
    a = np.asarray(im)[..., 3].astype(np.float32) / 255
    return np.asarray(im.convert("L")).astype(np.float32) * a >= 128


def view(mask):
    """What klein is shown: the marked place with its surroundings -> x0, y0, x1, y1."""
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    room = max(16, round(0.75 * max(x1 - x0, y1 - y0)))

    def side(lo, hi, n, least):
        lo, hi = lo - room, hi + room
        if hi - lo < least:
            lo -= (least - (hi - lo)) // 2
            hi = lo + least
        if lo < 0:                                   # at the picture's edge: more on the other side instead
            lo, hi = 0, hi - lo
        if hi > n:
            lo, hi = max(0, lo - (hi - n)), n
        return int(lo), int(hi)
    long = max(x1 - x0, y1 - y0) + 2 * room
    (x0, x1), (y0, y1) = side(x0, x1, w, max(MIN_SIDE, long // 2)), side(y0, y1, h, max(MIN_SIDE, long // 2))
    return x0, y0, x1, y1


def far_from(px, colours):
    """The one of `colours` furthest from every colour in px (the first of them when it's even)."""
    seen = np.unique(px.reshape(-1, 3) >> 3, axis=0).astype(np.int32) * 8 + 4
    return max(colours, key=lambda c: (np.abs(seen - np.array(c)).sum(1).min(), -colours.index(c)))


def hole_colour(px, mask):
    """The colour furthest from everything around the hole, and its name."""
    c = far_from(px[~mask] if (~mask).any() else px, [c for _, c in HOLES])
    return next(h for h in HOLES if h[1] == c)


def paint(a, tmp, tag, prompt, seed, ref):
    """One klein render that looks at `ref`, as big as it."""
    a.gen_w, a.gen_h = ref.size
    g = P.klein_graph(a, seed, prompt)
    path = os.path.join(tmp, f"{tag}_s{seed}.png")
    ref.save(path)
    P.klein_refs(g, [P._upload_image(path, P.SERVER, "--paint-out")])
    g["11"] = {"class_type": "SaveImage", "inputs": {"filename_prefix": f"pixelmon/{tag}", "images": ["8", 0]}}
    files = P.collect(P.wait(P.submit(g), resubmit=lambda fresh: P.submit(P.fresh_copy(g) if fresh else g)), tmp, P.SERVER)
    if not files:
        raise RuntimeError("the render saved no picture")
    im = Image.open(files[0]).convert("RGB")
    im.load()
    return im


def fill(a, tmp, tag, seed, px, mask, words, read):
    """px (h x w x 3) with the marked place painted anew, and where that is. words: what to paint there; None = what is
    behind."""
    x0, y0, x1, y1 = view(mask)
    part, on = px[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    h, w = on.shape
    k = math.sqrt(AREA / (w * h))
    k = max(1, min(MAX_SCALE, int(k))) if k >= 1 else k
    name, colour = hole_colour(part, on)
    W, H = max(1, round(w * k)), max(1, round(h * k))
    kind = "digital" if a.art else "pixel"
    end = f"Everything else stays exactly as it is, in the same place, same {kind} art"
    away = f"Remove the flat {name} area from image 1, showing what is behind. {end}"
    put = (f"Replace the flat {name} area in image 1 with the scene that is behind it, and in the middle of that place {words}: "
           f"complete, small enough to fit inside the area with room to spare, in the same style and light as the scene "
           f"around it. {end}")
    if a.show_prompt:
        print(f"   prompt: {put if words else away}")
    print(f"   🔍 {w}x{h} at {x0},{y0}, painted {W + -W % 16}x{H + -H % 16}")

    holed = part.copy()
    holed[on] = colour
    big = np.asarray(Image.fromarray(holed).resize((W, H), Image.NEAREST if k >= 1 else Image.BOX))
    hole = np.asarray(Image.fromarray(on).resize((W, H), Image.NEAREST))
    ref = Image.fromarray(np.pad(big, ((0, -H % 16), (0, -W % 16), (0, 0)), "edge"))       # klein's sizes are multiples of 16
    best = None
    for t in range(TRIES):
        out = same_light(np.asarray(paint(a, tmp, tag, put if words else away, seed + 7919 * t, ref))[:H, :W], big, hole)
        if k > 1:
            pic = Image.fromarray(out)
            small = sprites._cells().cells(pic, w, h, lines=portrait.even_lines(pic, w, h))
        else:
            small = Image.fromarray(out).resize((w, h), Image.LANCZOS)
        small = np.asarray(small)[..., :3].astype(np.uint8)
        left = (np.abs(small[on].astype(np.int32) - np.array(colour)).sum(1) < 60).mean()
        if best is None or left < best[0]:
            best = left, small
        if left < (0.1 if words else 0.02):          # (what was asked for may have a little of the hole's colour)
            break
        if t < TRIES - 1:
            print("        ↻ part of the hole stayed - painting it again")
    else:
        print(f"        ⚠ {best[0]:.0%} of the marked place still looks {name}: try another --seed")
    small = best[1]
    if words:
        on = on | sticking_out(small, part, on)
    out, where = px.copy(), np.zeros_like(mask)
    out[y0:y1, x0:x1][on] = read(Image.fromarray(small))[on]
    where[y0:y1, x0:x1] = on
    return out, where


def sticking_out(small, part, on):
    """What klein painted past the marked place, joined to it: the tip of a tree a little taller than the mark. Asked to
    keep inside, or given a smaller hole, it drew it just as tall, and cut off at the mark it looked chopped. Not when
    it's a lot: that's the scene itself painted differently."""
    new = np.abs(small.astype(np.int32) - part.astype(np.int32)).sum(2) > 110
    got = on.copy()
    while True:
        more = got | (grown(got) & new)
        if (more == got).all():
            break
        got = more
    out = got & ~on
    if out.sum() > 0.35 * on.sum():
        print("        ⚠ it goes on well past the marked place: cut off there (another --seed, or a bigger mark?)")
        return np.zeros_like(on)
    return out


def same_light(out, base, hole):
    """klein's copy comes back a little lighter or warmer: its colours fitted to the picture's, on what's outside the hole."""
    f, b, ok = out.astype(np.float32), base.astype(np.float32), ~hole[::4, ::4]
    fs, bs = f[::4, ::4][ok], b[::4, ::4][ok]
    if len(fs) < 64:
        return out
    d = np.abs(fs - bs).sum(1)
    keep, res = d <= np.percentile(d, 80), f.copy()
    for c in range(3):
        x, y = fs[keep, c], bs[keep, c]
        if x.std() > 4:
            m, n = np.polyfit(x, y, 1)
            if 0.6 < m < 1.6:
                res[..., c] = f[..., c] * m + n
    return np.clip(res, 0, 255).astype(np.uint8)


def reader(a, px, solid, empty):
    """picture -> its colours: --palette's when one was given, else the picture's own if it has few (and the one that
    stands for see-through, if it has any)."""
    pal = portrait.palette_rgb(a)
    own = np.unique(px[solid].reshape(-1, 3), axis=0) if pal is None else pal.astype(np.uint8)
    few = 0 < len(own) <= MANY
    if not solid.all():
        own = np.concatenate([own.reshape(-1, 3), np.array([empty], np.uint8)])
    return portrait.own_reader(own) if few else lambda im: np.asarray(im.convert("RGB"))


def run(a, dest, slug, pixelmon):
    global P
    P = sprites.P = portrait.P = pixelmon
    src_path = os.path.abspath(os.path.expanduser(a.paint_in or a.paint_out))
    src = Image.open(src_path).convert("RGBA")
    mask = load_mask(os.path.expanduser(a.mask), src.size)
    if a.mask_grow_given:
        for _ in range(a.mask_grow_given):
            mask = grown(mask)
    if not mask.any():
        raise ValueError("the mask marks nothing: paint it white where the picture should change")
    if mask.all():
        raise ValueError("the mask marks the whole picture: leave something around it to go by")
    arr = np.asarray(src)
    solid = arr[..., 3] > 0
    if not a.paint_in and not (mask & solid).any():
        raise ValueError("there is nothing in the marked place to paint out")
    empty = far_from(arr[..., :3][solid], EMPTY) if solid.any() else EMPTY[0]
    flat = Image.new("RGBA", src.size, empty + (255,))                     # klein sees no transparency
    px = np.asarray(Image.alpha_composite(flat, src).convert("RGB"))
    a.art = a.art or len(np.unique(px.reshape(-1, 3), axis=0)) > 4096      # a painting or photo: no pixel blocks
    read = reader(a, px, solid, empty)
    words = a.prompt.strip() if a.paint_in else None
    name = a.name or slug(os.path.splitext(os.path.basename(src_path))[0]) + ("-in" if words else "-out")
    tmp, made = sprites.work_dir("pixelmon-paintout-"), []
    print(f"   🖌 {os.path.basename(src_path)}  {src.width}x{src.height}: "
          + (f"painting in {words!r}" if words else "painting out the marked place"))
    for i in range(max(1, a.number)):
        seed = a.seed + i if a.seed >= 0 else random.randint(0, 2 ** 31 - 1)
        new, where = fill(a, tmp, f"{name}_s{seed}", seed, px, mask, words, read)
        if not solid.all():                                                # nothing behind it: see-through there too
            gone = np.abs(new.astype(np.int32) - np.array(empty)).sum(2) < 48
        else:
            gone = np.zeros_like(mask)
        # painting out: see-through pixels stay see-through. painting in: only what's new, not the same sky again
        on = where & ((new != px).any(2) | ~solid) if words else where & solid
        patch = np.zeros_like(arr)
        patch[on] = np.dstack([new, np.full(mask.shape, 255, np.uint8)])[on]
        if not words:
            patch[..., 3] = np.where(on, arr[..., 3], 0)
        patch[on & gone] = 0
        base = os.path.join(dest, f"{name}_s{seed}")
        if not a.patch_only:
            whole = arr.copy()
            whole[on] = patch[on]
            Image.fromarray(whole).save(base + ".png")
            made.append((base + ".png", f"seed {seed}"))
        path = base + ("" if a.patch_only else "_patch") + ".png"
        Image.fromarray(patch).save(path)
        if a.patch_only:
            made.append((path, f"seed {seed}"))
        print(f"      ✅ {made[-1][0]}")
    return made


def grown(on):
    p = np.pad(on, 1)
    return p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
