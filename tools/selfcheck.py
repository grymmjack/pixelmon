#!/usr/bin/env python3
"""Assert the things that broke silently. Run after touching pixelmon.py, animate.py or bin/pixelmon.

WHY THIS EXISTS

The costly bugs in pixelmon's history didn't crash; they quietly did the wrong thing:

    an identical re-run answered from ComfyUI's cache with "success" and no images
    a failed node waited out the full 10-minute timeout (animate.py did, until it used pixelmon's wait)
    a farm box that fails every prompt (a POISONED server) freeing up first and eating the queue
    a requeued farm job that no idle box ever picked up, and a run that still exited 0
    Ctrl-C leaving the rest of a 128-job batch rendering on the GPU for nobody
    the wrapper starting a local ComfyUI for --server http://127.0.0.1:8189, --server=rtx or --version
    PIL re-saves dropping the recipe ComfyUI embeds in every PNG
    an outdated PixelArtPalette on a farm box silently IGNORING inputs it doesn't know

An assertion re-checks each of these every time, offline (no ComfyUI, no GPU): graphs are built with
--print-graph, servers are tiny in-process stubs, the farm runs against fake boxes.

    tools/selfcheck.py            # all checks
    tools/selfcheck.py -v         # show each result
"""
import argparse
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
os.environ.pop("PIXELMON_SERVER", None)
os.environ["NO_COLOR"] = "1"
import pixelmon as P      # noqa: E402
import manifest           # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    return ok


def graph(*args):
    """The API graph pixelmon would send for these flags (built offline with --print-graph)."""
    out, err = io.StringIO(), io.StringIO()
    old = sys.argv
    sys.argv = ["pixelmon", *args, "--print-graph"]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            P.main()
    finally:
        sys.argv = old
    return json.loads(out.getvalue())


def by_class(g, cls):
    return [k for k, v in g.items() if v["class_type"] == cls]


class Stub:
    """A tiny HTTP server answering from a dict of path -> JSON (or a callable(path, body) -> (code, JSON))."""
    def __init__(self, routes):
        self.routes, self.posts = routes, []
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, body=None):
                path = self.path.split("?")[0]
                r = stub.routes.get(path)
                if r is None:
                    r = next((v for k, v in stub.routes.items() if k.endswith("*") and path.startswith(k[:-1])), None)
                code, obj = (r(path, body) if callable(r) else (200, r)) if r is not None else (404, {})
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._answer()

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                stub.posts.append((self.path, json.loads(body or b"{}")))
                self._answer(body)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


