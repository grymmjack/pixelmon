"""Character portraits for role-playing games, still or moving, with the FLUX.2 klein engine - the small
encounter pictures of the late 1980s: 16 EGA colours, hard black shadows, one thing moving.

How they move: the portrait is painted once. Each gesture (a blink, a puff of smoke) is the same picture again
with one change, painted by klein looking at the portrait; klein copies the rest in place. Only the pixels that
really changed are kept, as a small layer over the portrait, so everything else is the same to the pixel. Every
gesture runs on its own clock (a blink now and then, smoke all the time), as the old games did it.

Called by pixelmon.py for --portrait, and for --animate with --engine klein, with pixelmon itself as P.
"""
import json
import os
import random
import re

import numpy as np
from PIL import Image

import sprites

P = None

# name -> size, palette ("" = the form's, else its own colours), colour boost before the palette, the look in words
STYLES = {
    "wasteland": ("96x84", "EGA", 1.5, "A 16-colour EGA character portrait from a 1988 DOS role-playing game: {s}. "
                  "Bright saturated pure colours, hard black shadows covering half the face, sharp white highlights, no gradients"),
    "bardstale": ("112x88", "EGA", 1.8, "A 16-colour EGA monster portrait from a 1988 DOS fantasy role-playing game: {s}. "
                  "Painted in unnatural glowing colours, violet and blue shadows, light in pink, yellow and cyan, chunky "
                  "brush strokes following the form, big bold shapes, no gradients"),
    "goldbox": ("88x88", "EGA", 1.4, "A 16-colour EGA character portrait from a 1989 DOS fantasy role-playing game: {s}. "
                "Clean careful drawing, flat bright colours, thin dark outlines, calm even light, simple shading, human faces sun-tanned"),
    "vga": ("96x96", "", 1.05, "A 256-colour VGA character portrait from a 1992 DOS fantasy role-playing game: {s}. Rich warm "
            "painterly shading, strong side light, fine detail in the face, deep shadows"),
    "plain": ("128x128", "", 1.0, "A character portrait: {s}"),
}
BACKDROPS = ["blue", "orange", "red", "green", "purple", "yellow", "turquoise"]

ONWARD = "(onward) "                                 # painted from the gesture's picture before, not from the portrait: asked for a
#                                                      whole curl at once, klein added a second cigar on the other side to smoke
DRIFT = "(drift)"                                    # the picture before, its upper part a little higher: no render
# gesture -> (its pictures in words, its beat). A beat is [(picture or None = at rest, seconds)], repeated.
GESTURES = {
    "blink": (["the eyes are closed, blinking"], [(None, 2.4), (0, .16), (None, 1.1), (0, .16)]),
    "talk": (["the mouth is open, speaking", "the mouth is slightly open, showing the teeth"],
             [(0, .22), (1, .16), (None, .16), (0, .16), (1, .22), (None, .5)]),
    "look": (["the eyes look to the left", "the eyes look to the right"], [(None, 1.6), (0, .8), (None, .7), (1, .8)]),
    "smoke": (["a small puff of white smoke at the end of the {smoke}",
               ONWARD + "the white smoke at the end of the {smoke} has risen higher, in a long curl up past the face",
               DRIFT],
              [(0, .4), (1, .4), (2, .4), (None, .4)]),
    "glow": (["the eyes glow bright", "the eyes glow very bright, light shining out of them"], [(None, .5), (0, .25), (1, .35), (0, .25)]),
    "growl": (["the mouth is closed, the teeth clenched, snarling"], [(None, .9), (0, .3), (None, .25), (0, .3)]),
    "breathe": ([], [(None, 1.0), (0, 1.0)]),       # made from the portrait itself, no render
}
FREE_BEAT = .35


