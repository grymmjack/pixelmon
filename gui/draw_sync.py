#!/usr/bin/env python3
"""Sync pixelmon-gui presets into DRAW's AI generator config (~/.config/DRAW/DRAW.ai.cfg).

    gui/draw_sync.py                 plan only: what would be synced, and why anything is left out
    gui/draw_sync.py --test          also render every planned tool / style once on the render server,
                                     exactly as DRAW would run it; failures are dropped (results kept in
                                     ~/.config/DRAW/pixelmon-sync/test.json + a contact sheet)
    gui/draw_sync.py --write         write the config (refuses while DRAW is running: DRAW rewrites the
                                     file from memory on every generate, so an edit made under it is lost)
    gui/draw_sync.py --test --write  the usual: test, then write what passed

What goes where (DRAW holds at most 16 tools, 48 styles, 64 prompts — AI/AI.BI):
  TOOL    one per pixelmon mode: text -> sprite, art, img2img / restyle / depth / steer from the current
          layer or the document, fix / upscale the current layer
  STYLE   one per distinct preset *setting* (LoRA, size, palette, snap …), bound to the tool it needs.
          Presets that differ only in their subject share one style; their subjects become prompts.
          A style's settings live in ~/.config/DRAW/pixelmon-sync/args/NAME.args and DRAW passes
          @THAT-FILE (pixelmon reads @FILE as more arguments) — DRAW's ARGS field holds 256 characters,
          most presets need more.
  PROMPT  preset subjects, round-robin across the synced styles, up to the 64-prompt cap

Entries written last time are listed in ~/.config/DRAW/pixelmon-sync/state.json and replaced on the next
sync; everything else in DRAW.ai.cfg (your own tools / styles / prompts, [LAST]) is kept as it is.
"""
import argparse
import collections
import glob
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, REPO)
import server  # noqa: E402  (build_argv / upscale_argv: the GUI's own preset -> pixelmon translation)

DRAW_DIR = os.path.expanduser("~/.config/DRAW")
CFG = os.path.join(DRAW_DIR, "DRAW.ai.cfg")
HOME = os.path.join(DRAW_DIR, "pixelmon-sync")
STATE = os.path.join(HOME, "state.json")
TEST = os.path.join(HOME, "test.json")
ARGS_DIR = os.path.join(HOME, "args")
STEER_DIR = os.path.join(HOME, "steer")
EXE = os.path.expanduser("~/.local/bin/pixelmon")
MAX_TOOLS, MAX_STYLES, MAX_PROMPTS = 16, 48, 64          # DRAW AI/AI.BI
NAME_W, TOOL_ARGS_W, TEXT_W, DESC_W = 48, 512, 256, 128   # field widths of DRAW's AI_*_OBJ
# Folders in the order their presets claim the 48 style slots: hand-made first, bulk factory sets last.
FOLDER_PRIORITY = ["USER", "TUNED FACTORY", "UPSCALE AND REPAIR", "GAME TEXTURES", "GAME TEXTURES HD", "FACTORY", "UNFAKE"]
SKIP_FOLDERS = {"GAME ANIMATION": "animation: a GIF / strip, nothing DRAW can drop into one layer"}
OUT = "--output-to {outdir} --name {outname} --create-dirs --no-open"
BASE = '"{prompt}" --size {sw}x{sh} --seed {seed} '

TOOLS = [  # (name, ARGS)
    ("pixelmon presets", BASE + "--palette none " + OUT),
    ("pixelmon art", '"{prompt}" --art --base juggernautXL_v9.safetensors --size {scsw}x{scsh} --seed {seed} ' + OUT),
    ("pixelmon img2img layer", BASE + "--palette none --init {limg} --denoise 0.6 " + OUT),
    ("pixelmon restyle doc", BASE + "--palette none --control {dimg} --control-mode canny " + OUT),
    ("pixelmon depth doc", BASE + "--palette none --depth {dimg} " + OUT),
    ("pixelmon steer doc", BASE + "--palette none --steer {dimg} " + OUT),
    ("pixelmon fix layer", "--fix-jpeg {limg} --pixel-art " + OUT),
    ("pixelmon upscale layer", "--upscale {limg} " + OUT),
]
DROP = {"--server": 1, "--no-open": 0, "--show-prompt": 0, "-n": 1, "--name": 1, "--seed": 1}


