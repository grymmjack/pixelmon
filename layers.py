"""A picture in layers, with the FLUX.2 klein engine: things are taken off it one by one, front to back, and klein
paints what was behind each.

The picture is painted once (or is one you have). "Exactly the same picture, but the knight removed" gives the
place without the knight: what changed is the knight's layer, the rest stays the picture's own pixels, and the
next thing is taken off that. So the layers on top of each other are the picture again, to the pixel.

Saved: every layer as a see-through PNG, a layered file (DRAW's .draw, or .psd / .ora / .xcf), and a little GIF
that moves the layers against each other.

Called by pixelmon.py for --layers / --layers-from, with pixelmon itself as P.
"""
import math
import os
import random
import re
import sys

import numpy as np
from PIL import Image

import portrait
import sprites

P = None
MAX_SIDE = 640
FORMATS = ("draw", "psd", "ora", "xcf")
MAIN = "the main figure and everything it holds"


def things(text):
    """--layers' text -> what to take off, the nearest first. Nothing said: the main figure."""
    got = [x.strip() for x in re.split(r"[;,]", text or "") if x.strip()]
    return got or [MAIN]


def layer_name(thing):
    """A short name for the layer (DRAW keeps 16 letters) and its file."""
    if thing == MAIN:
        return "figure"
    words = re.sub(r"[^\w -]+", "", re.sub(r"^(the|a|an)\s+", "", thing.strip(), flags=re.I)).split()
    out = ""
    for w in words:                                  # whole words, as many as fit
        if len(out) + len(w) + 1 > 16:
            break
        out = (out + " " + w).strip()
    out = re.sub(r"(\s+(and|or|of|on|in|at|with|the|a|an|to|by|from|behind|under))+$", "", out, flags=re.I)
    return (out or (words[0] if words else "layer"))[:16]


def patches(on):
    """Connected patches (4 neighbours) -> [(ys, xs)]."""
    left, out = set(zip(*(v.tolist() for v in np.nonzero(on)))), []
    while left:
        todo, got = [left.pop()], []
        while todo:
            y, x = todo.pop()
            got.append((y, x))
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if q in left:
                    left.remove(q)
                    todo.append(q)
        ys, xs = zip(*got)
        out.append((np.array(ys), np.array(xs)))
    return out