def gestures(text):
    """--animate's text -> [(name, pictures in words, beat)]: known names, comma separated, or your own words;
    ';' between gestures."""
    out = []
    for part in (x.strip() for x in (text or "").split(";")):
        names = [x.strip().lower() for x in part.split(",") if x.strip()]
        if names and all(n in GESTURES for n in names):
            out += [(n, *GESTURES[n]) for n in names]
        elif part:
            out.append((re.sub(r"\W+", "-", part.lower()).strip("-")[:24], [part, part + ", further along"],
                        [(None, FREE_BEAT * 2), (0, FREE_BEAT), (1, FREE_BEAT)]))
    return list({g[0]: g for g in out}.values())     # each once


def prompt_for(a, style, seed):
    look = STYLES[style][3].format(s=a.prompt + ((", " + a.style_add) if a.style_add else ""))
    bg = "" if re.search(r"\b(background|backdrop|behind)\b", a.prompt, re.I) else \
        f", plain solid bright {BACKDROPS[seed % len(BACKDROPS)]} background"
    kind = "Digital art" if a.art else "Pixel art"
    return f"{kind}. {look}. Head and shoulders, close up, one character, filling the frame, no border, no text{bg}"


def canvas(w, h):
    """About 1.15 MP in the portrait's shape."""
    k = (1.15e6 / (w * h)) ** 0.5
    return max(512, round(w * k / 16) * 16), max(512, round(h * k / 16) * 16)


def reader(a, style):
    """picture (RGB array) -> its palette's colours."""
    pal, boost = palette_rgb(a), STYLES[style][2]

    def boosted(rgb):
        return sprites.oklab(rgb) * [1, boost, boost]

    def fit(first):
        nonlocal pal
        if pal is None and a.colors:
            pal = np.array(sprites._cells().auto_palette(first, a.colors, sprites.oklab), np.int32)

    def read(img):
        rgb = np.asarray(img.convert("RGB"))
        if pal is None:
            return rgb.copy()
        x, lab = boosted(rgb.reshape(-1, 3)), sprites.oklab(pal)
        return pal[((x[:, None] - lab[None]) ** 2).sum(2).argmin(1)].reshape(rgb.shape).astype(np.uint8)
    return fit, read


def palette_rgb(a):
    if a.palette in ("none", "random"):
        return None
    hexes = a.custom_hex.split() if a.palette == "Custom" else ((getattr(P._pal, "ALL_PALETTES", {}) or {}).get(a.palette) or [])
    return np.array([[int(h.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4)] for h in hexes], np.int32) if hexes else None


def flat_backdrop(px, subject):
    """A plain backdrop in one colour: klein's has a faint gradient, which a small palette turned into bands."""
    bg = ~subject
    if bg.sum() < 20:
        return px
    cols, n = np.unique(px[bg], axis=0, return_counts=True)
    if n.max() >= 0.7 * bg.sum():
        px = px.copy()
        px[bg] = cols[n.argmax()]
    return px


def same_light(frame, base):
    """frame with its colours fitted to base's (per channel, on what didn't change): klein's copy comes back a
    little lighter or warmer all over."""
    f, b = np.asarray(frame.convert("RGB")).astype(np.float32), np.asarray(base.convert("RGB")).astype(np.float32)
    fs, bs = f[::4, ::4].reshape(-1, 3), b[::4, ::4].reshape(-1, 3)
    d = np.abs(fs - bs).sum(1)
    keep = d <= np.percentile(d, 70)
    out = f.copy()
    for c in range(3):
        x, y = fs[keep, c], bs[keep, c]
        if x.std() > 4:
            k, m = np.polyfit(x, y, 1)
            if 0.6 < k < 1.6:
                out[..., c] = f[..., c] * k + m
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def changed(frame, base, lines, w, h, high=75, low=36):
    """Which of the w x h cells really changed: the strong changes, with the weaker ones joined to them."""
    d = np.abs(np.asarray(frame).astype(np.float32) - np.asarray(base.convert("RGB")).astype(np.float32)).sum(2)
    xs, ys = lines
    m = np.add.reduceat(np.add.reduceat(d, ys[:-1], 0), xs[:-1], 1) / np.outer(np.diff(ys), np.diff(xs))
    on, weak = m >= high, m >= low
    while True:                                     # grow the strong ones through the weak
        p = np.pad(on, 1)
        more = weak & (p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:] | on)
        if (more == on).all():
            return on
        on = more | on