def pixelmon_module():
    spec = importlib.util.spec_from_file_location("pixelmon_cli", os.path.join(REPO, "pixelmon.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------- presets -> styles
def ordered_presets():
    """(folder, name, record) for every saved preset, in the GUI's folder / preset order."""
    root = server.PRESETS
    for folder in sorted((f for f in os.listdir(root) if os.path.isdir(os.path.join(root, f)) and not f.startswith((".", "_"))),
                         key=lambda f: (FOLDER_PRIORITY.index(f) if f in FOLDER_PRIORITY else len(FOLDER_PRIORITY), f)):
        d = os.path.join(root, folder)
        try:
            with open(os.path.join(d, ".order.json"), encoding="utf-8") as fh:
                order = json.load(fh)
        except (OSError, ValueError):
            order = []
        names = [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(d, "*.json")) if not os.path.basename(f).startswith(".")]
        for n in [n for n in order if n in names] + sorted(n for n in names if n not in order):
            with open(os.path.join(d, n + ".json"), encoding="utf-8") as fh:
                yield folder, n, json.load(fh)


def form_params(snap, meta):
    """index.html params(): a preset's form snapshot -> the request the GUI would send.
    -> (form, params, prompt suffix the GUI adds after the subject, steering picks, depth picture)"""
    f = dict(snap.get("form") or {})
    lp = meta.get(f.get("lora") or "")
    lp = lp if isinstance(lp, dict) else {}
    klein = f.get("engine") == "klein"                         # no LoRA trigger; the tags are plain words it reads
    extra = ([lp["trigger"]] if lp.get("trigger") and not klein else []) + \
            ([f[k] for k in ("kind", "genre", "era") if f.get(k)] if lp.get("kinds") or klein else [])
    p = {"prompt": "SUBJECT", "negative": str(f.get("negative") or "").strip(), "lora": f.get("lora") or "",
         "lora_strength": f.get("lora_strength"), "styles": f.get("styles") or [],
         "out": f"{f['outW']}x{f['outH']}" if f.get("outW") and f.get("outH") else "",
         "art": f.get("art"), "raw": (not f.get("art")) and f.get("raw"), "tile": (f.get("tile_axes") or "both") if f.get("tile") else "",
         "palette": f.get("palette") or "none", "dither": f.get("dither") or "none",
         "seed": f.get("seed") if f.get("seedLock") and f.get("seed") not in ("", None) else -1,
         "adv": snap.get("adv") or {}, "servers": "rtx"}
    for k in ("snap_pixels", "snap_method", "fit_subject", "color_match", "transparent", "cutout", "cutout_key", "no_sprite_suffix",
              "palette_strength", "dither_amount", "despeckle", "pixel_angles", "angle_grid", "pixel_size", "thin_lines",
              "steps", "cfg", "fast", "engine", "colors"):
        p[k] = f.get(k)
    if klein:                                                  # what params() leaves out for klein
        p.update(tile="", fast=False)
    steer, sel = snap.get("steer") or {}, None
    if steer.get("use") and steer.get("sel") and not klein:
        sel = steer["sel"]
        p.update(steer=sel, steer_strength=steer.get("strength"), steer_weight_type=steer.get("weight"),
                 steer_combine=steer.get("combine"), steer_start=steer.get("start"), steer_end=steer.get("end"))
    dep, depth = snap.get("depth") or {}, None
    if dep.get("use") and dep.get("ref") and not klein:
        p["depth"] = {k: dep.get(k) for k in ("ref", "strength", "start", "end", "raw", "mask_bg")}
        depth = server.ref_path(dep["ref"])
    return f, p, ", ".join(extra), sel, depth


def shell_safe(text):
    """Prompt text for DRAW: it puts the prompt in "…" inside sh -c '…' without escaping, so an apostrophe
    (a wizard's study) ends the command. ’ reads the same to the model; " $ ` \\ are dropped."""
    return re.sub(r'["$`\\]', "", str(text).replace("'", "\u2019"))


def slug(s):
    return re.sub(r"[^\w-]+", "-", s).strip("-")


def link_steer(name, sel):
    """A preset's steering picks -> a folder of links (--steer takes a folder)."""
    d = os.path.join(STEER_DIR, slug(name))
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    for ref in sel:
        src = server.ref_path(ref)
        os.symlink(src, os.path.join(d, os.path.basename(src)))
    return d, len(sel)


def strip_argv(argv, defaults):
    """Drop what DRAW supplies itself (prompt, server, seed, name …); --out also sets --size, which beats the
    tool's --size {sw}x{sh} (a preset is tuned for its own size; DRAW fits the result into the box)."""
    out, i, seed = [], 0, 0
    while i < len(argv):
        a = argv[i]
        if a == "--seed":
            seed = int(argv[i + 1])
        if a in DROP:
            i += 1 + DROP[a]
            continue
        if a == "--negative" and argv[i + 1] in defaults:
            i += 2
            continue
        if a == "--out":
            out += ["--size", argv[i + 1]]
        out.append(a)
        i += 1
    return out, seed


def style_from_preset(folder, name, rec, meta, defaults):
    """-> a style dict, or raises ValueError(reason it can't go to DRAW)."""
    snap = rec.get("snapshot") or {}
    if folder in SKIP_FOLDERS:
        raise ValueError(SKIP_FOLDERS[folder])
    form = snap.get("form") or {}
    if "up" in snap and (folder == "UPSCALE AND REPAIR" or not form.get("subject")):
        return style_from_upscale(folder, name, snap)
    f, p, suffix, sel, depth = form_params(snap, meta)
    subject = shell_safe(re.sub(r"\s+", " ", str(f.get("subject") or "")).strip())
    suffix = shell_safe(suffix)
    if f.get("exact"):
        raise ValueError("a word-for-word (exact) prompt: no subject to swap for yours")
    if not subject:
        raise ValueError("no subject")
    steer_dir, steer_n = link_steer(name, sel) if sel else (None, 0)
    argv, seed = strip_argv(server.build_argv(p, steer_dir=steer_dir, steer_count=steer_n, depth=depth)[2:], defaults)
    return dict(name=name, folder=folder, tool="pixelmon presets", argv=argv, suffix=suffix, subject=subject, seed=seed)


def style_from_upscale(folder, name, snap):
    up = snap.get("up") or {}
    to = str(up.get("to") or "").lower()
    if not (to == "1x" or (up.get("pixel") and not to)):
        raise ValueError("enlarges the picture: DRAW would only shrink it back into the box")
    argv, _ = strip_argv(server.upscale_argv(up, "IN.png", "rtx")[3:], set())
    tool = "pixelmon fix layer" if up.get("pixel") else "pixelmon upscale layer"
    if tool == "pixelmon fix layer":
        argv = [a for a in argv if a != "--pixel-art"]
    return dict(name=name, folder=folder, tool=tool, argv=argv, suffix="", subject="", seed=0)


def plan(meta, defaults, user_styles, user_prompts, passed=None, room=None, failed=()):
    """-> (styles, prompts, skipped{reason: [names]}). passed = names that rendered OK in --test (None: no filter)."""
    skipped = collections.defaultdict(list)
    groups = collections.OrderedDict()
    for folder, name, rec in ordered_presets():
        try:
            s = style_from_preset(folder, name, rec, meta, defaults)
        except (ValueError, OSError) as e:
            skipped[str(e)].append(f"{folder}/{name}")
            continue
        groups.setdefault((s["tool"], tuple(s["argv"]), s["suffix"], s["seed"]), []).append(s)
    styles, used = [], {s.lower() for s in user_styles}
    for key, members in groups.items():
        first = members[0]
        label = "pm " + first["name"] + (f" +{len(members) - 1}" if len(members) > 1 else "")
        label = label[:NAME_W]
        while label.lower() in used:
            label = label[:NAME_W - 2] + "_"
        st = dict(first, label=label, members=members,
                  desc=(f"{first['folder']}: " + ", ".join(m["name"] for m in members))[:DESC_W])
        if passed is not None and label not in passed:
            skipped["failed the test render" if label in failed else
                    f"no room: DRAW holds {MAX_STYLES} styles (never tested)"].append(f"{first['folder']}/{first['name']}")
            continue
        if len(styles) >= (MAX_STYLES - len(user_styles) if room is None else room):
            skipped[f"no room: DRAW holds {MAX_STYLES} styles"].append(f"{first['folder']}/{first['name']}")
            continue
        used.add(label.lower())
        styles.append(st)
    # prompts: each style's subjects in turn, round-robin, until the cap
    room = MAX_PROMPTS - len(user_prompts)
    queues = [[m for m in st["members"] if m["subject"]] for st in styles]
    prompts, seen, i = [], {p.lower() for p in user_prompts}, 0
    while room > 0 and any(queues):
        q = queues[i % len(queues)]
        if q:
            m = q.pop(0)
            nm = ("pm " + m["name"])[:NAME_W]
            if nm.lower() not in seen and m["subject"].lower() not in seen:
                prompts.append(dict(name=nm, text=m["subject"][:TEXT_W]))
                seen |= {nm.lower(), m["subject"].lower()}
                room -= 1
        i += 1
    return styles, prompts, skipped


# ---------------------------------------------------------------- DRAW.ai.cfg
KEYS = {"TOOL": ["NAME", "EXE", "DIR", "ARGS"], "STYLE": ["NAME", "TOOL", "PREFIX", "SUFFIX", "ARGS", "DESC", "SEED"],
        "PROMPT": ["NAME", "TEXT"], "LAST": ["TOOL", "STYLE", "PROMPT", "SEED"]}


def read_cfg(path):
    head, secs, cur = [], [], None
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().splitlines():
            m = re.fullmatch(r"\s*\[(\w+)\]\s*", line)
            if m:
                cur = (m.group(1).upper(), {})
                secs.append(cur)
            elif cur is None:
                head.append(line)
            elif "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                cur[1][k.strip().upper()] = v
    return head, secs


def write_cfg(path, head, secs):
    lines = list(head)
    while lines and lines[-1] == "":
        lines.pop()
    for kind, kv in secs:
        lines += ["", f"[{kind}]"]
        keys = KEYS.get(kind, []) + [k for k in kv if k not in KEYS.get(kind, [])]
        lines += [f"{k}={kv[k]}" for k in keys if k in kv]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


def args_file(label):
    return os.path.join(ARGS_DIR, slug(label) + ".args")


def style_args(st):
    """The style's ARGS: its settings file (one argument per line, so nothing needs shell quoting)."""
    return "@" + args_file(st["label"])


def write_args_files(styles):
    shutil.rmtree(ARGS_DIR, ignore_errors=True)
    os.makedirs(ARGS_DIR, exist_ok=True)
    for st in styles:
        with open(args_file(st["label"]), "w", encoding="utf-8") as fh:
            fh.write("\n".join(st["argv"]) + "\n")


# ---------------------------------------------------------------- --test: run each one the way DRAW does
def expand(tmpl, v):
    for k, val in v.items():
        tmpl = tmpl.replace("{" + k + "}", val)
    return tmpl


def run_like_draw(tool_args, style_argstr, prompt, seed, outdir, inputs):
    """DRAW: sh -c '... cd DIR && "EXE" ARGS [STYLE ARGS] > log'. -> (ok, picture or error)."""
    os.makedirs(outdir, exist_ok=True)
    v = {"prompt": prompt, "sw": "320", "sh": "200", "scsw": "1280", "scsh": "800", "seed": str(seed),
         "outdir": outdir, "outname": "draw-ai", **inputs}
    args = expand(tool_args, v) + (" " + expand(style_argstr, v) if style_argstr else "")
    log = os.path.join(outdir, "_run.log")
    cmd = f"""sh -c 'cd "{REPO}" && "{EXE}" {args} > "{log}" 2>&1'"""
    t = time.time()
    rc = subprocess.call(cmd, shell=True, timeout=900)
    pics = sorted(glob.glob(os.path.join(outdir, "*.png")))
    pics = [p for p in pics if not os.path.basename(p).startswith("_")]
    if rc == 0 and pics:
        return True, pics[0], time.time() - t
    try:
        with open(log, encoding="utf-8", errors="replace") as fh:
            tail = [ln for ln in fh.read().splitlines() if ln.strip()][-3:]
    except OSError:
        tail = ["the shell rejected the command (quoting)"]
    return False, " | ".join(tail)[-300:] or f"exit {rc}", time.time() - t


def test_inputs():
    """{limg}/{dimg} stand-ins: a real pixel-art picture from the presets (as DRAW would export a layer)."""
    d = os.path.join(HOME, "test-inputs")
    os.makedirs(d, exist_ok=True)
    src = next(iter(sorted(glob.glob(os.path.join(server.PRESETS, "TUNED FACTORY", "*.png")))), None)
    out = os.path.join(d, "layer.png")
    if src and not os.path.isfile(out):
        subprocess.check_call(["magick", src, "-filter", "point", "-resize", "320x200", "-background", "white",
                               "-gravity", "center", "-extent", "320x200", out])
    return {"limg": out, "dimg": out}


def run_tests(styles, only_new=False, want=None):
    results = {}
    if only_new and os.path.isfile(TEST):
        with open(TEST, encoding="utf-8") as fh:
            results = json.load(fh)
    inputs = test_inputs()
    root = os.path.join(HOME, "test-runs", time.strftime("%Y%m%d-%H%M%S"))
    jobs = [("tool", name, args, "", "a red potion bottle, game item", 4242) for name, args in TOOLS]
    tool_args = dict(TOOLS)
    for st in styles:
        prompt = (st["subject"] or "a red potion bottle") + (", " + st["suffix"] if st["suffix"] else "")
        jobs.append(("style", st["label"], tool_args[st["tool"]], style_args(st), prompt, st["seed"] or 4242))
    good = 0
    for n, (kind, name, targs, sargs, prompt, seed) in enumerate(jobs, 1):
        key = f"{kind}:{name}"
        if kind == "style" and want is not None and good >= want:
            break                                          # enough styles work: the rest wouldn't fit anyway
        if only_new and results.get(key, {}).get("ok"):
            good += kind == "style"
            continue
        ok, what, secs = run_like_draw(targs, sargs, prompt, seed, os.path.join(root, slug(key)), inputs)
        results[key] = {"ok": ok, "picture" if ok else "error": what, "secs": round(secs, 1)}
        good += ok and kind == "style"
        print(f"  [{n}/{len(jobs)}] {'OK ' if ok else 'FAIL'} {key}  ({secs:.0f}s){'' if ok else '  ' + what}", flush=True)
        with open(TEST, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=1)
    pics = [r["picture"] for r in results.values() if r.get("ok")]
    if pics:
        sheet = os.path.join(HOME, "test-sheet.png")
        subprocess.call(["montage", *pics, "-resize", "320x200>", "-background", "#282828", "-geometry", "+4+4",
                         "-tile", "6x", sheet])
        print(f"  contact sheet: {sheet}")
    return results


# ---------------------------------------------------------------- main
def draw_running():
    return subprocess.call(["pgrep", "-x", "DRAW.run"], stdout=subprocess.DEVNULL) == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="write DRAW.ai.cfg (DRAW must be closed)")
    ap.add_argument("--test", action="store_true", help="render each tool / style once first; keep only what works")
    ap.add_argument("--retest", action="store_true", help="with --test: re-run everything, not just new / failed ones")
    ap.add_argument("--no-test-filter", action="store_true", help="--write without a test: keep styles that never ran")
    a = ap.parse_args()

    if a.write and draw_running():
        sys.exit("DRAW is running — quit it first (it rewrites DRAW.ai.cfg from memory and would undo the sync).")
    pm = pixelmon_module()
    defaults = {pm.PIXEL_NEGATIVE, pm.ART_NEGATIVE}
    with open(os.path.join(HERE, "presets.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    os.makedirs(HOME, exist_ok=True)
    try:
        with open(STATE, encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {"tools": [], "styles": [], "prompts": []}
    head, secs = read_cfg(CFG)
    mine = {"TOOL": set(state["tools"]), "STYLE": set(state["styles"]), "PROMPT": set(state["prompts"])}
    keep = [(k, kv) for k, kv in secs if kv.get("NAME", "") not in mine.get(k, ())]
    user = {k: [kv.get("NAME", "") for kk, kv in keep if kk == k] for k in ("TOOL", "STYLE", "PROMPT")}
    tools = [t for t in TOOLS if t[0] not in user["TOOL"]]
    if len(user["TOOL"]) + len(tools) > MAX_TOOLS:
        tools = tools[:MAX_TOOLS - len(user["TOOL"])]
    for name, args in tools:
        if len(args) > TOOL_ARGS_W:
            sys.exit(f"tool {name}: ARGS longer than DRAW's {TOOL_ARGS_W} characters")

    styles, prompts, skipped = plan(meta, defaults, user["STYLE"], user["PROMPT"])
    write_args_files(styles)
    if a.test:                       # every candidate, in priority order, until the free style slots are filled
        cands, _, _ = plan(meta, defaults, user["STYLE"], user["PROMPT"], room=10 ** 6)
        write_args_files(cands)
        want = MAX_STYLES - len(user["STYLE"])
        print(f"test-rendering {len(tools)} tools + styles until {want} work, on the render server …")
        res = run_tests(cands, only_new=not a.retest, want=want)
    elif os.path.isfile(TEST) and not a.no_test_filter:
        with open(TEST, encoding="utf-8") as fh:
            res = json.load(fh)
    else:
        res = None
    if res is not None:
        passed = {k.split(":", 1)[1] for k, r in res.items() if r.get("ok")}
        tested = {k.split(":", 1)[1] for k in res}
        tools = [t for t in tools if t[0] in passed or t[0] not in tested]
        styles, prompts, skipped = plan(meta, defaults, user["STYLE"], user["PROMPT"], passed=passed,
                                        failed={k.split(":", 1)[1] for k, r in res.items() if not r.get("ok")})
        styles = [s for s in styles if s["tool"] in {t[0] for t in tools}]
        write_args_files(styles)

    print(f"\nDRAW.ai.cfg: keep {len(user['TOOL'])} tools / {len(user['STYLE'])} styles / {len(user['PROMPT'])} prompts of your own")
    print(f"  + {len(tools)} tools:  " + ", ".join(t[0] for t in tools))
    print(f"  + {len(styles)} styles (from {sum(len(s['members']) for s in styles)} presets)")
    for s in styles:
        print(f"      {s['label']:<40} -> {s['tool']}")
    print(f"  + {len(prompts)} prompts")
    for why, names in skipped.items():
        print(f"  skipped ({why}): {len(names)}  e.g. {', '.join(names[:3])}")
    if not a.write:
        print("\n(plan only — add --write to update DRAW.ai.cfg)")
        return

    new = [("TOOL", {"NAME": n, "EXE": EXE, "DIR": REPO, "ARGS": args}) for n, args in tools]
    new += [("STYLE", {"NAME": s["label"], "TOOL": s["tool"], "PREFIX": "", "SUFFIX": s["suffix"][:TEXT_W],
                       "ARGS": style_args(s), "DESC": s["desc"], "SEED": str(s["seed"])}) for s in styles]
    new += [("PROMPT", {"NAME": p["name"], "TEXT": p["text"]}) for p in prompts]
    last = [(k, kv) for k, kv in keep if k == "LAST"]
    body = [(k, kv) for k, kv in keep if k != "LAST"]
    order = {"TOOL": 0, "STYLE": 1, "PROMPT": 2}
    merged = sorted(body + new, key=lambda s: order.get(s[0], 3)) + last    # stable: yours first in each block
    shutil.copy2(CFG, CFG + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
    write_cfg(CFG, head, merged)
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump({"tools": [t[0] for t in tools], "styles": [s["label"] for s in styles],
                   "prompts": [p["name"] for p in prompts], "synced": time.strftime("%Y-%m-%d %H:%M:%S")}, fh, indent=1)
    print(f"\nwrote {CFG} (backup next to it)")


if __name__ == "__main__":
    main()
