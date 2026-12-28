"""Who the friends are on the pixelmon-friends page: their names, their preset folders in pixelmon-gui, and the pager.

Each browser that signs in is one friend, called "friend 1a2b" until the owner names them on the desk. Two browsers
given the same folder share its presets. Presets are ordinary pixelmon-gui presets, with one more key ("friend") that
says they came from here: friends only ever see, load or delete presets that carry it.
"""
import json, os, re, shutil, threading, time

import friends_form as form

gui = form.gui
MAX_PRESETS, MAX_CHAT, MAX_FEED = 200, 200, 60
GALLERY = os.path.join(gui.GALLERY_HOME, "gui")          # where pixelmon-gui looks for a picture to change
LOCK = threading.RLock()
FILE = None
PEOPLE = {}                 # sid -> {"name", "folder", "seen", "chat": [{"n", "me", "text", "t"}], "pages": [time, …]}
FEED = []                   # what friends did lately: {"t", "sid", "what"}


def start(out):
    global FILE
    FILE = os.path.join(out, "people.json")
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
        PEOPLE.update({s: {**blank(s), **p} for s, p in d.get("people", {}).items()})
        FEED.extend(d.get("feed", [])[-MAX_FEED:])
    except (OSError, ValueError, AttributeError, TypeError):
        pass


def keep():
    with open(FILE + ".new", "w", encoding="utf-8") as f:
        json.dump({"people": PEOPLE, "feed": FEED}, f, indent=1)
    os.chmod(FILE + ".new", 0o600)
    os.replace(FILE + ".new", FILE)


def blank(sid):
    return {"name": f"friend {sid[:4]}", "folder": f"friend-{sid[:4]}", "seen": 0, "chat": [], "pages": []}


def person(sid):
    with LOCK:
        return PEOPLE.setdefault(sid, blank(sid))


def did(sid, what):
    with LOCK:
        FEED.append({"t": time.time(), "sid": sid, "what": what[:160]})
        del FEED[:-MAX_FEED]
        keep()


# ---- the pager -------------------------------------------------------------------------------------------------
def say(sid, text, me):
    """me: written by the owner. Friends get 10 messages a minute."""
    text = re.sub(r"[ \t\x00-\x09\x0b-\x1f]+", " ", str(text or "")).strip()[:500]
    if not text:
        raise ValueError("write something first")
    with LOCK:
        p, now = person(sid), time.time()
        if not me:
            p["pages"] = [t for t in p["pages"] if t > now - 60]
            if len(p["pages"]) >= 10:
                raise ValueError("that's a lot of paging, give it a minute")
            p["pages"].append(now)
        p["chat"].append({"n": (p["chat"][-1]["n"] if p["chat"] else 0) + 1, "me": me, "text": text, "t": now})
        del p["chat"][:-MAX_CHAT]
        keep()


# ---- presets ---------------------------------------------------------------------------------------------------
def snapshot(prompt, f, seed, parent=None):
    """pixelmon-gui's own preset format. Everything this page decides by itself is written out, so the GUI needs no
    defaults of ours to make the same picture."""
    p, adv = form.settings(prompt, f, "local", bool(f["from"]))
    keys = ("engine", "colors", "kind", "genre", "era", "outW", "outH", "snap_pixels", "snap_method", "transparent", "cutout",
            "fit_subject", "color_match", "art", "no_sprite_suffix", "tile", "palette", "palette_strength", "dither",
            "dither_amount", "despeckle", "pixel_angles", "angle_grid", "pixel_size", "thin_lines", "steps", "styles")
    out = {**{k: f[k] for k in keys}, "subject": prompt, "negative": p["negative"], "seed": seed, "seedLock": True, "n": 1,
           "lora": p["lora"] or "pixel-art-xl.safetensors", "lora_strength": f["lora_strength"] if p["lora"] else 1,
           "tile_axes": "both", "raw": p["raw"], "fast": p["fast"], "cfg": p["cfg"], "exact": False, "in_layers": False,
           "keep_painting": False, "cutout_key": False}
    return {"form": out, "adv": adv, "steer": {"use": False, "sel": []}, "depth": {"use": False},
            "evo": {"parent": parent, "init": True, "denoise": f["denoise"], "steerOn": False, "steer": 0, "n": 1, "perChild": False}}


def folder_files(folder):
    d = gui.preset_dir(folder)
    return [os.path.join(d, x) for x in sorted(os.listdir(d)) if x.endswith(".json") and x[0] != "."] if folder and os.path.isdir(d) else []


