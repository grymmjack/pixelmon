"""The settings friends can change on the pixelmon-friends page, and the pixelmon command they turn into.

The command itself comes from pixelmon-gui's own builder (server.build_argv), so a setting means the same on both
pages. Friends are strangers to that builder, though: clean() copies only the settings listed here, each checked
against a range or a list, and never a path, a server or a file they name themselves.
"""
import json, os, re, threading, time

import server as gui

IMG = os.path.join(gui.HERE, "img")
JUGGERNAUT = "juggernautXL_v9.safetensors"
ART_STYLED_NEGATIVE = ("(3d render, realistic, photograph:1.3), (blurry:1.2), smooth gradient, (antialiased:1.1), "
                       "jpeg artifacts, (text, watermark, signature:1.3)")
MAX_ART, MAX_PIXEL = 3840, 1024

DEFAULTS = {"art": True, "engine": "sdxl", "outW": 1920, "outH": 1080, "n": 1, "styles": [], "palette": "none",
            "palette_strength": 0.6, "dither": "none", "dither_amount": 0.5, "negative": "", "seed": "", "steps": "", "cfg": "",
            "sampler": "", "scheduler": "", "base": "", "lora": "", "lora_strength": 1, "kind": "", "genre": "", "era": "",
            "transparent": False, "cutout": False, "fit_subject": False, "tile": False, "snap_pixels": False,
            "snap_method": "unfake", "raw": False, "fast": False, "no_sprite_suffix": False, "surface": False,
            "pixel_size": "", "despeckle": "", "thin_lines": "0", "pixel_angles": 0, "angle_grid": "pixel", "colors": "",
            "color_match": "oklab", "smooth": "", "filter": "", "from": "", "denoise": 0.5}
NUMBERS = {"outW": (int, 16, MAX_ART), "outH": (int, 16, MAX_ART), "n": (int, 1, 4), "palette_strength": (float, 0, 1),
           "dither_amount": (float, 0, 1), "seed": (int, 0, 2**31 - 1), "steps": (int, 1, 50), "cfg": (float, 1, 20),
           "lora_strength": (float, 0, 2), "despeckle": (int, 0, 64), "pixel_angles": (float, 0, 3), "colors": (int, 0, 256),
           "denoise": (float, 0.1, 0.95)}
MAY_BE_EMPTY = {"seed", "steps", "cfg", "despeckle", "colors"}
CHOICES = {"engine": ["sdxl", "klein"], "snap_method": ["unfake", "snapper"], "color_match": ["oklab", "redmean"],
           "kind": ["", "scene background", "character portrait", "game sprite"],
           "genre": ["", "adventure game", "role-playing game", "action game", "strategy game", "puzzle game", "simulation game",
                     "sports game", "education game"],
           "era": ["", "1980s DOS game", "1990s DOS game"],
           "pixel_size": ["", "1x1", "2x1", "1x2", "2x2", "3x3", "4x1", "4x2", "4x4"],
           "thin_lines": ["0", "off", "2", "3", "4", "6", "8"],
           "angle_grid": ["pixel", "square", "diagonal", "isometric", "hex", "triangle"],
           "smooth": ["", "mode", "median", "none", "cells"], "filter": ["", "nearest", "box"]}

SIZES = {"art": [["Wide 4K", 3840, 2160], ["Wide", 1920, 1080], ["Extra wide", 3440, 1440], ["Square", 1024, 1024],
                 ["Big square", 2048, 2048], ["Tall 4K", 2160, 3840], ["Phone", 1080, 1920], ["Poster", 1536, 2048]],
         "pixel": [["Tiny sprite", 32, 32], ["Sprite", 64, 64], ["Big sprite", 128, 128], ["Huge sprite", 256, 256],
                   ["DOS screen", 320, 200], ["Wide scene", 480, 270], ["Big scene", 640, 360], ["Card", 192, 256]]}