def grown(on):
    p = np.pad(on, 1)
    return p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def around(on, all_of=False):
    """Each cell with its 8 neighbours: any of them on, or all of them (past the edge counts as on)."""
    p = np.pad(on, 1, constant_values=all_of)
    nine = [np.roll(p, (dy, dx), (0, 1))[1:-1, 1:-1] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    return np.logical_and.reduce(nine) if all_of else np.logical_or.reduce(nine)


def seen_change(full, before, lines):
    """How different each cell looks (OKLab, cell averages): finds dark stone in front of dark trees, which a
    difference in RGB numbers hardly shows."""
    xs, ys = lines

    def cells(im):
        x = np.asarray(im).astype(np.float64)
        m = np.add.reduceat(np.add.reduceat(x, ys[:-1], 0), xs[:-1], 1) / np.outer(np.diff(ys), np.diff(xs))[..., None]
        return sprites.oklab(m.reshape(-1, 3)).reshape(m.shape)
    return np.sqrt(((cells(full) - cells(before)) ** 2).sum(2))


def taken(full, before, lines, w, h):
    """Which cells are the thing that was taken off `before`: the real changes, without specks and without holes
    (a dark knight in front of dark trees changes little)."""
    on = portrait.changed(full, before, lines, w, h)        # strong changes, thin ones too (a staff, a lamp post)
    seen = seen_change(full, before, lines)                  # weaker ones only where they're solid: along every edge
    solid = around(around(seen > 0.05, all_of=True))         # klein's copy is a little off as well
    for _ in range(2):
        solid |= grown(solid) & (seen > 0.035)
    on = around(around(on | solid), all_of=True)             # (and the joints between bricks closed)
    found = patches(on)
    biggest = max(found, key=lambda p: len(p[0]), default=None)
    most = len(biggest[0]) if biggest else 0
    least = max(4, round(w * h / 4000), round(0.01 * most))
    for ys, xs in found:                                     # specks, and faint bits klein changed elsewhere by the way
        if len(ys) < least or (len(ys) < 0.25 * most and seen[ys, xs].mean() < 0.45 * seen[biggest].mean()):
            on[ys, xs] = False
    if not on.any():
        return on
    for ys, xs in patches(~on):                      # enclosed holes: klein painted much the same colour there
        edge = ys.min() == 0 or xs.min() == 0 or ys.max() == h - 1 or xs.max() == w - 1
        if not edge and len(ys) < 0.15 * on.sum():
            on[ys, xs] = True
    return on


def rim(on, full, before, lines, w, h):
    """The thing's soft edge, a cell round it, where it left a trace: it goes with the thing, or its outline
    stayed behind in the background."""
    xs, ys = lines
    d = np.abs(np.asarray(full).astype(np.float32) - np.asarray(before).astype(np.float32)).sum(2)
    m = np.add.reduceat(np.add.reduceat(d, ys[:-1], 0), xs[:-1], 1) / np.outer(np.diff(ys), np.diff(xs))
    return on | (grown(on) & (m >= 24))


def take_off(a, tmp, tag, thing, seed, full, px, lines, read, keep=(), tries=3):
    """keep: the things still to come, named so klein leaves them alone (unnamed, it moved or rebuilt them in 7 of 10
    tries; named, in none). -> (the layer's cells, the place without it at full size, its pixels), or None when the
    thing isn't there."""
    h, w = px.shape[:2]
    kind = "Digital" if a.art else "Pixel"
    rest = ", ".join(keep) + " and everything else" if keep else "Everything else"
    prompt = (f"Remove {thing} from image 1, showing what is behind. {rest[0].upper() + rest[1:]} "
              f"{'stay' if keep else 'stays'} exactly as {'they are' if keep else 'it is'}, in the same place, "
              f"same {kind.lower()} art")
    why = ""
    for k in range(tries):
        out = sprites.klein_paint(a, tmp, tag, prompt, seed + 7919 * (k + 1), [full], full.size)[0]
        out = portrait.same_light(out, full)
        on = taken(out, full, lines, w, h)
        share = on.mean()
        why = "nothing went away" if share < 0.0005 else "nearly everything went away" if share > 0.8 else ""
        if not why:
            break
        if k < tries - 1:
            print(f"        ↻ {why} - painting it again")
    if why:
        print(f"        ⚠ {why} after {tries} tries: no layer for {thing!r} (name it as it looks?)")
        return None
    on = rim(on, out, full, lines, w, h)
    behind = px.copy()
    behind[on] = read(sprites._cells().cells(out, w, h, lines=lines))[on]
    # the next step sees the picture itself with only this place repainted, so klein's copies don't wander off
    xs, ys = lines
    big = np.repeat(np.repeat(on, np.diff(ys), 0), np.diff(xs), 1)
    a0, a1 = np.asarray(full).copy(), np.asarray(out)
    a0[big] = a1[big]
    return on, Image.fromarray(a0), behind


def flat(layers):
    out = Image.new("RGBA", layers[0]["img"].size)
    for l in layers:
        out = Image.alpha_composite(out, l["img"])
    return out.convert("RGB")


def parallax(layers, frames=24):
    """The layers swaying, the nearest the most -> RGB arrays."""
    w, h = layers[0]["img"].size
    reach = max(2, round(w * 0.02))
    arrs = [np.asarray(l["img"]) for l in layers]
    out = []
    for i in range(frames):
        s = math.sin(2 * math.pi * i / frames)
        f = arrs[0][..., :3].copy()
        for k, arr in enumerate(arrs[1:], 1):
            dx = round(s * reach * k / (len(arrs) - 1))
            src = arr[:, np.clip(np.arange(w) - dx, 0, w - 1)]     # (its edge pixels go on past the picture's edge)
            on = src[..., 3] > 0
            f[on] = src[..., :3][on]
        out.append(f)
    return out


def make(a, dest, tmp, name, seed):
    cells = sprites._cells()
    tag = f"{name}_s{seed}"
    fit, read = portrait.reader(a, "plain")
    if a.layers_from:
        full, small, ours = portrait.load_source(a.layers_from, MAX_SIDE)
        if not small:
            raise ValueError(f"{os.path.basename(a.layers_from)} is bigger than {MAX_SIDE} px: --layers is for pixel art "
                             f"(make it small first)")
        w, h = small.size
        px = np.asarray(small)
        own = np.unique(px.reshape(-1, 3), axis=0)
        if len(own) <= 256 and a.palette in ("none", "random"):
            read = portrait.own_reader(own)
        lines = cells.grid(full, w, h) if ours else portrait.even_lines(full, w, h)
        print(f"   🖼 {os.path.basename(a.layers_from)}  {w}x{h}")
    else:
        w, h = a.sw, a.sh
        prompt = f"{'Digital' if a.art else 'Pixel'} art. {a.prompt}" + (f", {a.style_add}" if a.style_add else "")
        if a.show_prompt:
            print(f"   prompt: {prompt}")
        print(f"   🎨 the picture  ({w}x{h}, seed {seed})")
        full = sprites.klein_paint(a, tmp, tag, prompt, seed, [], portrait.canvas(w, h))[0]
        lines = cells.grid(full, w, h)
        first = cells.cells(full, w, h, lines=lines)
        fit(first)
        px = read(first)
    base = os.path.join(dest, tag)
    found, whole, names = [], px, set()
    for i, thing in enumerate(a.things):
        print(f"   🧅 [{i + 1}/{len(a.things)}] without {thing}")
        got = take_off(a, tmp, f"{tag}_l{i}", thing, seed, full, px, lines, read,
                       [t for t in a.things[i + 1:] if t != MAIN])
        if not got:
            continue
        on, full, behind = got
        im = Image.fromarray(np.dstack([px, (on * 255).astype(np.uint8)]), "RGBA")
        nm = layer_name(thing)
        while nm in names or nm == "background":
            nm = nm[:14] + f" {len(names) + 1}"
        names.add(nm)
        found.append({"name": nm, "img": im})
        px = behind
    Image.fromarray(whole).save(base + ".png")
    made = [(base + ".png", "flat")]
    print(f"      ✅ {base}.png")
    if not found:
        print("      ⚠ nothing came off: no layers")
        return made
    stack = [{"name": "background", "img": Image.fromarray(px).convert("RGBA")}] + found[::-1]      # bottom first
    assert (np.asarray(flat(stack)) == whole).all(), "the layers don't add up to the picture"
    for i, l in enumerate(stack):
        arr = np.asarray(l["img"]).copy()
        arr[arr[..., 3] == 0] = 0                    # (nothing hidden under see-through pixels)
        l["img"] = Image.fromarray(arr, "RGBA")
        path = f"{base}_{i}-{l['name'].replace(' ', '-')}.png"
        l["img"].save(path)
        made.append((path, l["name"]))
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui"))
    import layered
    for fmt in a.layers_formats:
        with open(f"{base}.{fmt}", "wb") as f:
            f.write(layered.write_layered(fmt, stack))
        print(f"      ✅ {base}.{fmt}  ({len(stack)} layers: {', '.join(l['name'] for l in stack)})")
    portrait.save_gif(parallax(stack), 80, base + "_parallax.gif", max(1, min(4, 640 // w)))
    made.append((base + "_parallax.gif", "parallax"))
    return made


def run(a, dest, slug, pixelmon):
    global P
    P = sprites.P = portrait.P = pixelmon
    tmp = sprites.work_dir("pixelmon-layers-")
    name = a.name or (slug(os.path.splitext(os.path.basename(a.layers_from))[0]) + "-layers" if a.layers_from else slug(a.prompt))
    made = []
    for i in range(1 if a.layers_from else max(1, a.number)):
        seed = a.seed + i if a.seed >= 0 else random.randint(0, 2 ** 31 - 1)
        made += make(a, dest, tmp, name, seed)
    return made