def one_cloud(on, after=None):
    """Only one connected patch of the changes: the biggest, or the one that goes on from `after`. klein now and then
    let smoke rise on both sides, and shifted a few colours in the hair along with it."""
    p = np.pad(on, 1)
    fat = p[1:-1, 1:-1].copy()
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        fat |= np.roll(p, (dy, dx), (0, 1))[1:-1, 1:-1]
    left, best, score = set(zip(*np.nonzero(fat))), None, 0
    while left:
        todo, patch = [left.pop()], np.zeros_like(on)
        while todo:
            y, x = todo.pop()
            patch[y, x] = True
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if q in left:
                    left.remove(q)
                    todo.append(q)
        s = (patch & (on if after is None else after)).sum()
        if s > score:
            best, score = patch, s
    return on & best if best is not None else np.zeros_like(on)


def breath(px, subject):
    """The portrait a pixel lower, the backdrop kept."""
    out = px.copy()
    d = max(1, round(px.shape[0] / 100))
    down = np.zeros_like(subject)
    down[d:] = subject[:-d]
    out[d:][down[d:]] = px[:-d][subject[:-d]]
    for y, x in zip(*np.nonzero(subject & ~down)):   # where the top of the head was: the backdrop above it
        yy = y
        while yy > 0 and subject[yy, x]:
            yy -= 1
        if not subject[yy, x]:
            out[y, x] = px[yy, x]
    return out


def timeline(tracks, seconds=6.0, tick=0.055):
    """Every gesture on its own clock over the portrait -> [(which picture each gesture shows, milliseconds)].
    tracks: the gestures' beats. The loop is whole beats of the longest one, about `seconds` long."""
    beats = [[(p, max(1, round(s / tick))) for p, s in t] for t in tracks]
    lens = [sum(n for _, n in b) for b in beats]
    long = max(lens, default=1)
    total = long * max(1, round(seconds / tick / long))
    fitted = []
    for b, ln in zip(beats, lens):                  # the others stretched a little, so they end with it too
        k = total / ln / max(1, round(total / ln))
        edge, t, seq = 0.0, 0, []
        for p, n in b * max(1, round(total / ln)):
            edge += n * k
            seq += [p] * (round(edge) - t)
            t = round(edge)
        fitted.append((seq + [None] * total)[:total])
    out = []
    for state in zip(*fitted) if fitted else [()]:
        if out and out[-1][0] == state:
            out[-1][1] += 1
        else:
            out.append([state, 1])
    return [(s, round(n * tick * 1000 / 10) * 10) for s, n in out]


def save_gif(frames, ms, path, scale=1):
    """Frames (RGB arrays) -> a looping GIF in exactly their own colours."""
    cols = np.unique(np.concatenate([f.reshape(-1, 3) for f in frames]), axis=0)
    ims = []
    if len(cols) <= 256:
        key = lambda c: (c[..., 0].astype(np.int64) << 16) | (c[..., 1].astype(np.int64) << 8) | c[..., 2]
        table = key(cols)
        for f in frames:
            im = Image.fromarray(np.searchsorted(table, key(f)).astype(np.uint8), "P")
            im.putpalette(cols.astype(np.uint8).tobytes())
            ims.append(im)
    else:
        first = Image.fromarray(np.concatenate(frames, 0)).quantize(256, method=Image.MEDIANCUT, dither=Image.NONE)
        ims = [Image.fromarray(f).quantize(palette=first, dither=Image.NONE) for f in frames]
    if scale > 1:
        ims = [im.resize((im.width * scale, im.height * scale), Image.NEAREST) for im in ims]
    ims[0].save(path, save_all=True, append_images=ims[1:], duration=ms, loop=0, optimize=False, disposal=1)