STYLE_NAMES = {"mignola": "Mignola", "bourassa": "Bourassa", "painterly": "Painterly", "painterlyscene": "Painterly place",
               "dark": "Dark", "horror": "Horror", "geometric": "Angular", "cute": "Cute", "scene": "Whole scene",
               "portrait": "Portrait", "solo": "One subject", "8bit": "8-bit", "16bit": "16-bit", "gameboy": "Game Boy",
               "ega": "EGA", "dosrpg": "DOS RPG", "dosega": "DOS EGA", "outline": "Bold outline", "hyperlight": "Hyper Light",
               "deadcells": "Dead Cells", "stardew": "Stardew Valley", "darkest": "Darkest Dungeon", "hollowknight": "Hollow Knight",
               "finalfantasy": "Final Fantasy", "r3tr0": "Retro", "pixelartredmond": "Redmond pixels"}
FIRST_PALETTES = ["INK", "INK-CRIMSON", "EGA", "VGA", "NES", "GAMEBOY", "PICO-8", "C=64", "SYNTHEWAVE-CITY", "CYBERPUNK-NEONS"]
INK = {"styles": ["mignola"], "outW": 3840, "outH": 2160, "n": 4}
# Starting points of our own; the picture is gui/img/friends/<id>.jpg
LOOKS = [
    ("ink-noir", "Ink noir", "Heavy blacks and stark light, like a Mignola comic", {**INK, "palette": "INK"},
     "a huge ringed space station closing in on a black hole, tiny astronaut on a ledge in the foreground"),
    ("midnight-ink", "Midnight ink", "Ink noir with icy moonlight blue", {**INK, "palette": "INK-CRIMSON"},
     "a vampire's castle on a cliff under a giant moon, bats"),
    ("gothic", "Gothic painting", "Dark, hand-painted, Darkest Dungeon mood", {**INK, "styles": ["painterly"]},
     "a plague doctor with a lantern in a ruined cathedral"),
    ("digital", "Digital painting", "Clean and detailed, follows your words best",
     {"engine": "klein", "outW": 3840, "outH": 2160, "n": 2}, "a lighthouse on a cliff in a storm, a small boat fighting the waves"),
    ("synthwave", "Synthwave", "Neon pinks and purples", {"engine": "klein", "palette": "SYNTHEWAVE-CITY", "palette_strength": 0.6,
     "outW": 3840, "outH": 2160, "n": 2}, "a sports car driving toward a giant setting sun over a neon city"),
    ("horror", "Horror", "Creepy and unsettling", {**INK, "styles": ["horror", "dark"]},
     "a long abandoned hospital corridor, something tall standing at the far end"),
    ("sprite", "Game sprite", "One character, crisp pixels", {"art": False, "engine": "klein", "outW": 128, "outH": 128, "n": 4},
     "a brave knight with a red cape and a longsword"),
    ("vga", "VGA adventure", "A 1990s game screen", {"art": False, "engine": "klein", "outW": 640, "outH": 360, "palette": "VGA",
     "no_sprite_suffix": True, "n": 2}, "a cozy tavern at night, a bard on the left, a dwarf at the bar on the right")]
FOLDERS = [("FACTORY", "Retro looks", gui.PRESETS), ("KLEIN", "Scenes and sprites", os.path.join(gui.REPO, "presets")),
           ("TUNED FACTORY", "Hand-tuned", os.path.join(gui.REPO, "presets")),
           ("GAME TEXTURES", "Textures", os.path.join(gui.REPO, "presets"))]

PICS = {}               # name in the page's /pic/<name> -> file: the only files besides friends' own art it serves
_presets = {"for": None, "v": []}
_kept, _asking = {}, threading.RLock()


def kept(fn, *args):
    """fn(*args), remembered. Lists that come from the render server are asked for again after a minute, in the
    background: a busy or switched-off server must never hold up the page."""
    key = (fn.__name__, *map(str, args))
    with _asking:
        if key not in _kept:
            _kept[key] = [time.time(), fn(*args)]
        rec = _kept[key]
        if fn in (gui.load_loras, _adv_lists) and time.time() - rec[0] > 60:
            rec[0] = time.time()

            def again():
                new = fn(*args)
                if new[1] if isinstance(new, tuple) else new.get("live"):       # keep the old list if it didn't answer
                    rec[1] = new
            threading.Thread(target=again, daemon=True).start()
        return rec[1]