def node_inputs():
    """Every input name PixelArtPalette declares, read from the node's source (it needs torch to import)."""
    src = open(os.path.join(HERE, "custom_nodes", "pixelart_palette", "nodes.py"), encoding="utf-8").read()
    body = src[src.index("class PixelArtPalette"):]
    body = body[body.index("def INPUT_TYPES"):body.index("RETURN_TYPES")]
    return set(re.findall(r'"(\w+)":\s*\(', body))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="pixelmon-selfcheck-")
    try:
        from PIL import Image
    except ImportError:
        Image = None

    # --- the wait / error classifier ------------------------------------------------------------------
    err = {"status": {"status_str": "error", "messages": [["execution_error", {
        "node_type": "LoraLoader", "node_id": "15", "exception_type": "FileNotFoundError",
        "exception_message": "lora missing"}]]}, "outputs": {}}
    stopped = {"status": {"status_str": "error", "messages": [["execution_interrupted", {}]]}, "outputs": {}}
    cached = {"status": {"status_str": "success", "completed": True}, "outputs": {}}
    running = {"status": {"status_str": "success", "completed": False}, "outputs": {}}
    oom = "KSampler (node 3): torch.OutOfMemoryError: CUDA out of memory"
    check("a failed node is an error, naming the node; an interrupt says so",
          "LoraLoader" in (P._render_error(err) or "") and "interrupted" in (P._render_error(stopped) or "")
          and P._render_error(cached) is None and P._render_error(running) is None, P._render_error(err))
    check("an identical cached re-run (success, no images) is cached-empty, not a failure",
          P._cached_empty(cached) and not P._cached_empty(running) and not P._cached_empty(err))
    check("OOM and a loader IndexError are transient; a missing model isn't",
          P._transient(oom) and P._transient("CheckpointLoaderSimple (node 4): IndexError: list index out of range")
          and not P._transient(P._render_error(err)))

    # wait() against a stub server: fails fast, re-saves a cached re-run, forgets finished prompts
    hist = {"e1": err, "c1": cached, "ok": {"status": {"status_str": "success", "completed": True},
                                          "outputs": {"11": {"images": [{"filename": "x.png"}]}}}}
    st = Stub({"/history/*": lambda path, body: (200, {path.rsplit("/", 1)[1]: hist[path.rsplit("/", 1)[1]]}
                                                    if path.rsplit("/", 1)[1] in hist else {}),
               "/queue": {"queue_running": [], "queue_pending": []}})
    t0 = time.time()
    try:
        P.wait("e1", st.url)
        failed_fast = False
    except P.RenderFailed as e:
        failed_fast = "LoraLoader" in str(e) and time.time() - t0 < 5
    check("wait() raises RenderFailed at once on a node error (not after the 600 s timeout)", failed_fast,
          f"{time.time() - t0:.1f}s")
    asked = []
    P.SENT[st.url] = {"c1"}
    with contextlib.redirect_stdout(io.StringIO()):
        outs = P.wait("c1", st.url, resubmit=lambda fresh: asked.append(fresh) or "ok")
    check("wait() re-saves a cached re-run once (fresh=True) and returns the new prompt's images",
          asked == [True] and "11" in outs and not P.SENT[st.url], f"resubmits {asked}, SENT {P.SENT[st.url]}")
    try:
        P.wait("c1", st.url)
        nores = False
    except P.RenderFailed:
        nores = True
    check("a cached re-run with no way to resend it is a failed job, not a hang", nores)
    g0 = {"9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "pixelmon/x_s5"}}}
    fc = P.fresh_copy(g0)
    check("fresh_copy saves into a new subfolder, same file name, original untouched",
          re.fullmatch(r"pixelmon/rerun-[0-9a-f]{8}/x_s5", fc["9"]["inputs"]["filename_prefix"])
          and g0["9"]["inputs"]["filename_prefix"] == "pixelmon/x_s5", fc["9"]["inputs"]["filename_prefix"])
    st.close()

    # --- Ctrl-C / Cancel: our queued prompts go, the running one is interrupted only if it's ours -----------
    for running_pid, want_interrupt in (("ours1", True), ("theirs", False)):
        q = {"queue_running": [[0, running_pid]], "queue_pending": [[1, "ours2"]]}
        st = Stub({"/queue": lambda path, body, q=q: (200, {} if body is not None else q), "/interrupt": {}})
        P.SENT.clear()
        P.SENT[st.url] = {"ours1", "ours2"}
        with contextlib.redirect_stdout(io.StringIO()):
            P.cancel_sent("test")
        deleted = [b.get("delete") for pth, b in st.posts if pth == "/queue"]
        interrupted = any(pth == "/interrupt" for pth, _ in st.posts)
        check(f"cancel deletes our prompts and {'interrupts ours' if want_interrupt else 'leaves another client running'}",
              deleted == [["ours1", "ours2"]] and interrupted == want_interrupt and not P.SENT[st.url],
              f"deleted {deleted}, interrupt {interrupted}")
        st.close()
    P.SENT.clear()

    # --- readable /prompt rejections ------------------------------------------------------------------
    txt = P.rejection_text(json.dumps({
        "error": {"type": "prompt_outputs_failed_validation", "message": "Prompt outputs failed validation"},
        "node_errors": {"10": {"class_type": "PixelArtPalette", "errors": [
            {"type": "value_not_in_list", "message": "Value not in list", "details": "palette: 'FOO' not in [...]"}]}}}))
    check("a /prompt rejection reads 'node 10 (PixelArtPalette): …', not raw JSON",
          "node 10 (PixelArtPalette): Value not in list — palette: 'FOO'" in txt and "{" not in txt.split("\n", 1)[1], txt)

    # --- capability check -------------------------------------------------------------------------------
    info = {
        "/object_info/CheckpointLoaderSimple": {"CheckpointLoaderSimple": {"input": {"required": {
            "ckpt_name": [["sd_xl_base_1.0.safetensors"], {}]}}}},
        "/object_info/ControlNetLoader": {"ControlNetLoader": {"input": {"required": {
            "control_net_name": ["COMBO", {"options": ["other.safetensors"]}]}}}},
        "/object_info/PixelArtPalette": {"PixelArtPalette": {"input": {"required": {"image": ["IMAGE"]},
                                                                       "optional": {"palette": [["none"], {}]}}}},
        "/object_info/*": {},
    }
    st = Stub(info)
    g = {"4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
         "53": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "controlnet-union-sdxl-promax.safetensors"}},
         "10": {"class_type": "PixelArtPalette", "inputs": {"image": ["8", 0], "palette": "none", "thin_lines": 2}},
         "70": {"class_type": "SeamlessTile", "inputs": {}}}
    probs = P.graph_problems(g, st.url)
    hint = P.provision_hint(probs)
    check("the capability check finds a missing model (new-style combo), an unknown node input, a missing node",
          len(probs) == 3 and any("controlnet-union" in x for x in probs) and any("thin_lines" in x for x in probs)
          and any("SeamlessTile" in x for x in probs) and "--lab" in hint, " | ".join(probs) + " || " + hint)
    st.close()
    groups = P._model_groups()
    defaults = ["sd_xl_base_1.0.safetensors", "pixel-art-xl.safetensors", "lcm-lora-sdxl.safetensors",
                "controlnet-union-sdxl-promax.safetensors", "controlnet-depth-sdxl-1.0.safetensors",
                "ip-adapter-plus_sdxl_vit-h.safetensors", "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors",
                "birefnet.safetensors", "hunyuan3d-dit-v2_fp16.safetensors", "sdxl-inpainting-0.1.fp16.safetensors",
                "4x-realesrgan-x4plus.pth", "1x-DeJPG-realplksr-otf.safetensors"]
    check("download-models.sh fetches every default model (the provisioning hint can name its group)",
          all(m in groups for m in defaults), f"missing: {[m for m in defaults if m not in groups]}")

    # --- graph wiring ----------------------------------------------------------------------------------
    pal_inputs = node_inputs()
    g = graph("a goblin", "--seed", "5", "--thin-lines", "2", "--pixel-size", "2x1")
    sent = set(g["10"]["inputs"])
    check("every PixelArtPalette input pixelmon sends is one the node declares (ComfyUI drops unknown ones)",
          sent <= pal_inputs, f"undeclared: {sorted(sent - pal_inputs)}")
    check("plain render: SDXL -> pixel LoRA -> KSampler from an empty latent; seed in the file name",
          g["3"]["inputs"]["model"] == ["15", 0] and g["3"]["inputs"]["latent_image"] == ["5", 0]
          and g["3"]["inputs"]["denoise"] == 1.0 and "_s5_sprite" in g["11"]["inputs"]["filename_prefix"],
          g["11"]["inputs"]["filename_prefix"])
    img = os.path.join(tmp, "ref.png")
    mask = os.path.join(tmp, "mask.png")
    if Image:
        Image.new("RGB", (64, 64), (200, 30, 30)).save(img)
        m = Image.new("L", (64, 64), 0)
        m.paste(255, (0, 0, 64, 40))
        m.save(mask)
    else:
        open(img, "wb").close()
    if Image:
        wide = os.path.join(tmp, "wide.png")
        Image.new("RGB", (320, 200)).save(wide)
        g = graph("a goblin", "--init", wide)
        g2 = graph("a goblin", "--init", wide, "--size", "64")
        check("--init without --size keeps the picture's shape (not squashed into a square)",
              (g["10"]["inputs"]["out_width"], g["10"]["inputs"]["out_height"]) == (128, 80)
              and (g2["10"]["inputs"]["out_width"], g2["10"]["inputs"]["out_height"]) == (64, 64))
    g = graph("a goblin", "--init", img, "--denoise", "0.45")
    check("--init: LoadImage -> ImageScale -> VAEEncode is the latent, at --denoise",
          g["3"]["inputs"]["latent_image"] == ["42", 0] and g["42"]["inputs"]["pixels"] == ["41", 0]
          and g["41"]["inputs"]["image"] == ["40", 0] and g["3"]["inputs"]["denoise"] == 0.45
          and g["40"]["inputs"]["image"].startswith("<upload:"))
    if Image:
        for mode, node in (("fill", "VAEEncodeForInpaint"), ("blend", "SetLatentNoiseMask")):
            g = graph("a hat", "--init", img, "--mask", mask, "--mask-mode", mode, "--no-inpaint-crop")
            check(f"--mask {mode}: the latent comes from {node} over the --init picture",
                  g["3"]["inputs"]["latent_image"] == ["48", 0] and g["48"]["class_type"] == node)
    steer = os.path.join(tmp, "steer")
    os.makedirs(steer)
    for i in range(3):
        shutil.copy(img, os.path.join(steer, f"r{i}.png"))
    g = graph("a goblin", "--steer", steer, "--fast")
    check("--steer: IPAdapter sits between the LoRAs and the sampler, all refs batched; --fast chains LCM after",
          g["3"]["inputs"]["model"] == ["22", 0] and g["22"]["inputs"]["model"] == ["16", 0]
          and g["16"]["inputs"]["model"] == ["15", 0] and len(by_class(g, "ImageBatch")) == 2
          and g["3"]["inputs"]["steps"] == 8)
    g = graph("a mech", "--depth", img, "--depth-raw", "--control", img)
    check("--depth after --control: both ControlNets condition the sampler, depth last",
          g["3"]["inputs"]["positive"] == ["d3", 0] and g["d3"]["inputs"]["positive"] == ["55", 0]
          and g["55"]["inputs"]["positive"] == ["6", 0] and g["d1"]["class_type"] == "LoadImage")
    g = graph("a castle", "--art")
    check("--art: no pixel LoRA, no palette node, saved as _art",
          not by_class(g, "PixelArtPalette") and "15" not in g and g["11"]["inputs"]["filename_prefix"].endswith("_art"))
    g = graph("a castle", "--raw")
    check("--raw: the VAE's picture is saved as is", g["11"]["inputs"]["images"] == ["8", 0]
          and g["11"]["inputs"]["filename_prefix"].endswith("_raw"))
    g = graph("stone wall", "--tile")
    check("--tile: circular VAE decode, SeamlessTile wraps the model last, a 3x3 preview is saved",
          g["8"]["class_type"] == "CircularVAEDecode" and g["3"]["inputs"]["model"] == ["70", 0]
          and g["72"]["inputs"]["images"] == ["71", 0])
    g = graph("a gem", "--post-sweep", "angle_grid=pixel,hex;dither=none,bayer4")
    pals = by_class(g, "PixelArtPalette")
    check("--post-sweep: one render, one palette step + save per combination",
          len(pals) == 4 and len(by_class(g, "KSampler")) == 1
          and {g[k]["inputs"]["dithering"] for k in pals} == {"none", "bayer4"})
    g = graph("exactly this", "--exact-prompt")
    check("--exact-prompt sends the prompt word for word", g["6"]["inputs"]["text"] == "exactly this"
          and g["7"]["inputs"]["text"] == "")

    # --- textures, sprite animation, contact sheets --------------------------------------------------------
    g = graph("worn red paint", "--surface", "--tile", "--out", "1024x256")
    check("--surface: juggernautXL, heun + karras, no painting boosters; a tiling strip painted ~1 MP in its shape, "
          "resized in finish (no server-side resize or 3x3)",
          g["4"]["inputs"]["ckpt_name"].startswith("juggernaut") and g["3"]["inputs"]["sampler_name"] == "heun"
          and g["3"]["inputs"]["scheduler"] == "karras" and "dramatic" not in g["6"]["inputs"]["text"]
          and (g["5"]["inputs"]["width"], g["5"]["inputs"]["height"]) == (2048, 512) and "17" not in g and "71" not in g,
          f"{g['4']['inputs']['ckpt_name']} {g['5']['inputs']}")
    g = graph("a castle", "--art", "--out", "512x1024")
    check("--art non-square is painted ~1 MP in its own shape (not the short side squeezed)",
          (g["5"]["inputs"]["width"], g["5"]["inputs"]["height"]) == (704, 1472), str(g["5"]["inputs"]))
    import numpy as np
    from PIL import Image
    import textures
    rng = np.random.default_rng(1)
    tex = Image.fromarray((rng.random((96, 128, 3)) * 255).astype(np.uint8)).resize((256, 192), Image.BICUBIC)
    tex = textures.tile_preview(tex, "both", 2, 4096).crop((64, 48, 320, 240))         # a picture that tiles
    small = np.asarray(textures.wrap_resize(tex, (100, 75), "both"), np.float32)
    seam = np.abs(small[:, 0] - small[:, -1]).mean() / max(1e-6, np.abs(small[:, 1:] - small[:, :-1]).mean())
    check("wrap_resize keeps a tiling picture's seam (edge difference like any neighbours')", seam < 1.6, f"ratio {seam:.2f}")
    lit = Image.fromarray(np.clip(np.linspace(40, 220, 256)[None, :, None].repeat(128, 0).repeat(3, 2), 0, 255).astype(np.uint8))
    fl = np.asarray(textures.flatten(lit, 1.0), np.float32)
    check("--flatten 1 takes out a light sweep", fl[:, 32].mean() / fl[:, -32].mean() > 0.8,
          f"{fl[:, 32].mean():.0f} vs {fl[:, -32].mean():.0f}")
    maps = textures.make_maps(tex, "both")
    nm = np.asarray(maps["normal"], np.float32)
    ball = Image.fromarray((np.clip(1 - np.hypot(*np.mgrid[-1:1:48j, -1:1:48j]) ** 2, 0, 1) * 255).astype(np.uint8))
    face = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    face.paste((200, 80, 60, 255), (8, 8, 40, 40))
    dm = textures.depth_maps(face, ball)
    dn = np.asarray(dm["normal"], np.int16)
    check("--maps-depth: a ball's left side faces left, its top up, and the see-through part stays flat",
          set(dm) == {"height", "normal", "rough", "ao"} and dn[24, 12, 0] < 110 and dn[24, 35, 0] > 145 and dn[12, 24, 1] > 145
          and tuple(dn[2, 2]) == (128, 128, 255), (dn[24, 12], dn[24, 35], dn[12, 24], dn[2, 2]))
    check("--maps: height / normal / rough / ao, the normal map mostly facing out (blue) and tiling",
          set(maps) == {"height", "normal", "rough", "ao"} and nm[..., 2].mean() > 200
          and np.abs(nm[:, 0] - nm[:, -1]).mean() < 2 * np.abs(nm[:, 1:] - nm[:, :-1]).mean() + 1)
    import poses
    k = poses.body({})
    vis = {y: poses.project(k, y, 0)[1] for y in (0, 90, 180)}
    check("poses: front shows both eyes, the right profile one eye and one ear, the back no face",
          vis[0][poses.REYE] and vis[0][poses.LEYE] and vis[90][poses.REYE] and not vis[90][poses.LEYE]
          and vis[90][poses.REAR] and not vis[90][poses.LEAR] and not vis[180][poses.NOSE] and not vis[180][poses.REYE])
    walk = [poses.body(q) for q in poses.move_poses("walk")]
    check("poses: every walk frame stands on the floor, and every move has its frames",
          all(abs(min(p[1] for p in f) - 0.03) < 1e-6 for f in walk)
          and all(len(poses.move_poses(m)) == poses.MOVES[m][0] for m in poses.MOVES))
    import sprites
    fr = [Image.new("RGBA", (8, 8), (0, 0, 0, 0)) for _ in range(2)]
    fr[0].putpixel((1, 1), (200, 10, 10, 255)); fr[1].putpixel((2, 2), (10, 10, 200, 255))
    locked = sprites.lock_palette(fr, np.array([[255, 0, 0], [0, 255, 0]]))
    check("sprites: frames lock to the reference's colours", locked[1].getpixel((2, 2))[:3] in ((255, 0, 0), (0, 255, 0)))
    base = os.path.join(tmp, "anim")
    sprites.save_anim(fr, base, 8, preview=2)
    check("sprites: a strip PNG, a GIF and a bigger preview GIF", Image.open(base + ".png").size == (16, 8)
          and Image.open(base + ".gif").n_frames == 2 and Image.open(base + "_x2.gif").size == (16, 16))
    gl = Image.new("RGB", (8, 8), (12, 12, 12))
    gl.putpixel((1, 1), (255, 140, 20)); gl.putpixel((2, 2), (110, 110, 110))
    g_fire = sprites.glow_alpha([gl])[0]; g_smoke = sprites.glow_alpha([gl], smoke=True)[0]
    g_hard = sprites.glow_alpha([gl], hard=True)[0]
    check("effects: black goes see-through, a flame stays, grey smoke stays only in smoke mode, pixel art is solid or gone",
          g_fire.getpixel((5, 5))[3] == 0 and g_fire.getpixel((1, 1))[3] == 255
          and g_smoke.getpixel((2, 2))[3] == 255 and g_fire.getpixel((2, 2))[3] < 200
          and {g_hard.getpixel((x, y))[3] for x in range(8) for y in range(8)} <= {0, 255})
    ex = []
    for r in (3, 1, 2, 2, 2, 2, 2, 2):
        e = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
        e.paste((255, 128, 0, 255), (0, 0, r * 2, r * 2))
        ex.append(e)
    eo = sprites.explosion_order(ex, 1)
    ar = [int((np.asarray(e)[..., 3] > 0).sum()) for e in eo]
    check("effects: an explosion grows to its peak, then burns away", ar[:4] == sorted(ar[:4]) and ar[5] > ar[6] > ar[7])
    import sheet as sheetmod
    sp = sheetmod.contact_sheet([base + ".png", base + ".png"], os.path.join(tmp, "s.png"), title="t")
    check("--sheet: a contact sheet of the run's pictures", sp and os.path.isfile(sp))

    # --- the render farm: breaker, requeue to another box, idle refeed, exit status -------------------------
    def farm(boxes, n, poll_fn, grace=None):
        jobs = [P.Job(i, "x", 100 + i, "none", None, argparse.Namespace(batch=None, batch_file=None)) for i in range(n)]
        calls, saved = [], {}
        for name, fn in (("server_up", lambda s: True), ("check_boxes", lambda boxes, jobs: list(boxes)),
                         ("submit", lambda g, s: (calls.append((s, g)), f"{s}|{g}|{len(calls)}")[1]),
                         ("poll", poll_fn), ("collect", lambda outs, d, s: ["f"]),
                         ("finish", lambda job, files, s: f"{s}:{job.seed}")):
            saved[name] = getattr(P, name)
            setattr(P, name, fn)
        saved_job_graph = P.Job.graph
        P.Job.graph = lambda self, server: self.seed
        old_pool, old_grace = P.POOL, P.POLL_GRACE
        P.POOL = boxes
        if grace is not None:
            P.POLL_GRACE = grace
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                made, lost = P.run_farm(argparse.Namespace(batch=None, batch_file=None), jobs)
        finally:
            for name, fn in saved.items():
                setattr(P, name, fn)
            P.Job.graph = saved_job_graph
            P.POOL, P.POLL_GRACE = old_pool, old_grace
        return made, lost, calls, out.getvalue()

    def poisoned(pid, srv):
        if srv == "bad":
            raise RuntimeError("KSampler (node 3): AttributeError: 'NoneType' object has no attribute 'model_size'")
        return {"11": {}}
    made, lost, calls, log = farm(["bad", "good"], 8, poisoned)
    check("farm: a box failing every job is dropped after 2; its jobs are made on the other box",
          len(made) == 8 and lost == 0 and all(m.startswith("good:") for m in made)
          and sum(1 for s, _ in calls if s == "bad") == 2 and "dropping bad" in log,
          f"made {len(made)}, lost {lost}, sent to bad {sum(1 for s, _ in calls if s == 'bad')}")

    gone = {"t": None}

    def vanishes(pid, srv):                  # 'flaky' answers once, then never again
        if srv == "flaky":
            if gone["t"] is None:
                gone["t"] = 1
                return None
            raise OSError("connection refused")
        return {"11": {}}
    made, lost, calls, log = farm(["flaky", "good"], 3, vanishes, grace=0)
    check("farm: a box that stops answering has its job requeued, and an idle box picks it up",
          len(made) == 3 and lost == 0 and "requeueing" in log, f"made {made}, lost {lost}")

    def always_fails(pid, srv):
        if pid.split("|")[1] == "100":
            raise RuntimeError("KSampler (node 3): ValueError: bad")
        return {"11": {}}
    made, lost, calls, log = farm(["a", "b"], 4, always_fails)
    check("farm: a job that fails on two boxes is given up and counted (the run exits non-zero)",
          len(made) == 3 and lost == 1 and len({s for s, g in calls if g == 100}) == 2,
          f"made {len(made)}, lost {lost}, seed-100 boxes {[s for s, g in calls if g == 100]}")

    # --- targets, wrapper ------------------------------------------------------------------------------
    check("server targets: alias, bare host gets :8188, port and URL kept; loopback is local",
          P.resolve_server("local") == P.SERVERS["local"].rstrip("/")
          and P.resolve_server("10.0.0.5") == "http://10.0.0.5:8188"
          and P.resolve_server("10.0.0.5:8190") == "http://10.0.0.5:8190"
          and P.is_local("http://127.0.0.1:8189") and not P.is_local("http://192.168.1.5:8188")
          and P.on_this_disk("http://127.0.0.1:8188") and not P.on_this_disk("http://127.0.0.1:8189"))
    py = sys.executable

    def local_urls(*args, env=None):
        r = subprocess.run([py, os.path.join(HERE, "pixelmon.py"), "--wrapper-local-url", *args],
                           capture_output=True, text=True, env=dict(os.environ, **(env or {})))
        return [x for x in r.stdout.split() if x.startswith("http") or x == "farm"]
    answers = {
        "x --server http://127.0.0.1:8189": local_urls("x", "--server", "http://127.0.0.1:8189"),
        "x --server=10.9.9.9": local_urls("x", "--server=10.9.9.9"),
        "x --server 10.9.9.9,127.0.0.1": local_urls("x", "--server", "10.9.9.9,127.0.0.1"),
        "--version": local_urls("--version"),
        "x --dry-run": local_urls("x", "--dry-run", "--server", "127.0.0.1"),
        "x --list-servers": local_urls("--list-servers", "--server", "127.0.0.1"),
        "-h": local_urls("-h", "--server", "127.0.0.1"),
    }
    want = {"x --server http://127.0.0.1:8189": ["http://127.0.0.1:8189"], "x --server=10.9.9.9": [],
            "x --server 10.9.9.9,127.0.0.1": ["http://127.0.0.1:8188", "farm"], "--version": [],
            "x --dry-run": [], "x --list-servers": [], "-h": []}
    check("the wrapper is told exactly which local ComfyUI a command needs (none for remote/help/--version/dry runs)",
          answers == want, f"{ {k: v for k, v in answers.items() if v != want[k]} }")
    if shutil.which("bash") and shutil.which("curl"):
        home = os.path.join(tmp, "home")
        os.makedirs(os.path.join(home, "ComfyUI", ".venv", "bin"))
        os.symlink(py, os.path.join(home, "ComfyUI", ".venv", "bin", "python"))
        os.symlink(os.path.join(HERE, "pixelmon.py"), os.path.join(home, "ComfyUI", "pixelmon.py"))
        stub = os.path.join(home, "launch-comfyui.sh")
        with open(stub, "w") as f:
            f.write('#!/usr/bin/env bash\necho "$*" >> "$HOME/launched"\nexit 3\n')
        os.chmod(stub, 0o755)
        launched = {}
        for args in (["x", "--server", "http://127.0.0.1:1"], ["x", "--server=10.255.255.1", "--dry-run"], ["--version"]):
            subprocess.run(["bash", os.path.join(HERE, "bin", "pixelmon"), *args], capture_output=True,
                           env=dict(os.environ, HOME=home, COMFYUI_DIR=os.path.join(home, "ComfyUI")), timeout=60)
            launched[" ".join(args)] = os.path.exists(os.path.join(home, "launched"))
        check("bin/pixelmon starts no ComfyUI for another local port, --server=HOST or --version",
              not any(launched.values()), str(launched))

    # --- provenance, sizes, lists ---------------------------------------------------------------------------
    if Image:
        from PIL import PngImagePlugin
        f = os.path.join(tmp, "s_sprite_00001_.png")
        meta = PngImagePlugin.PngInfo()
        meta.add_text("prompt", '{"3": {}}')
        im = Image.new("RGB", (5, 3))
        im.putpixel((1, 1), (255, 0, 0))
        im.save(f, pnginfo=meta)
        P.enlarge_output(argparse.Namespace(enlarge=3, raw=False), f)
        P.stamp_recipe(f, argparse.Namespace(), 7, "a goblin", "http://127.0.0.1:8188")
        out = Image.open(f)
        px = out.load()
        square = out.size == (15, 9) and all(px[x, y] == (255, 0, 0) for x in range(3, 6) for y in range(3, 6)) \
            and px[2, 3] != (255, 0, 0)
        rec = json.loads(out.text.get("pixelmon", "{}"))
        check("enlarging past 1024 keeps whole square pixels and the PNG's recipe (ComfyUI's + pixelmon's)",
              square and out.text.get("prompt") == '{"3": {}}' and rec.get("seed") == 7, f"{out.size} {list(out.text)}")
        pal16 = os.path.join(tmp, "pal.png")
        p16 = Image.new("RGB", (4, 4))
        for i in range(16):
            p16.putpixel((i % 4, i // 4), (i * 16, 255 - i * 16, 80))
        p16.save(pal16)
        from colors import picture_palette
        cols = picture_palette(pal16, cap=32, exact=32)
        check("--palette-from takes a pixel-art picture's exact colours", len(cols) == 16 and "#00ff50" in cols, cols[:3])

    rows = manifest.parse_manifest("# list\n[Foes]\nenemies/bat | a bat\nrat | geometric | 32x48 | a rat, red\n"
                                   "door | 64 | a door\na glowing potion\nansi-art/x | skip\n")
    check("--batch-file rows: key | prompt, style + size, size alone, bare prompts; other media skipped",
          [r["key"] for r in rows] == ["enemies/bat", "rat", "door", "a-glowing-potion"]
          and rows[1]["style"] == "geometric" and rows[1]["size"] == "32x48" and rows[1]["prompt"] == "a rat, red"
          and rows[2]["size"] == "64" and rows[0]["group"] == "Foes", str(rows[:2]))
    try:
        manifest.parse_manifest("a | x\na | y\n")
        dup = False
    except ValueError:
        dup = True
    check("a duplicate key in a sprite list is an error (two rows would write one file)", dup)
    sys.path.insert(0, os.path.join(HERE, "gui"))
    try:
        import sets as gui_sets
        sample = ("[A]\nenemies/bat | a bat\nrat | geometric | 32x48 | a rat\ndoor | 64 | a door\nplain words\n"
                  "pixel-art/x.png | y\nansi-art/z | q\ntown | hut | dark | 16x16 | a hut, small\n")
        bad_lists = ("/etc/x | y", "a/../b | y", "a | x\na | y", "# nothing\n")

        def both(t):
            out = []
            for parse in (manifest.parse_manifest, gui_sets.parse_manifest):
                try:
                    out.append(parse(t))
                except ValueError:
                    out.append("error")
            return out
        same = all(x == y for x, y in (both(t) for t in (sample,) + bad_lists))
        check("--batch-file and the GUI's Sets read a list the same way (manifest.py vs gui/sets.py)", same)
    except ImportError as e:
        check("--batch-file and the GUI's Sets read a list the same way (manifest.py vs gui/sets.py)", False, str(e))
    d = os.path.join(tmp, "made")
    os.makedirs(d)
    for s_ in (11, 12):
        open(os.path.join(d, f"bat_32x32_none_s{s_}_sprite_00001_.png"), "w").close()
    open(os.path.join(d, "bat_wing_32x32_none_s13_sprite_00001_.png"), "w").close()
    ns = argparse.Namespace(batch="bat", seed=-1, name=None)
    jobs = [P.Job(i, "bat", 200 + i, "none", d, ns) for i in range(4)]
    with contextlib.redirect_stdout(io.StringIO()):
        left = P.skip_made(ns, jobs)
        ns2 = argparse.Namespace(batch="bat", seed=11, name=None)
        left2 = P.skip_made(ns2, [P.Job(0, "bat", 11, "none", d, ns2), P.Job(1, "bat", 12, "none", d, ns2),
                                  P.Job(2, "bat", 14, "none", d, ns2)])
    check("--skip-existing: 2 of 4 takes made -> 2 to go (bat_wing isn't bat); a fixed seed with a file is skipped",
          len(left) == 2 and [j.seed for j in left2] == [14], f"{len(left)} left, seeds {[j.seed for j in left2]}")

    combos = P.parse_post_sweep("angle_grid=pixel,hex;dither=none,bayer4;dither_amount=0.5,1",
                                argparse.ArgumentParser())
    check("--post-sweep: dither 'none' is made once, not once per amount", len(combos) == 6,
          f"{len(combos)} combinations")

    # --- 🔍 --upscale: model names, the chain, the graph, sizes, alpha — against a fake render server --------------
    import upscale as U

    class Opt:
        def __init__(self, **kw):
            self.repair, self.upscale_model, self.upscale_to = None, None, None
            self.__dict__.update(kw)
    have = ["1x-DeJPG-realplksr-otf.safetensors", "4x-realesrgan-x4plus.pth", "4x-realesrgan-x4plus-anime-6b.pth",
            "2x-realesrgan-x2plus.pth"]
    check("--upscale-model names resolve without extension / case, and a clash isn't guessed",
          U.resolve("4x-RealESRGAN-x4plus", have) == "4x-realesrgan-x4plus.pth" and U.resolve("anime", have)
          == "4x-realesrgan-x4plus-anime-6b.pth" and U.resolve("realesrgan", have) is None
          and [U.name_scale(m) for m in have] == [1, 4, 4, 2] and U.name_scale("RealESRGAN_x4plus.pth") == 4)
    check("--upscale chain: the default enlarges, --repair goes first, --repair --upscale-to 1x only repairs",
          U.model_chain(Opt()) == [U.DEFAULT_UPSCALER]
          and U.model_chain(Opt(repair=U.DEFAULT_REPAIR)) == [U.DEFAULT_REPAIR, U.DEFAULT_UPSCALER]
          and U.model_chain(Opt(repair=U.DEFAULT_REPAIR, upscale_to="1x")) == [U.DEFAULT_REPAIR]
          and U.model_chain(Opt(upscale_model="a,b")) == ["a", "b"])
    ug = U.graph("pic.png", ["r.pth", "u.pth"], "pixelmon/upscale/pic")
    check("--upscale graph: LoadImage -> each model in order -> SaveImage",
          ug["11"]["inputs"]["image"] == ["1", 0] and ug["13"]["inputs"]["image"] == ["11", 0]
          and ug["9"]["inputs"]["images"] == ["13", 0] and ug["12"]["inputs"]["model_name"] == "u.pth")
    if Image is not None:
        sent, saved = [], dict((k, getattr(P, k)) for k in ("_upload_image", "submit", "wait", "fetch_image", "_object_info"))
        listed = [have]
        P._object_info = lambda server, cls: {"input": {"required": {"model_name": [listed[0], {}]}}}
        P._upload_image = lambda path, server, what="": (sent.append(Image.open(path).size), path)[1]
        P.submit = lambda g, server=None: g
        P.wait = lambda g, server=None, timeout=0, resubmit=None: {"9": {"images": [{"filename": g["1"]["inputs"]["image"]}]}}

        def fake_fetch(im, dest, server=None):     # the "model": nearest x(product of the chain's scales)
            k = 1
            for n in (ug_names[0]):
                k *= U.name_scale(n)
            src = Image.open(im["filename"]).convert("RGB")
            out = os.path.join(dest, "made.png")
            src.resize((src.width * k, src.height * k)).save(out)
            return out
        P.fetch_image = fake_fetch
        ud = os.path.join(tmp, "up")
        os.makedirs(ud)
        spr = Image.new("RGBA", (40, 30), (0, 0, 0, 0))
        spr.paste((200, 30, 30, 255), (10, 10, 30, 20))
        spr.save(os.path.join(ud, "sprite.png"))
        Image.new("RGB", (5000, 3000), (90, 90, 90)).save(os.path.join(ud, "scan.bmp"))
        # pixel art in web-safe colours, with 1-pixel lines, stripes and a checker, saved as a poor JPEG
        art = Image.new("RGB", (96, 64), (0, 0, 0))
        for box, col in (((4, 4, 34, 34), (255, 204, 51)), ((40, 4, 60, 16), (51, 153, 255)), ((64, 4, 92, 40), (204, 51, 153)),
                         ((4, 40, 40, 60), (102, 204, 0)), ((48, 44, 88, 60), (255, 255, 255))):
            art.paste(col, box)
        for x in range(10, 20):                      # a checker inside the yellow block
            for y in range(10, 20):
                if (x + y) % 2:
                    art.putpixel((x, y), (0, 0, 0))
        for y in range(16, 30, 2):                   # 1-pixel stripes across the magenta one
            art.paste((255, 255, 255), (64, y, 92, y + 1))
        art.paste((255, 255, 255), (44, 20, 45, 38))  # a 1-pixel line, and a 1-pixel gap in the white block
        art.paste((0, 0, 0), (68, 52, 69, 53))
        art.save(os.path.join(ud, "art.jpg"), quality=60)
        # a big picture that isn't pixel art (noise: nothing flat) - a wall of box art once ran the machine out of memory
        Image.effect_noise((1200, 900), 64).convert("RGB").save(os.path.join(ud, "photo.jpg"), quality=80)
        runs = {}
        try:
            for key, args, names, flag, models in (
                    ("x4", ["sprite.png"], ["4x-realesrgan-x4plus.pth"], "--upscale", have),
                    ("restore", ["scan.bmp", "--upscale-to", "1x"], ["4x-realesrgan-x4plus.pth"], "--upscale", have),
                    ("too big", ["scan.bmp"], ["4x-realesrgan-x4plus.pth"], "--upscale", have),
                    ("pixel", ["art.jpg", "--pixel-art"], [U.PIXEL_MODEL], "--fix-jpeg", have + [U.PIXEL_MODEL]),
                    ("pixel here", ["art.jpg", "--pixel-art", "--name", "here"], [], "--fix-jpeg", have),
                    ("not pixel", ["photo.jpg", "--pixel-art"], [U.PIXEL_MODEL], "--fix-jpeg", have + [U.PIXEL_MODEL])):
                ug_names, listed[0] = [names], models
                sent.clear()
                old = sys.argv
                sys.argv = ["pixelmon", flag, *[os.path.join(ud, x) if i == 0 else x for i, x in enumerate(args)],
                            "--no-open", "--output-to", ud, "--server", "http://127.0.0.1:1"]
                buf = io.StringIO()
                try:
                    with contextlib.redirect_stdout(buf):
                        P.main()
                    rc = 0
                except SystemExit as e:
                    rc = e.code
                finally:
                    sys.argv = old
                runs[key] = (rc, list(sent), buf.getvalue())
        finally:
            for k, v in saved.items():
                setattr(P, k, v)
        x4 = os.path.join(ud, "sprite_x4.png")
        ok4 = os.path.isfile(x4) and Image.open(x4).size == (160, 120) and Image.open(x4).mode == "RGBA" \
            and Image.open(x4).getpixel((2, 2))[3] == 0 and Image.open(x4).getpixel((80, 60))[3] == 255 \
            and "pixelmon" in Image.open(x4).text
        check("--upscale x4 keeps a sprite's see-through background and stamps the recipe", ok4, runs["x4"][2])
        rest = os.path.join(ud, "scan_restored.png")
        check("--upscale-to 1x on a big scan sends it in smaller (5000 -> 2048 for a 4x model), saves it full size",
              runs["restore"][1] == [(2048, 1229)] and os.path.isfile(rest) and Image.open(rest).size == (5000, 3000),
              str(runs["restore"][:2]))
        check("--upscale of a big scan with no --upscale-to is refused before it's sent (and exits non-zero)",
              runs["too big"][0] == 1 and runs["too big"][1] == [] and "--upscale-to" in runs["too big"][2], str(runs["too big"][:2]))

        def pixel_ok(path, least=0.98):              # same size, flat colours, almost every pixel the art's own
            if not os.path.isfile(path):
                return False, "not made"
            got = Image.open(path).convert("RGB")
            same = sum(p == q for p, q in zip(got.getdata(), art.getdata())) / (art.width * art.height)
            return got.size == art.size and len(got.getcolors(4096)) <= 8 and same >= least, \
                f"{got.size} {len(got.getcolors(4096))} colours, {same:.1%} exact"
        ok, why = pixel_ok(os.path.join(ud, "art_clean.png"))
        check("--fix-jpeg --pixel-art: through the pixel model at 2x and back, a JPEG of pixel art is its flat "
              "colours again at its own size (1-pixel lines, stripes and checker kept)",
              ok and runs["pixel"][1] == [art.size], f"{why} {runs['pixel'][:2]} {runs['pixel'][2][-300:]}")
        # a sprite drawn in 4x2 art pixels (Atari-style wide pixels) at an odd offset, like the hat man of a JPEG'd
        # sprite sheet that came back speckled: back on its grid, no specks
        import random
        import numpy as np
        from PIL import ImageFilter
        guy = ["...OOO....", "...PPP....", "...RRR....", ".PPPPPPPP.", ".RVMMVVVV.", "...LL.L...", "...LLLL...",
               "...LLL....", "..MMMMM...", ".MMMM.M...", ".MMMMMMV..", ".MMMM.MV..", "...MMMM...", ".MMMM.M...",
               ".MMMMMM...", ".MM..MM...", ".OP..OO...", ".OO..OO...", ".OOO.OOO..", "..OO.OOO..", ".........."]
        cols = {".": (0, 0, 0), "O": (255, 153, 102), "P": (255, 153, 153), "R": (204, 51, 102), "V": (153, 51, 153),
                "M": (204, 51, 204), "L": (255, 102, 255)}
        small = Image.new("RGB", (10, 21))
        small.putdata([cols[ch] for row in guy for ch in row])
        wide = Image.new("RGB", (60, 60), (0, 0, 0))
        wide.paste(small.resize((40, 42), Image.NEAREST), (9, 7))
        rnd = random.Random(7)                       # what the colour snap leaves: specks inside shapes, blended
        dirty = np.array(wide)                        # fringe pixels along edges, a few cells' rims off-colour
        for _ in range(60):
            y, x = rnd.randrange(60), rnd.randrange(60)
            dirty[y, x] = np.clip(dirty[y, x].astype(int) + rnd.choice([-51, 51]), 0, 255)
        edge = np.abs(np.diff(np.array(wide).astype(int), axis=1)).sum(-1) > 0
        for y, x in zip(*np.nonzero(edge)):
            if rnd.random() < 0.3:
                dirty[y, x + 1] = (dirty[y, x].astype(int) + dirty[y, x + 1]) // 2
        soft = np.array(wide.filter(ImageFilter.GaussianBlur(0.6))).astype(float)
        sharp = np.array(wide.resize((120, 120), Image.NEAREST).filter(ImageFilter.GaussianBlur(0.8))).astype(float)
        snapped, on, n = U.grid_snap(dirty, soft, sharp, 2)
        got = Image.fromarray(U.despeck(snapped).astype(np.uint8))
        exact = sum(p == q for p, q in zip(got.getdata(), wide.getdata())) / (wide.width * wide.height)
        from scipy import ndimage as ndi
        gk = U._key(np.asarray(got))
        specks = sum(int((np.bincount(ndi.label(gk == c)[0].ravel())[1:] <= 2).sum()) for c in np.unique(gk))
        check("--pixel-art puts a speckled sprite drawn in 4x2 art pixels back on its grid: exact, no specks",
              exact == 1 and specks == 0 and on == 1, f"{exact:.1%} exact, {specks} specks, {on} of {n} on a grid")
        # mostly black with a few sprites: the black alone makes a bundled palette "fit", but a colour it has nothing
        # near (this yellow) must stay, not vanish into black
        demo = np.zeros((100, 100, 3), np.int64)
        demo[10:30, 10:30] = (204, 51, 0)          # a WEB-SAFE red
        demo[50:60, 50:70] = (250, 186, 60)        # a yellow WEB-SAFE has nothing within FIT of
        pal, why = U.pixel_palette(demo, np.ones((100, 100), bool), U.known_palettes(P))
        check("--pixel-art keeps a colour the fitted palette has nothing near (a yellow key on a black sheet)",
              np.abs(np.asarray(pal) - (250, 186, 60)).max(1).min() <= 8, f"{why}: {np.asarray(pal).astype(int).tolist()}")
        np_ = runs["not pixel"]
        check("--pixel-art refuses a big picture that isn't pixel art before sending it, and says what to use",
              np_[0] == 1 and np_[1] == [] and "doesn't look like pixel art" in np_[2] and "JPEG-to-JPEG-CLEAN-LARGE" in np_[2],
              f"{np_[:2]} {np_[2][-300:]}")
        ok, why = pixel_ok(os.path.join(ud, "here_clean.png"), 0.97)   # rounder: 1-px stripes on colour smear most
        check("--pixel-art with no pixel model on the server cleans it here alone (nothing sent)",
              ok and runs["pixel here"][1] == [] and "cleaning without it" in runs["pixel here"][2],
              f"{why} {runs['pixel here'][2][-300:]}")

    # --engine klein: its own graph, no SDXL parts, and the SDXL-only options refused instead of ignored
    g = graph("a knight", "--engine", "klein", "--out", "320x200", "--seed", "7", "--cutout")
    px = g["10"]["inputs"]
    used = {v["class_type"] for v in g.values()}
    check("--engine klein: FLUX.2 loaders + its LoRA, no SDXL checkpoint / KSampler / negative; painted at the canvas's shape",
          {"UNETLoader", "Flux2Scheduler", "LoraLoaderModelOnly", "RemoveBackground"} <= used
          and not used & {"CheckpointLoaderSimple", "KSampler", "LoraLoader"} and len(by_class(g, "CLIPTextEncode")) == 1
          and (g["5"]["inputs"]["width"], g["5"]["inputs"]["height"]) == (1280, 800)
          and g["15"]["inputs"]["lora_name"] == P.KLEIN["lora"] and "PXART4" not in g["6"]["inputs"]["text"], sorted(used))
    check("--engine klein: cells grid, no despeckle, its own 32 colours - but none of that with a --palette given",
          (px["smooth"], px["despeckle"], px.get("auto_colors")) == ("cells", 0, 32)
          and "auto_colors" not in graph("a knight", "--engine", "klein", "--palette", "EGA")["10"]["inputs"], px)
    sd = graph("a knight")["10"]["inputs"]
    check("SDXL's defaults stay: mode, despeckle 2, every colour, nothing an older palette node doesn't know",
          (sd["smooth"], sd["despeckle"]) == ("mode", 2) and "auto_colors" not in sd, sd)
    k0 = graph("a knight", "--engine", "klein", "--thin-lines", "0")["10"]["inputs"]
    kp = graph("a knight", "--engine", "klein", "--keep-painting")
    check("klein thins its near-black outlines by default (--thin-lines 0 turns it off); SDXL doesn't",
          (px["thin_lines"], px.get("thin_dark")) == (3, 40) and k0["thin_lines"] == 0 and "thin_dark" not in k0
          and sd["thin_lines"] == 0 and "thin_dark" not in sd and {"thin_lines", "thin_dark"} <= pal_inputs, (px, k0))
    check("--keep-painting saves the model's own picture next to the pixel art",
          any(v["class_type"] == "SaveImage" and v["inputs"]["images"] == ["8", 0] and "_painting" in v["inputs"]["filename_prefix"]
              for v in kp.values()) and "_sprite" in kp["11"]["inputs"]["filename_prefix"], sorted(kp))
    sys.path.insert(0, os.path.join(HERE, "custom_nodes", "pixelart_palette"))
    import thin_lines as TL
    pic = np.full((24, 24, 3), 150, np.uint8)
    pic[4:6, 2:22] = (10, 10, 10)                    # a 2 px stroke in two near-blacks
    pic[5, 2:22] = (25, 20, 30)
    pic[12:14, 2:22] = (10, 10, 10)                  # an eyelid, 2 px …
    pic[14:16, 10:12] = (10, 10, 10)                 # … with a pupil under it, on the white of the eye
    pic[14:17, 4:10] = pic[14:17, 12:18] = pic[16, 10:12] = (235, 235, 235)
    thin = np.asarray(TL.thin_lines(Image.fromarray(pic), 3, dark_max=40, keep_by_light=200)).astype(int)
    dark = thin.sum(2) < 120
    old = np.asarray(TL.thin_lines(Image.fromarray(pic), 3)).astype(int)
    check("1-px outlines (near-black mode): a 2-shade stroke becomes 1 px, a pupil on white stays; darkest-colour mode untouched",
          dark[3:7, 6:18].sum(0).max() == 1 and dark[14:16, 10:12].all()
          and (old[5, 2:22] == (25, 20, 30)).all(), dark[3:7, 6:18].sum(0))
    side = np.zeros((24, 24), bool)
    side[:, :12] = True                               # a cut-out: only the left half is the sprite
    pic2 = np.full((24, 24, 3), 150, np.uint8)
    pic2[:, 9:12] = (5, 5, 5)                         # its 3 px outline along the edge
    e = np.asarray(TL.thin_lines(Image.fromarray(pic2), 3, dark_max=40, inside=side)).astype(int)
    check("1-px outlines keep a cut-out's silhouette outline, and borrow nothing from outside it",
          (e[:, 11].sum(1) < 120).all() and not (e[:, :12] == (150, 150, 150)).all(2)[:, 11].any(), e[12, 8:13].tolist())
    said = []
    for extra in (["--tile"], ["--fast"], ["--steer", tmp], ["--effect", "fire"], ["--mesh", "x.png"]):
        err, argv = io.StringIO(), sys.argv
        sys.argv = ["pixelmon", "a knight", "--engine", "klein", *extra, "--dry-run"]
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                P.main()
            said.append(False)
        except SystemExit:
            why_ = err.getvalue().split("error:")[-1]                # past the usage text, which lists every flag
            said.append(extra[0] in why_ and "--engine sdxl" in why_)
        finally:
            sys.argv = argv
    check("--engine klein refuses what only SDXL can do, naming it", all(said), said)
    # --moves with klein: the render itself faked (a figure on grey), everything round it real
    import poses
    import sprites
    import numpy as np
    from PIL import ImageDraw, ImageOps
    calls = []

    def fake(a, tmp_, tag, prompt, seed, refs, size):
        calls.append((tag, seed, len(refs), prompt))
        im, m = Image.new("RGB", size, (128, 128, 128)), Image.new("L", size, 0)
        w, h = size
        for d, c in ((ImageDraw.Draw(im), (200, 40, 40)), (ImageDraw.Draw(m), 255)):
            d.rectangle((w * .42, h * .25, w * .58, h * .93), fill=c)
            d.rectangle((w * .58, h * .4, w * .7, h * .45), fill=c)         # an arm, to the right
        return im, m
    real, argv, sprites.klein_paint = sprites.klein_paint, sys.argv, fake
    out = os.path.join(tmp, "kleinmoves")
    sys.argv = ["pixelmon", "a knight", "--engine", "klein", "--moves", "walk,idle", "--directions", "8", "--size", "32", "--name", "k",
                "--seed", "5", "--no-open", "--output-to", out, "--create-dirs"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            P.main()
    finally:
        sys.argv, sprites.klein_paint = argv, real
    strip = lambda d: Image.open(os.path.join(out, f"k_walk_{d}.png")).convert("RGBA")
    check("--moves with klein: 5 sides painted and 3 flipped, idle made from the standing picture (5 + 5 x 6 renders)",
          len(calls) == 35 and len([f for f in os.listdir(out) if f.endswith(".png")]) == 1 + 1 + 8 * 2, len(calls))
    check("--moves with klein: frames look at the pose, then the character, and never reuse the character's seed",
          calls[0][1:3] == (5, 1) and all(s != 5 and n == 2 for _, s, n, _ in calls[1:])
          and "Image 1 is a pose skeleton" in calls[-1][3], calls[:2])
    e0, w0 = strip("e").crop((0, 0, 32, 32)), strip("w").crop((0, 0, 32, 32))
    check("--moves with klein: facing left is facing right flipped, frame by frame",
          strip("w").size == (192, 32) and ImageOps.mirror(e0).tobytes() == w0.tobytes() and e0.tobytes() != w0.tobytes())
    # --redo: one frame painted again, the rest and the mirror image kept, undone
    def cli(*args):
        real_, argv_, sprites.klein_paint = sprites.klein_paint, sys.argv, fake
        sys.argv = ["pixelmon", *args, "--no-open"]
        buf_ = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf_), contextlib.redirect_stderr(buf_):
                P.main()
        except SystemExit:
            pass
        finally:
            sys.argv, sprites.klein_paint = argv_, real_
        return buf_.getvalue()
    wide = []

    def fake(a, tmp_, tag, prompt, seed, refs, size, old=fake):        # (a fatter figure, to tell a new frame by)
        im, m = old(a, tmp_, tag, prompt, seed, refs, size)
        wide.append(tag)
        for d, c in ((ImageDraw.Draw(im), (200, 40, 40)), (ImageDraw.Draw(m), 255)):
            d.rectangle((size[0] * .36, size[1] * .25, size[0] * .58, size[1] * .6), fill=c)
        return im, m
    was_e, was_w = strip("e"), strip("w")
    cli("--redo", os.path.join(out, "k_walk_w.png") + ":3")
    now_e, now_w = strip("e"), strip("w")
    diff = [i for i in range(6) if was_e.crop((i * 32, 0, i * 32 + 32, 32)).tobytes() != now_e.crop((i * 32, 0, i * 32 + 32, 32)).tobytes()]
    check("--redo: only that frame is new, and the direction facing left follows",
          diff == [2] and len(wide) == 1 and all(ImageOps.mirror(now_e.crop((i * 32, 0, i * 32 + 32, 32))).tobytes()
                                                 == now_w.crop((i * 32, 0, i * 32 + 32, 32)).tobytes() for i in range(6)), (diff, wide))
    cli("--redo", os.path.join(out, "k_walk_e.png") + ":undo")
    check("--redo STRIP:undo puts both strips back", strip("e").tobytes() == was_e.tobytes() and strip("w").tobytes() == was_w.tobytes())
    said = [cli("--redo", os.path.join(out, x)) for x in ("k_walk_e.png:9", "k_idle_e.png:1", "k_walk_e.png")]
    check("--redo says why it can't", "frames 1 to 6" in said[0] and "no recipe" in said[1] and "needs the strip" in said[2], said)
    # --portrait: painted once, then only the pixels that change
    import portrait

    def fake(a, tmp_, tag, prompt, seed, refs, size):
        calls.append((tag, seed, len(refs), prompt))
        w, h = size
        im, m = Image.new("RGB", size, (250, 120, 0)), Image.new("L", size, 0)
        for d, c in ((ImageDraw.Draw(im), (200, 120, 90)), (ImageDraw.Draw(m), 255)):
            d.rectangle((w * .3, h * .2, w * .7, h), fill=c)
        ImageDraw.Draw(im).rectangle((w * .4, h * .35, w * .6, h * .42), fill=(90, 40, 20) if "closed" in prompt else (255, 255, 255))
        if refs:                                     # klein's copy comes back a little lighter all over
            im = im.point(lambda v: min(255, int(v * .95 + 12)))
        return im, m
    calls.clear()
    out = os.path.join(tmp, "portraits")
    cli("a raider", "--portrait", "wasteland", "--animate", "blink,breathe", "--seed", "4", "--name", "r", "--output-to", out, "--create-dirs")
    still = np.asarray(Image.open(os.path.join(out, "r_s4.png")).convert("RGB"))
    frames = np.asarray(Image.open(os.path.join(out, "r_s4_blink-breathe_frames.png")).convert("RGB"))
    ega = {tuple(int(h.lstrip("#")[k:k + 2], 16) for k in (0, 2, 4)) for h in P._pal.ALL_PALETTES["EGA"]}
    moved_ = np.nonzero((frames[:, 96:192] != still).any(2))
    check("--portrait wasteland: 96x84 in EGA, one render and one per blink, only the eyes differ",
          still.shape == (84, 96, 3) and {tuple(c) for c in frames.reshape(-1, 3).tolist()} <= ega and len(calls) == 2
          and calls[1][2] == 1 and len(moved_[0]) and moved_[0].min() >= 27 and moved_[0].max() <= 36, (still.shape, len(calls)))
    calls.clear()
    cli("--animate-from", os.path.join(out, "r_s4.png"), "--animate", "blink", "--seed", "9", "--name", "again", "--output-to", out)
    again = np.asarray(Image.open(os.path.join(out, "again_s9_blink_frames.png")).convert("RGB"))
    check("--animate-from: no new portrait, its own pixels kept", len(calls) == 1 and (again[:, :96] == still).all(), len(calls))
    # --layers: what went away is the layer; stacked again they are the picture
    import layers

    def fake(a, tmp_, tag, prompt, seed, refs, size):
        calls.append((tag, seed, len(refs), prompt))
        w, h = size
        im, m = Image.new("RGB", size, (60, 120, 200)), Image.new("L", size, 0)
        if "Remove the house" not in prompt:
            ImageDraw.Draw(im).rectangle((w * .1, h * .3, w * .6, h * .9), fill=(150, 90, 40))
        if "Remove" not in prompt:
            ImageDraw.Draw(im).rectangle((w * .4, h * .5, w * .55, h * .95), fill=(220, 30, 30))
            ImageDraw.Draw(m).rectangle((w * .4, h * .5, w * .55, h * .95), fill=255)
        return im, m
    calls.clear()
    out = os.path.join(tmp, "layers")
    said = cli("a knight at a house", "--layers", "the knight, the house", "--layers-format", "draw,ora", "--size", "64x48", "--seed", "3",
               "--name", "y", "--output-to", out, "--create-dirs")
    png = lambda n: Image.open(os.path.join(out, n)).convert("RGBA")
    parts = ["y_s3_0-background.png", "y_s3_1-house.png", "y_s3_2-knight.png"]
    ok_ = all(os.path.isfile(os.path.join(out, n)) for n in parts)
    stack = layers.flat([{"img": png(n)} for n in parts]) if ok_ else None
    check("--layers: a layer per thing, back to front, and together they are the picture to the pixel",
          ok_ and stack.tobytes() == png("y_s3.png").convert("RGB").tobytes() and len(calls) == 3
          and "The house and everything else stay" in calls[1][3]
          and png(parts[1]).getpixel((30, 30))[3] == 255 and png(parts[0]).getpixel((20, 24))[2] > 150, said[-400:])
    sys.path.insert(0, os.path.join(HERE, "gui"))
    import layered
    with open(os.path.join(out, "y_s3.draw"), "rb") as fh:
        got = layered._read_draw(fh.read())[1]
    check("--layers: DRAW's file holds them by name", [l.name for l in sorted(got, key=lambda l: l.z)] == ["background", "house", "knight"],
          [l.name for l in got])
    check("--layers: short names for DRAW's 16 letters", [layers.layer_name(x) for x in ("the stone gate and wall", "a dragon", layers.MAIN)]
          == ["stone gate", "dragon", "figure"])
    import server as gui
    form = {"prompt": "a knight at a gate", "engine": "klein", "out": "320x200", "palette": "none", "n": 2,
            "layers": {"things": "the knight; the gate", "formats": ["draw"]}}
    argv = gui.build_argv(form)
    try:
        gui.build_argv({**form, "art": True})
        refused = False
    except ValueError:
        refused = True
    tl = lambda **kw: gui.build_argv({"prompt": "x", "engine": "klein", "palette": "none", **kw})
    a_auto, a_off, a_keep = tl(thin_lines="0"), tl(thin_lines="off"), tl(thin_lines="3", keep_painting=True)
    check("GUI form: 1-px outlines auto leaves pixelmon's default, off sends 0; keep the painting",
          "--thin-lines" not in a_auto and a_off[a_off.index("--thin-lines") + 1] == "0"
          and a_keep[a_keep.index("--thin-lines") + 1] == "3" and "--keep-painting" in a_keep
          and "--keep-painting" not in tl(raw=True, keep_painting=True), (a_auto, a_off))
    deep = gui.build_argv({"prompt": "x", "engine": "klein", "palette": "none", "adv": {"maps_depth": True}})
    check("GUI form: layers with a new picture, and maps from depth", "--layers-from" not in argv and refused
          and argv[argv.index("--layers") + 1] == "the knight, the gate" and gui.layers_total(form) == 10
          and "--maps" in deep and "--maps-depth" in deep, argv)
    import make_game_presets as gp
    kp = [s for s in gp.specs() if s[0] == "KLEIN"]
    kv = {s[1]: gui.build_argv(dict(s[6], seed=1)) for s in kp}
    check("KLEIN presets: every one makes a klein command, without the form's SDXL LoRA",
          len(kp) >= 30 and all(("--engine" in v and v[v.index("--engine") + 1] == "klein") for v in kv.values())
          and not any("--lora" in v for v in kv.values()) and "--layers" in kv["LAYERS-PARALLAX"]
          and "--maps-depth" in kv["MAPS-SPRITE"] and "--moves" in kv["MOVES-KNIGHT"], len(kp))
    t = portrait.timeline([portrait.GESTURES["blink"][1], portrait.GESTURES["smoke"][1]])
    shown = {s[1] for s, _ in t}
    check("portraits: gestures share one loop, each on its own clock",
          5000 < sum(ms for _, ms in t) < 9000 and shown == {0, 1, 2, None} and {s[0] for s, _ in t} == {0, None}, len(t))
    g = portrait.gestures("blink, smoke; the candle flickers")
    check("portraits: known gestures by comma, your own words after a ;",
          [x[0] for x in g] == ["blink", "smoke", "the-candle-flickers"] and g[2][1][0] == "the candle flickers", [x[0] for x in g])
    dot = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ImageDraw.Draw(dot).rectangle((10, 6, 20, 30), fill=(200, 40, 40, 255))
    idle = [np.asarray(f)[..., 3] > 0 for f in sprites.idle_frames(dot, 4)]
    check("idle: the top sinks a pixel and comes back, the feet stay",
          [int(np.nonzero(f.any(1))[0][0]) for f in idle][0::2] == [6, 7] and all(f[30].any() for f in idle))
    sk = poses.sheet([(poses.body({}), 90, 0)], 1, 256, 256)
    fall = [(poses.body(q), 90, 0) for q in poses.move_poses("death")]
    check("poses: a fall is moved sideways as one, a walk isn't",
          poses.sideways(fall, 128, 90) > 0.1 and poses.sideways([(k, 90, 0) for k in walk], 128, 90) == 0)
    lying = [sprites.alone((poses.body(q), 90, 0), 128, 128, 0.7, 0.06)[0].convert("L").getbbox() for q in sprites.KLEIN_POSES["death"]]
    check("klein's fall: every skeleton whole inside its picture, and a moved sprite never leaves its frame",
          all(b[0] > 2 and b[2] < 126 for b in lying) and sprites.moved(dot, 30).getbbox()[2] == 32
          and sprites.moved(dot, -3).getbbox()[0] == 7, lying)
    short = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ImageDraw.Draw(short).rectangle((10, 6, 20, 24), fill=(200, 40, 40, 255))
    check("feet off the floor are caught", sprites.off_floor(short, sk) and not sprites.off_floor(dot, sk))
    leg = dot.copy()
    ImageDraw.Draw(leg).rectangle((0, 25, 5, 30), fill=(200, 40, 40, 255))
    check("a third leg is caught, the same figure without it isn't",
          sprites.stray_limb(leg, sk, dot, sk) and not sprites.stray_limb(dot, sk, dot, sk))
    check("a server without klein's models is told to run download-models.sh --klein",
          P._model_groups().get(P.KLEIN["base"]) == "--klein" and P._model_groups().get(P.KLEIN["vae"]) == "--klein")
    if Image is not None:
        import random
        import numpy as np
        sys.path.insert(0, os.path.join(HERE, "custom_nodes", "pixelart_palette"))
        import cells
        # a 40x40 drawing whose blocks drift: widths 5..7 px, like klein paints them
        rnd, cols = random.Random(3), [(20, 20, 30), (200, 40, 40), (240, 220, 180), (40, 90, 200)]
        art = np.array([[cols[rnd.randrange(4)] for _ in range(40)] for _ in range(40)], np.uint8)
        wx, wy = ([rnd.choice((5, 6, 6, 7)) for _ in range(40)] for _ in range(2))
        big = Image.fromarray(np.repeat(np.repeat(art, wy, 0), wx, 1))
        got = np.asarray(cells.cells(big, 40, 40))
        plain = np.asarray(big.resize((40, 40), Image.NEAREST))
        hit = lambda x: float((x == art).all(2).mean())
        check("cells: a drawing whose pixels drift comes back exact (a plain resize doesn't), with no new colours",
              hit(got) > 0.995 and hit(got) > hit(plain) and {tuple(c) for c in got.reshape(-1, 3).tolist()} <= set(cols),
              f"cells {hit(got):.3f}, resize {hit(plain):.3f}")
        # the same drawing as a subject on grey: its mask rides the same grid, and no grey is left in the cut-out
        inside = np.zeros((40, 40), bool)
        inside[8:33, 5:30] = True
        on_grey = np.where(inside[..., None], art, 150).astype(np.uint8)
        up = lambda x: Image.fromarray(np.repeat(np.repeat(x, wy, 0), wx, 1))
        pic, msk = cells.cells(up(on_grey), 40, 40, mask=up((inside * 255).astype(np.uint8)))
        pic, msk = np.asarray(pic), np.asarray(msk) > 0
        check("cells + --cutout: the mask lands on the same moved grid, with no backdrop colour inside it",
              (msk == inside).all() and not (pic[msk] == 150).all(1).any(), int((msk != inside).sum()))
        g = graph("a knight", "--engine", "klein", "--cutout")
        check("--engine klein --cutout saves the mask the palette node moved, SDXL's stays full size",
              g["c4"]["inputs"]["images"] == ["10", 2] and g["10"]["inputs"]["cut_mask"] == ["c3", 0]
              and graph("a knight", "--cutout")["c4"]["inputs"]["images"] == ["c3", 0])
        spot = np.zeros((64, 64, 3), np.uint8)
        spot[..., 2] = np.linspace(40, 200, 64).astype(np.uint8)        # a big blue gradient ...
        spot[30:32, 30:32] = (255, 210, 0)                              # ... and a 4-pixel yellow glint
        pal = cells.auto_palette(Image.fromarray(spot), 8, lambda c: np.asarray(c, float) / 255)
        check("auto palette: N colours at most, and a tiny accent keeps its own",
              2 <= len(pal) <= 8 and any(r > 200 and b < 40 for r, _, b in pal), pal)

    # every flag is in the help (a hidden flag is a flag nobody finds)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        P.print_help()
    cap = {}

    def grab(self, *a_, **k):
        cap["p"] = self
        raise SystemExit
    orig = argparse.ArgumentParser.parse_args
    argparse.ArgumentParser.parse_args = grab
    try:
        sys.argv = ["pixelmon"]
        P.main()
    except SystemExit:
        pass
    finally:
        argparse.ArgumentParser.parse_args = orig
    hidden = [o for act in cap["p"]._actions if act.help != argparse.SUPPRESS for o in act.option_strings
              if not re.search(re.escape(o) + r"(?![\w-])", buf.getvalue())]
    check("--help mentions every flag", not hidden, f"missing: {hidden}")

    shutil.rmtree(tmp, ignore_errors=True)
    bad = [r for r in RESULTS if not r[1]]
    for name, ok, detail in RESULTS:
        if a.verbose or not ok:
            print(f"{'✓' if ok else '✗'} {name}" + (f"\n    {detail}" if detail and (a.verbose or not ok) else ""))
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