def paint_layer(a, tmp, tag, words, seed, base, lines, w, h, read, rest, onward=None, cloud=False, tries=3):
    """One picture of a gesture -> (which pixels, their colours, the painting), or None when klein changed nothing
    (or everything). onward: the layer to go on from, instead of the portrait; cloud: keep one patch only."""
    prompt = f"{'Digital' if a.art else 'Pixel'} art. Exactly the same picture as image 1, nothing else changed, but {words}"
    why = ""
    for k in range(tries):
        full, _ = sprites.klein_paint(a, tmp, tag, prompt, seed + 7919 * (k + (2 if onward else 1)), [onward[2] if onward else base], base.size)
        full = same_light(full, base)
        on = changed(full, base, lines, w, h, low=60 if cloud else 36)
        px = read(sprites._cells().cells(full, w, h, lines=lines))
        on &= (px != rest).any(2)
        if cloud:
            on = one_cloud(on, onward[0] if onward else None)
        share = on.mean()
        why = "nothing changed" if on.sum() < 3 else "too much changed" if share > 0.45 else ""
        if not why:
            return on, px, full
        if k < tries - 1:
            print(f"        ↻ {why} - painting it again")
    print(f"        ⚠ {why} after {tries} tries: left out (say it another way?)")
    return None


def even_lines(full, w, h):
    """The grid of a picture enlarged by us."""
    return tuple(np.round(np.linspace(0, n, m + 1)).astype(int) for n, m in ((full.width, w), (full.height, h)))


def own_reader(own):
    """picture -> its nearest colours among `own` (n x 3), however many there are."""
    lab = sprites.oklab(own)

    def read(img):
        rgb = np.asarray(img.convert("RGB"))
        x = sprites.oklab(rgb.reshape(-1, 3))
        return np.concatenate([own[((x[i:i + 4096, None] - lab[None]) ** 2).sum(2).argmin(1)]
                               for i in range(0, len(x), 4096)]).reshape(rgb.shape).astype(np.uint8)
    return read