_adv_lists = gui.load_adv_lists
gui.load_adv_lists = lambda: kept(_adv_lists)            # the command builder asks for these on every call too


def palettes():
    have = kept(gui.load_palettes)
    order = [p for p in FIRST_PALETTES if p in have] + [p for p in have if p not in FIRST_PALETTES]
    return {p: [str(c).lstrip("#") for c in have[p]] for p in order}


def loras():
    live = kept(gui.load_loras)[0]
    known = kept(gui.load_presets)
    out = {f: known.get(f, {}).get("label") or re.sub(r"[-_]xl$|\.safetensors$", "", f[:-12]).replace("-", " ").replace("_", " ")
           for f in sorted(set(live) | {k for k in known if k.endswith(".safetensors")})
           if not re.search(r"lcm|klein|z_image|-0000\d\d\.", f)}
    return {"": "Pixel Art XL (the usual one)", "(none)": "None", **{k: v for k, v in out.items() if k != "pixel-art-xl.safetensors"}}


def checkpoints():
    live = [c for c in gui.load_adv_lists()["checkpoints"] if re.search(r"xl", c, re.I)]
    return sorted({JUGGERNAUT, "sd_xl_base_1.0.safetensors", *live})


def choices(key):
    if key in CHOICES:
        return CHOICES[key]
    if key == "palette":
        return ["none", *kept(gui.load_palettes)]
    if key == "dither":
        return kept(gui.pixelmon_constant, "DITHER_METHODS", ["none", "floyd-steinberg"])
    if key == "lora":
        return [*loras(), "pixel-art-xl.safetensors"]
    if key == "base":
        return ["", *checkpoints()]
    lists = gui.load_adv_lists()
    return ["", *lists[key + "s"], *(gui.FALLBACK_SAMPLERS if key == "sampler" else gui.FALLBACK_SCHEDULERS)]


def clean(raw):
    """Only the settings above, checked. ValueError says what is wrong, in words for the page."""
    if not isinstance(raw, dict):
        raise ValueError("bad request")
    out = {}
    for key, default in DEFAULTS.items():
        v = raw.get(key, default)
        name = key.replace("_", " ")
        if isinstance(default, bool):
            v = v is True or v == "both"                    # presets write a two-way tile as "both"
        elif key in NUMBERS:
            typ, lo, hi = NUMBERS[key]
            if v in ("", None) and key in MAY_BE_EMPTY:
                v = ""
            else:
                try:
                    v = typ(float(v))
                except (TypeError, ValueError, OverflowError):
                    raise ValueError(f"{name}: that isn't a number") from None
                if not lo <= v <= hi:
                    raise ValueError(f"{name} must be between {lo} and {hi}")
        elif key == "styles":
            known = kept(gui.load_styles)
            if not isinstance(v, list) or len(v) > 3 or any(not isinstance(s, str) or s not in known for s in v):
                raise ValueError("pick up to 3 of the listed styles")
        elif key == "negative":
            v = re.sub(r"[\s\x00-\x1f]+", " ", str(v or "")).strip()[:500]
        elif key == "from":
            if not isinstance(v, str) or not re.fullmatch(r"|[0-9]{14}-[0-9a-f]{8}-[0-9]", v):
                raise ValueError("pick one of your own pictures to change")
        elif not isinstance(v, str) or v not in choices(key):
            raise ValueError(f"{name}: pick one of the listed ones")
        out[key] = v
    top = MAX_ART if out["art"] else MAX_PIXEL
    if max(out["outW"], out["outH"]) > top or out["outW"] * out["outH"] > MAX_ART * 2160:
        raise ValueError(f"that's too big: up to {top} on a side" + (", and no more dots than 4K" if out["art"] else " for pixel art"))
    return out


def prompt_of(subject, f):
    """The page's words plus the caption words the LoRA was trained with, as pixelmon-gui adds them."""
    lora = kept(gui.load_presets).get(f["lora"]) or {}
    klein = f["engine"] == "klein" and not f["from"]
    parts = [subject] + ([lora["trigger"]] if lora.get("trigger") and not klein and not f["art"] else [])
    if klein or lora.get("kinds"):
        parts += [f[k] for k in ("kind", "genre", "era")]
    return ", ".join(p for p in parts if p)