def presets(sid):
    """The friend's presets, newest first. Read from disk each time: the owner may rename or delete them in the GUI."""
    out = []
    for path in folder_files(person(sid)["folder"]):
        rec = gui._read_json(path, None)
        if isinstance(rec, dict) and isinstance(rec.get("friend"), dict):
            name = os.path.basename(path)[:-5]
            try:
                f = form.clean(rec["friend"].get("form"))
            except ValueError:                           # a LoRA or model that is gone since
                continue
            out.append({"id": name, "name": name.replace("-", " "), "prompt": str(rec["friend"].get("prompt") or ""), "form": f,
                        "what": form.describe(f), "saved": rec.get("saved") or 0, "pic": bool(rec.get("image"))})
    return sorted(out, key=lambda p: -p["saved"])


def preset_file(sid, name):
    """The json of one of this friend's presets, or None. name is only ever compared, never used as a path."""
    return next((p for p in folder_files(person(sid)["folder"]) if os.path.basename(p)[:-5] == name
                 and isinstance((gui._read_json(p, None) or {}).get("friend"), dict)), None)


def preset_picture(sid, name):
    path = preset_file(sid, name)
    image = os.path.basename((gui._read_json(path, {}) or {}).get("image") or "") if path else ""
    full = os.path.join(os.path.dirname(path), image) if image else ""
    return full if full and os.path.isfile(full) else None


def save_preset(sid, name, prompt, f, picture, small, source=None):
    """A finished picture as a preset that draws it again. source: the picture it was changed from."""
    name = gui.safe_name(re.sub(r"\s+", "-", str(name or "").strip()), 48)
    if not name:
        raise ValueError("give it a name, with letters or numbers")
    seed = re.search(r"_s(\d+)_", os.path.basename(picture))
    if not seed:
        raise ValueError("this picture's seed is unknown, so it can't be saved")
    with LOCK:
        folder = person(sid)["folder"]
        d = gui.preset_dir(folder)
        os.makedirs(d, exist_ok=True)
        if len(folder_files(folder)) >= MAX_PRESETS:
            raise ValueError(f"that's {MAX_PRESETS} presets, delete one first")
        new, k = name, 2
        while os.path.exists(os.path.join(d, new + ".json")):
            new, k = f"{name}-{k}", k + 1
        f = {**f, "seed": int(seed[1]), "n": 1}
        parent = None
        if source:                                       # the GUI can only start from a picture in its own gallery
            keepdir = "friends-" + gui.safe_name(folder)
            os.makedirs(os.path.join(GALLERY, keepdir), exist_ok=True)
            kept = new + "-start.png"
            shutil.copyfile(source, os.path.join(GALLERY, keepdir, kept))
            parent = {"dir": keepdir, "file": kept, "gen": 0}
        shown = small if os.path.isfile(small) else picture
        image = new + os.path.splitext(shown)[1]
        shutil.copyfile(shown, os.path.join(d, image))
        gui._write_json(os.path.join(d, new + ".json"), {
            "name": new, "saved": time.time(), "note": f"Made by {person(sid)['name']} on the friends' page.", "image": image,
            "snapshot": snapshot(prompt, f, f["seed"], parent), "friend": {"prompt": prompt, "form": f}})
    return new


def delete_preset(sid, name):
    with LOCK:
        path = preset_file(sid, name)
        if not path:
            raise ValueError("that preset is gone already")
        picture = preset_picture(sid, name)
        os.remove(path)
        if picture:
            os.remove(picture)


def rename(sid, name, folder):
    """The desk names a friend and their folder; their presets move along."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:40]
    folder = gui.folder_name(folder)
    if not name or not folder:
        raise ValueError("a name and a folder, please")
    with LOCK:
        p = person(sid)
        old = p["folder"]
        shared = any(q["folder"] == old for s, q in PEOPLE.items() if s != sid)
        if folder != old:
            mine = [] if shared else [os.path.basename(x)[:-5] for x in folder_files(old)
                                      if isinstance((gui._read_json(x, None) or {}).get("friend"), dict)]
            os.makedirs(gui.preset_dir(folder), exist_ok=True)      # there from the start, so it can be seen in the GUI
            for x in mine:
                gui.move_preset(gui.preset_id(old, x), folder)
            d = gui.preset_dir(old)
            if mine and os.path.isdir(d) and set(os.listdir(d)) <= {gui.PRESET_ORDER}:     # nothing left in it
                if os.path.exists(os.path.join(d, gui.PRESET_ORDER)):
                    os.remove(os.path.join(d, gui.PRESET_ORDER))
                os.rmdir(d)
        p.update(name=name, folder=folder)
        keep()