def load_source(path, limit=256):
    """--animate-from / --layers-from: a picture you have -> (full-size picture for klein, the small one kept to the pixel or None,
    the recipe it was made with when it's one of ours, else None)."""
    path = os.path.abspath(os.path.expanduser(path))
    src = Image.open(path).convert("RGB")
    ours = os.path.join(os.path.dirname(path), ".full", os.path.splitext(os.path.basename(path))[0])
    if os.path.isfile(ours + ".png") and os.path.isfile(ours + ".json"):
        with open(ours + ".json", encoding="utf-8") as f:
            made = json.load(f)
        if made.get("size") == list(src.size):
            return Image.open(ours + ".png").convert("RGB"), src, made
    w, h = src.size
    k = 1                                            # pixel art saved enlarged: back to its true size
    arr = np.asarray(src)
    for s in (2, 3, 4, 5, 6, 8, 10):
        if w % s == 0 and h % s == 0 and w // s >= 24 and h // s >= 24:
            small = arr[::s, ::s]
            if (np.repeat(np.repeat(small, s, 0), s, 1) == arr).all():
                k = s
    small = src.resize((w // k, h // k), Image.NEAREST)
    if max(small.size) > limit:                        # a full-size painting: made small like a fresh one
        return src.resize(canvas(w, h), Image.LANCZOS), None, None
    s = max(1, round(canvas(*small.size)[0] / small.width))
    s = max(1, 16 * round(s / 16)) if s >= 24 else s
    full = small.resize((small.width * s, small.height * s), Image.NEAREST)
    W, H = (round(v / 16) * 16 for v in full.size)
    return full if (W, H) == full.size else full.resize((W, H), Image.NEAREST), small, None


def make(a, dest, tmp, name, seed, style):
    """One portrait (and its gestures). -> [(path, label)]"""
    cells = sprites._cells()
    tag = f"{name}_s{seed}"
    made_with = None
    if a.animate_from:
        base, small, made_with = load_source(a.animate_from)
        if made_with:                                # read it the way it was made
            style, a.palette, a.custom_hex = made_with["style"], made_with["palette"], made_with["custom_hex"]
        w, h = small.size if small else (a.sw, a.sh)
        if not small and w == h:                     # (--size N: its longer side)
            k = w / max(base.size)
            w, h = max(1, round(base.width * k)), max(1, round(base.height * k))
        mask = None
        print(f"   🖼 {os.path.basename(a.animate_from)}  {w}x{h}")
    else:
        small, (w, h) = None, (a.sw, a.sh)
        prompt = prompt_for(a, style, seed)
        if a.show_prompt:
            print(f"   prompt: {prompt}")
        print(f"   🙂 the portrait  ({style}, {w}x{h}, seed {seed})")
        base, mask = sprites.klein_paint(a, tmp, tag, prompt, seed, [], canvas(w, h))
    fit, read = reader(a, style)
    if made_with:
        lines, rest, subject = cells.grid(base, w, h), np.asarray(small), None
    elif small:                                      # its pixels as they are: an even grid, its own colours
        lines = even_lines(base, w, h)
        rest = np.asarray(small)
        own = np.unique(rest.reshape(-1, 3), axis=0)
        if len(own) <= 256:
            read = own_reader(own)
        subject = None
    else:
        lines = cells.grid(base, w, h)
        first = cells.cells(base, w, h, lines=lines)
        fit(first)
        rest = read(first)
        subject = None
        if mask is not None:
            subject = np.asarray(cells.cells(base, w, h, mask=mask, lines=lines)[1]) > 0
            rest = flat_backdrop(rest, subject)
    made = []
    if not a.animate_from:
        still = os.path.join(dest, f"{tag}.png")
        Image.fromarray(rest).save(still)
        made = [(still, "portrait")]
        print(f"      ✅ {still}")
        pal = np.unique(rest.reshape(-1, 3), axis=0) if a.palette in ("none", "random") and a.colors else None
        keep_full(dest, tag, base, {"size": [w, h], "style": style, "prompt": a.prompt, "seed": seed,
                                    "palette": a.palette if pal is None else "Custom",
                                    "custom_hex": a.custom_hex if pal is None else " ".join("#%02x%02x%02x" % tuple(c) for c in pal)})
    if not a.animate:
        return made

    tracks, layers, names = [], [], []
    for name_, pics, beat in gestures(a.animate):
        got = []
        if name_ == "breathe":
            if subject is None:
                subject = corner_backdrop(rest)
            low = breath(rest, subject)
            got = [((low != rest).any(2), low, None)]
        for i, words in enumerate(pics):
            if words == DRIFT:
                got.append(drift(got[-1]) if got[-1] else None)
                continue
            before = got[-1] if words.startswith(ONWARD) and got and got[-1] else None
            words = words.removeprefix(ONWARD).replace("{smoke}", smoker(a.prompt))
            worn = re.search(r"\b(eye ?patch|glasses|goggles|visor|monocle|mask)\b", a.prompt or "", re.I) if name_ == "blink" else None
            if worn:                                 # (only then: told that glasses stay on, klein gave them to everyone)
                words += f", the {worn.group(1).lower()} stays on"
            print(f"   🎬 {name_} {i + 1}/{len(pics)}: {words}")
            got.append(paint_layer(a, tmp, f"{tag}_{name_}{i}", words, seed, base, lines, w, h, read, rest, before, cloud=name_ == "smoke"))
        if any(got):
            if a.anim_hold_given:                    # the rests this long
                beat = [(p, a.anim_hold if p is None else s) for p, s in beat]
            if a.anim_fps_given:
                beat = [(p, s if p is None else 1 / a.anim_fps) for p, s in beat]
            tracks.append([(p if p is not None and got[p] else None, s) for p, s in beat])
            layers.append(got)
            names.append(name_)
    if not tracks:
        print("      ⚠ no gesture worked: the portrait is a still")
        return made

    def show(state):
        out = rest.copy()
        for nm, got, p in zip(names, layers, state):
            if p is not None and nm != "breathe":
                on, px = got[p][:2]
                out[on] = px[on]
        if any(nm == "breathe" and p is not None for nm, p in zip(names, state)):
            out = breath(out, subject)               # the whole figure, whatever its face is doing
        return out
    steps = timeline(tracks)
    frames, ms = [show(s) for s, _ in steps], [t for _, t in steps]
    stem = os.path.join(dest, f"{tag}_{'-'.join(names)[:40]}")
    save_gif(frames, ms, stem + ".gif")
    if a.anim_preview > 1:
        save_gif(frames, ms, stem + f"_x{a.anim_preview}.gif", a.anim_preview)
    singles = [rest] + [show(tuple(i if j == t else None for j in range(len(layers)))) for t, got in enumerate(layers)
                        for i, g in enumerate(got) if g]
    strip = np.concatenate(singles, 1)
    Image.fromarray(strip).save(stem + "_frames.png")
    made.append((stem + (f"_x{a.anim_preview}.gif" if a.anim_preview > 1 else ".gif"), "moving"))
    print(f"      ✅ {stem}.gif  ({len(frames)} steps, {sum(ms) / 1000:.1f} s)  + _x{a.anim_preview}.gif, _frames.png ({len(singles)} pictures)")
    return made


def smoker(prompt):
    """What smokes: named in the prompt, else the usual ones."""
    m = re.search(r"\b(cigar|cigarette|pipe|joint|revolver|pistol|gun|rifle|candle|torch)s?\b", prompt or "", re.I)
    return m.group(1).lower() if m else "cigar, cigarette or pipe"


def drift(layer):
    """Smoke on its way: the layer's upper two thirds, a tenth of the picture higher."""
    on, px, _ = layer
    rows = np.nonzero(on.any(1))[0]
    d, cut = max(2, on.shape[0] // 10), int(rows[0] + 0.66 * (rows[-1] - rows[0])) + 1
    top = on.copy()
    top[cut:] = False
    on2, px2 = np.zeros_like(on), px.copy()
    on2[:-d], px2[:-d] = top[d:], px[d:]
    return (on2, px2, None) if on2.any() else None


def corner_backdrop(px):
    """The subject of a picture that came without a mask: what isn't the colour of its top corners."""
    c = [tuple(px[0, 0]), tuple(px[0, -1])]
    return ~((px == np.array(c[0])).all(2) | (px == np.array(c[1])).all(2))


def keep_full(dest, tag, base, recipe):
    """klein's full-size painting, kept out of the way: --animate-from finds it, so a portrait can move later."""
    d = os.path.join(dest, ".full")
    os.makedirs(d, exist_ok=True)
    base.save(os.path.join(d, tag + ".png"))
    with open(os.path.join(d, tag + ".json"), "w", encoding="utf-8") as f:
        json.dump(recipe, f, indent=1)


def run(a, dest, slug, pixelmon):
    global P
    P = sprites.P = pixelmon
    tmp = sprites.work_dir("pixelmon-portrait-")
    style = a.portrait or "plain"
    name = a.name or (slug(os.path.splitext(os.path.basename(a.animate_from))[0]) if a.animate_from else slug(a.prompt))
    made = []
    for i in range(max(1, a.number)):
        seed = a.seed + i if a.seed >= 0 else random.randint(0, 2 ** 31 - 1)
        made += make(a, dest, tmp, name, seed, style)
    return made