def settings(subject, f, server, init):
    """Checked settings as pixelmon-gui's (params, advanced), with everything this page fills in by itself."""
    p = {k: f[k] for k in f if k not in ("outW", "outH", "sampler", "scheduler", "base", "surface", "smooth", "filter", "from",
                                         "denoise", "kind", "genre", "era")}
    klein = f["engine"] == "klein" and not init             # changing a picture is always SDXL
    adv = {k: f[k] for k in ("sampler", "scheduler", "base", "surface", "smooth", "filter") if f[k]}
    if f["art"] and not klein and not f["base"]:            # the recipe behind the painted looks
        adv = {"sampler": "dpmpp_2m_sde_gpu", "scheduler": "karras", **adv, "base": JUGGERNAUT}
    usual = (ART_STYLED_NEGATIVE if f["styles"] else kept(gui.pixelmon_constant, "ART_NEGATIVE", "")) if f["art"] else \
        kept(gui.pixelmon_constant, "PIXEL_NEGATIVE", "")
    mine = f["negative"]
    if mine and "blurry" not in mine:                       # a preset's list already has the usual words
        mine = f"{usual}, {mine}"
    p.update(prompt=prompt_of(subject, f), out=f"{f['outW']}x{f['outH']}", servers=server, name="art",
             negative=(mine or usual) + (", nsfw, nude" if f["art"] else ""), tile="both" if f["tile"] else "",
             seed=f["seed"] if f["seed"] != "" else -1, evolve_denoise=f["denoise"])
    if klein:
        if f["tile"] or f["surface"]:
            raise ValueError("seamless tiles need the SDXL engine")
        p.update(fast=False, cfg="")
    if f["art"]:
        p.update(lora="(none)", raw=False, transparent=False)
    return p, adv


def argv(subject, f, server, init=None):
    """The pixelmon command for checked settings. init: the friend's own picture to change."""
    p, adv = settings(subject, f, server, init)
    return gui.build_argv({**p, "adv": adv}, init=init)


def describe(f):
    """One line for the cards: what was asked for."""
    bits = ["digital art" if f["art"] else "pixel art", f"{f['outW']} × {f['outH']}", *[STYLE_NAMES.get(s, s) for s in f["styles"]],
            f["palette"] if f["palette"] != "none" else "", f["dither"] if f["dither"] != "none" else "",
            "klein" if f["engine"] == "klein" and not f["from"] else "SDXL", f"{f['n']} pictures" if f["n"] > 1 else "",
            "changing an earlier picture" if f["from"] else "", f"seed {f['seed']}" if f["seed"] != "" else ""]
    return ", ".join(b for b in bits if b)


def _usable(snap):
    """A saved preset that is all settings: no steering, depth, animation, LAB picture or upscaling behind it."""
    on = lambda k, w="use": isinstance(snap.get(k), dict) and bool(snap[k].get(w))
    form, adv = snap.get("form") or {}, snap.get("adv") or {}
    return not (on("steer") or on("depth") or on("lab", "active") or snap.get("anim") or snap.get("up") or form.get("exact")
                or form.get("in_layers") or adv.get("maps") or adv.get("maps_depth"))


def nice_name(name):
    words = re.sub(r"(?i)^(style|tuned)-", "", name).replace("_", "-").split("-")
    short = {"ega", "vga", "cga", "rpg", "agi", "dos", "npc", "zx", "nes", "ui", "3d", "tm", "tv"}
    words = [w.upper() if w.lower() in short else w.lower() for w in words if w]
    return " ".join([words[0][:1].upper() + words[0][1:], *words[1:]]) if words else name


def presets():
    """[{id, name, group, note, prompt, form, pic}]: ours first, then the preset folders. Read again only when the
    render server's LoRAs or checkpoints change, since a preset it can't draw is left out."""
    has = (tuple(loras()), tuple(checkpoints()))
    with _asking:
        if _presets["for"] != has:
            _presets.update(v=_read_presets(), **{"for": has})
        return _presets["v"]


def _read_presets():
    out = []
    for key, name, note, form, sample in LOOKS:
        PICS[f"look-{key}"] = os.path.join(IMG, "friends", key + ".jpg")
        out.append({"id": key, "name": name, "group": "Start here", "note": note, "prompt": sample, "form": form, "pic": f"look-{key}"})
    for folder, group, root in FOLDERS:
        d = os.path.join(root, folder)
        files = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.endswith(".json") and f[0] != ".")
        for i, fname in enumerate(files):
            try:
                with open(os.path.join(d, fname), encoding="utf-8") as fh:
                    j = json.load(fh)
                snap = j["snapshot"]
                if not _usable(snap) or fname[:-5] in ("evolve-starter", "fast-seed-hunt"):
                    continue
                raw = {**{"art": False, "engine": "sdxl"}, **snap["form"], **(snap.get("adv") or {}), "n": 2, "seed": ""}
                raw["fast"] = False
                form = clean(raw)
                argv("x", form, "local")                    # one that the builder refuses is no use to a friend
                pic = os.path.join(d, os.path.basename(j.get("image") or ""))
                subject = str(snap["form"].get("subject") or "")
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if not os.path.isfile(pic):
                continue
            key = f"preset-{group.split()[0].lower()}-{i}"
            PICS[key] = pic
            out.append({"id": key, "name": nice_name(j.get("name") or fname[:-5]), "group": group,
                        "note": re.sub(r"\s*\(sample:.*?\)", "", str(j.get("note") or ""))[:160], "prompt": subject,
                        "form": {k: v for k, v in form.items() if v != DEFAULTS[k]}, "pic": key})
    return out


def options():
    """Everything the page needs to draw its controls."""
    styles, samples = kept(gui.load_styles), kept(gui.style_samples)
    order = [s for s in STYLE_NAMES if s in styles] + [s for s in styles if s not in STYLE_NAMES]
    for s in order:
        if samples.get(s, {}).get("sample"):
            PICS[f"style-{s}"] = os.path.join(gui.REPO, "examples", samples[s]["sample"])
    dithers = choices("dither")
    for x in dithers:
        PICS[f"dither-{x}"] = os.path.join(IMG, f"dither-{x}.png")
    return {"defaults": DEFAULTS, "sizes": SIZES, "palettes": palettes(), "dithers": dithers,
            "styles": [{"id": s, "name": STYLE_NAMES.get(s) or s.capitalize(), "pic": f"style-{s}" if f"style-{s}" in PICS else ""} for s in order],
            "loras": loras(), "bases": {"": "Auto", **{c: c.rsplit(".", 1)[0].replace("_", " ") for c in checkpoints()}},
            "samplers": choices("sampler")[1:], "schedulers": choices("scheduler")[1:],
            "choices": CHOICES, "presets": presets()}


# Requests saved by the first two versions of this page named a size instead of giving one
OLD_SIZES = {"tiny": (32, 32), "sprite": (64, 64), "bigsprite": (128, 128), "hugesprite": (256, 256), "portrait": (128, 128),
             "scene": (320, 200), "widescene": (480, 270), "bigscene": (640, 360), "4k": (3840, 2160), "1440p": (2560, 1440),
             "1080p": (1920, 1080), "ultrawide": (3440, 1440), "4ktall": (2160, 3840), "phone": (1080, 1920),
             "poster": (1536, 2048), "square": (1024, 1024), "bigsquare": (2048, 2048)}


def from_old(j):
    w, h = OLD_SIZES.get(j.get("shape"), (128, 128))
    art = j.get("kind") == "art"
    f = {"art": art, "engine": j.get("engine"), "outW": w, "outH": h, "n": j.get("takes") or 1, "palette": j.get("palette") or "none",
         "styles": [s for s in (j.get("style"), j.get("frame")) if s], "palette_strength": j.get("strength") or 0.6,
         "dither": "none" if art else j.get("dither") or "none", "negative": j.get("negative") or "", "cfg": j.get("cfg") or "",
         "seed": j.get("seed") or "", "no_sprite_suffix": not art and j.get("shape") in ("portrait", "scene", "widescene", "bigscene")}
    return clean(f)
