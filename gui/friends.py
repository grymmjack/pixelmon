#!/usr/bin/env python3
"""pixelmon-friends: a small password-protected page where friends can render with your pixelmon.

It is NOT the full GUI. Friends can only log in, queue a render from a few fixed choices, and see their own
pictures. You curate: each request waits on your desk until you click Draw, and the friend sees the picture only
after you click Send. Both pages listen on 127.0.0.1 only. To share, tunnel the friends' port (8199), NEVER the
desk's (8198): the desk has no password.

  pixelmon-friends                         start (friends: http://127.0.0.1:8199, your desk: http://127.0.0.1:8198)
  pixelmon-friends --auto                  no curating: draw and show everything straight away
  pixelmon-friends --server NAME           render on this server (default: rtx)
  tailscale funnel --bg 8199               share it: prints the https link to give friends
  tailscale funnel --https=443 off         stop sharing
  pixelmon-friends --new-password          type a new password; everyone is signed out at once
  pixelmon-friends --new-password --random make one up and print it
"""
import argparse, collections, getpass, glob, hashlib, hmac, http.server, json, os, re, secrets, signal
import struct, subprocess, sys, threading, time

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO)
PIXELMON = os.path.join(REPO, "bin", "pixelmon")
PAGE, DESK = (open(os.path.join(REPO, "gui", f), "rb").read() for f in ("friends.html", "friends-desk.html"))
# read once: a page edited while this runs must not get ahead of the server behind it
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "pixelmon")
PWFILE, KEYFILE = os.path.join(CONF, "friends-password"), os.path.join(CONF, "friends-key")
OUT = os.environ.get("PIXELMON_FRIENDS_DIR") or os.path.expanduser("~/pixelmon-friends")

PIXEL_SHAPES = {     # key: (label, --out, words added to the prompt, flags)
    "tiny": ("Tiny sprite, 32 × 32", "32x32", "", []),
    "sprite": ("Small sprite, 64 × 64", "64x64", "", []),
    "bigsprite": ("Big sprite, 128 × 128", "128x128", "", []),
    "hugesprite": ("Huge sprite, 256 × 256", "256x256", "", []),
    "portrait": ("Portrait, 128 × 128", "128x128", ", head and shoulders portrait", ["--no-sprite-suffix"]),
    "scene": ("Scene, 320 × 200", "320x200", "", ["--no-sprite-suffix"]),
    "widescene": ("Wide scene, 480 × 270", "480x270", "", ["--no-sprite-suffix"]),
    "bigscene": ("Big wide scene, 640 × 360", "640x360", "", ["--no-sprite-suffix"])}
ART_SHAPES = {
    "4k": ("4K wide, 3840 × 2160", "3840x2160", "", []),
    "1440p": ("Wide, 2560 × 1440", "2560x1440", "", []),
    "1080p": ("Wide, 1920 × 1080", "1920x1080", "", []),
    "ultrawide": ("Extra wide, 3440 × 1440", "3440x1440", "", []),
    "4ktall": ("4K tall, 2160 × 3840", "2160x3840", "", []),
    "phone": ("Phone wallpaper, 1080 × 1920", "1080x1920", "", []),
    "poster": ("Poster, 1536 × 2048", "1536x2048", "", []),
    "square": ("Square, 1024 × 1024", "1024x1024", "", []),
    "bigsquare": ("Big square, 2048 × 2048", "2048x2048", "", [])}
SHAPES = {"art": ART_SHAPES, "pixel": PIXEL_SHAPES}
STYLES = {      # names from styles.json; "" = none
    "art": {"": "No set style", "mignola": "Mignola: heavy blacks, stark light", "bourassa": "Bourassa: gothic gouache and ink",
            "painterly": "Painterly: a blend of those two", "painterlyscene": "Painterly place, nobody in it",
            "dark": "Dark and gritty", "horror": "Horror", "geometric": "Sharp and angular", "cute": "Cute"},
    "pixel": {"": "No set style", "clean": "Clean and modern", "detailed": "Detailed", "minimal": "Minimal", "8bit": "8-bit",
              "16bit": "16-bit", "gameboy": "Game Boy", "ega": "EGA", "dosrpg": "DOS role-playing game",
              "outline": "Bold outline", "geometric": "Sharp and angular", "cute": "Cute", "dark": "Dark and gritty",
              "horror": "Horror", "mignola": "Mignola", "painterly": "Painterly", "hyperlight": "Hyper Light Drifter",
              "deadcells": "Dead Cells", "blasphemous": "Blasphemous", "owlboy": "Owlboy", "stardew": "Stardew Valley",
              "darkest": "Darkest Dungeon", "undertale": "Undertale", "mario": "Super Mario", "zelda": "Zelda",
              "hollowknight": "Hollow Knight", "metroid": "Super Metroid", "finalfantasy": "Final Fantasy VI",
              "pokemon": "Pokemon"}}
FRAMES = {"": "Let it decide", "solo": "One subject, plain background", "scene": "Whole scene", "portrait": "Head and shoulders"}
ENGINES = {"sdxl": "SDXL: phrases, weights, negatives", "klein": "Klein: write a sentence"}
STRENGTHS = {"0.3": "A hint", "0.6": "Medium", "0.8": "Strong", "1": "Only these colors"}
DITHERS = {"none": "None", "bayer4": "Checker pattern", "floyd-steinberg": "Scattered dots"}
CFGS = {"4.5": "Loosely", "7": "Normal", "10": "Strictly"}
TAKES = {"1": "1", "2": "2", "3": "3", "4": "4"}
FIELDS = ("prompt", "negative", "kind", "shape", "style", "frame", "palette", "strength", "dither", "engine", "cfg", "takes", "seed")
# The recipe behind the painted looks: Juggernaut XL, with these kept out unless "no set style" is picked
ART_BASE = ["--base", "juggernautXL_v9.safetensors", "--sampler", "dpmpp_2m_sde_gpu", "--scheduler", "karras"]
ART_STYLED_NEGATIVE = ("(3d render, realistic, photograph:1.3), (blurry:1.2), smooth gradient, (antialiased:1.1), "
                       "jpeg artifacts, (text, watermark, signature:1.3)")
MAX_QUEUE, MAX_MINE, MAX_DAY, RENDER_SECS = 40, 3, 300, 240      # MAX_DAY counts pictures; seconds are per picture
OPEN = ("asked", "waiting", "drawing", "review")     # not finished yet, from the friend's side
BLOCKED = re.compile(r"\b(nsfw|nudes?|naked|nudity|topless|porn\w*|hentai|sex|sexual\w*|sexy|erotic\w*|genitals?|"
                     r"nipples?|breasts?|penis|vagina|fetish|lingerie|undress\w*|loli\w*|shota\w*)\b", re.I)


def write_private(path, text):
    os.makedirs(CONF, mode=0o700, exist_ok=True)
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text + "\n")
    os.replace(tmp, path)


def read_private(path):
    with open(path) as f:
        return f.read().strip()


def sign(sid):
    """Signed with the password too, read fresh each time: a new password ends every session without a restart."""
    key = (read_private(KEYFILE) + "\0" + read_private(PWFILE)).encode()
    return hmac.new(key, sid.encode(), hashlib.sha256).hexdigest()


def strip_png(data):
    """Drop PNG text chunks: they hold the whole recipe, with the render server's address."""
    out, i = [data[:8]], 8
    while i + 12 <= len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]
        if data[i + 4:i + 8] not in (b"tEXt", b"zTXt", b"iTXt", b"eXIf"):
            out.append(data[i:i + 12 + n])
        i += 12 + n
    return b"".join(out)


LOCK = threading.Condition()
JOBS, WAITING = {}, collections.deque()
STARTED, FAILS, ALLFAILS = collections.deque(), {}, collections.deque()
SERVER, AUTO, FRIENDS_PORT = "rtx", False, 8199


def save(j):
    path = os.path.join(OUT, j["id"], "job.json")
    with open(path + ".new", "w") as f:
        json.dump(j, f, indent=1)
    os.replace(path + ".new", path)


def load():
    for path in glob.glob(os.path.join(OUT, "*", "job.json")):
        try:
            with open(path) as f:
                j = json.load(f)
            if j["state"] in ("waiting", "drawing"):
                j["state"] = "asked"                 # interrupted: back to the desk
            JOBS[j["id"]] = j
        except (OSError, ValueError, KeyError):
            print(f"skipped unreadable {path}", file=sys.stderr)


def public_link(port):
    """The link friends open, asked of Tailscale each time; "" when Funnel is off or serves some other port."""
    try:
        out = subprocess.run(["tailscale", "funnel", "status", "--json"], capture_output=True, text=True, timeout=5).stdout
        conf = json.loads(out)
        for host in conf.get("AllowFunnel") or {}:
            web = (conf.get("Web") or {}).get(host) or {}
            root = (web.get("Handlers") or {}).get("/") or {}
            if conf["AllowFunnel"][host] and root.get("Proxy") in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
                return "https://" + host.removesuffix(":443")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        pass                                         # no Tailscale here, or it isn't running
    return ""


def palettes():
    from pixelmon import PALETTES
    return ["none"] + [p for p in PALETTES if p not in ("none", "random", "Custom")]


def filled(j):
    """A request with every field, so ones saved before a field existed still work."""
    return {**{"kind": "pixel", "style": "", "frame": "", "strength": "0.6", "dither": "none", "cfg": "7", "takes": "1",
               "seed": "", "negative": ""}, **j}


def command(j):
    from pixelmon import ART_NEGATIVE, PIXEL_NEGATIVE
    j = filled(j)
    art, sdxl = j["kind"] == "art", j["engine"] == "sdxl"
    _, size, extra, flags = SHAPES[j["kind"]][j["shape"]]
    argv = [PIXELMON, j["prompt"] + extra, "--engine", j["engine"], "--out", size, "--palette", j["palette"], "-n", j["takes"],
            "--server", SERVER, "--output-to", os.path.join(OUT, j["id"]), "--name", "art", "--no-open", *flags]
    styles = ",".join(x for x in (j["style"], j["frame"]) if x)
    if styles:
        argv += ["--style", styles]
    if j["seed"]:
        argv += ["--seed", j["seed"]]
    if art:
        argv += ["--art", "--no-lora"] + (ART_BASE if sdxl else [])
        if j["palette"] != "none":
            argv += ["--palette-strength", j["strength"]]
    elif j["dither"] != "none":
        argv += ["--dither", j["dither"]]
    if sdxl:
        negative = PIXEL_NEGATIVE if not art else (ART_STYLED_NEGATIVE if j["style"] else ART_NEGATIVE) + ", nsfw, nude"
        argv += ["--cfg", j["cfg"], f"--negative={negative}" + (f", {j['negative']}" if j["negative"] else "")]
    return argv


def pictures(j):
    """Every take of the last draw ("file" is how requests were saved when there was only one)."""
    return j.get("files") or ([j["file"]] if j.get("file") else [])


def small(path):
    return path[:-4] + ".small.jpg"


def make_small(paths):
    """Previews for the pages: a 4K picture is about 4 MB. Pillow lives in ComfyUI's Python; without it, pages
    simply show the full picture."""
    py = os.path.join(os.environ.get("COMFYUI_DIR") or os.path.expanduser("~/ComfyUI"), ".venv", "bin", "python")
    code = ("import sys\nfrom PIL import Image\nfor p in sys.argv[1:]:\n"
            "    im = Image.open(p).convert('RGB'); im.thumbnail((1100, 1100)); im.save(p[:-4] + '.small.jpg', quality=88)")
    try:
        subprocess.run([py, "-I", "-c", code, *paths], timeout=60, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"no previews: {e}", file=sys.stderr)


def render(j):
    before = set(glob.glob(os.path.join(OUT, j["id"], "*.png")))     # a redraw keeps the earlier takes
    p = subprocess.Popen(command(j), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, start_new_session=True)
    try:
        log, _ = p.communicate(timeout=RENDER_SECS * int(filled(j)["takes"]))
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGINT)              # pixelmon takes its own prompt off the queue on Ctrl-C
        try:
            log, _ = p.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            log, _ = p.communicate()
    with open(os.path.join(OUT, j["id"], "log.txt"), "w") as f:
        f.write(log or "")
    pics = sorted(set(glob.glob(os.path.join(OUT, j["id"], "*.png"))) - before)
    if p.returncode != 0 or not pics:
        return []
    if filled(j)["kind"] == "art":
        make_small(pics)
    return [os.path.basename(x) for x in pics]


def worker():
    while True:
        with LOCK:
            while not WAITING:
                LOCK.wait()
            j = JOBS[WAITING.popleft()]
            j["state"] = "drawing"
        try:
            pics = render(j)
        except Exception as e:                       # one bad job must not stop the queue
            print(f"job {j['id']}: {e}", file=sys.stderr)
            pics = []
        with LOCK:
            j.update(state="done" if AUTO else "review", files=pics, sent=list(range(len(pics)))) if pics else j.update(
                state="failed", error="the render failed, the art machine may be off")
            save(j)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 20
    server_version, sys_version = "pixelmon-friends", ""

    def log_message(self, fmt, *args):
        print(f"{time.strftime('%F %T')} {self.ip()} {fmt % args}", file=sys.stderr)

    def ip(self):
        """The visitor. Tailscale Funnel connects from this computer and puts their address in X-Forwarded-For,
        replacing whatever they sent; the last entry is the one the proxy itself added."""
        fwd = (self.headers.get("X-Forwarded-For") or "") if getattr(self, "headers", None) else ""
        return fwd.split(",")[-1].strip()[:45] or self.client_address[0]

    def send(self, code, body, ctype="application/json", extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("X-Robots-Tag", "noindex, nofollow"),
                     ("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                      "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                      "frame-ancestors 'none'"), *extra):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def session(self):
        m = re.search(r"(?:^|;\s*)pmf=([0-9a-f]{32})\.([0-9a-f]{64})(?:;|$)", self.headers.get("Cookie") or "")
        return m[1] if m and hmac.compare_digest(m[2], sign(m[1])) else None

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        sid = self.session()
        if not sid:
            return self.send(401, {"error": "sign in first"})
        if path == "/api/jobs":
            with LOCK:
                mine = [{**{k: filled(j).get(k) for k in ("id", "state", "error", *FIELDS)},
                         "pics": self.shown(j) if j["state"] == "done" else []} for j in JOBS.values() if j["sid"] == sid]
            return self.send(200, sorted(mine, key=lambda j: j["id"], reverse=True)[:60])
        if path == "/api/options":
            return self.send(200, {"shape": {k: {n: v[0] for n, v in d.items()} for k, d in SHAPES.items()}, "style": STYLES,
                                   "frame": FRAMES, "palette": palettes(), "strength": STRENGTHS, "dither": DITHERS,
                                   "engine": ENGINES, "cfg": CFGS, "takes": TAKES})
        self.picture(path, lambda j, n: j["sid"] == sid and j["state"] == "done" and n in self.shown(j))

    def shown(self, j):
        """Which takes the friend may see: the ones ticked on the desk."""
        return [n for n in j.get("sent", range(len(pictures(j)))) if n < len(pictures(j))]

    def picture(self, path, allowed):
        m = re.fullmatch(r"/art/([0-9]{14}-[0-9a-f]{8})-([0-9])(\.png|-small)", path)
        j, n = (JOBS.get(m[1]), int(m[2])) if m else (None, 0)
        if not j or n >= len(pictures(j)) or not allowed(j, n):
            return self.send(404, {"error": "not found"})
        full = os.path.join(OUT, j["id"], pictures(j)[n])
        if m[3] == "-small" and os.path.exists(small(full)):
            with open(small(full), "rb") as f:
                return self.send(200, f.read(), "image/jpeg")
        with open(full, "rb") as f:
            return self.send(200, strip_png(f.read()), "image/png")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 < n <= 8192 or "application/json" not in (self.headers.get("Content-Type") or ""):
            self.close_connection = True
            return self.send(400, {"error": "bad request"})
        try:
            b = json.loads(self.rfile.read(n))
            assert isinstance(b, dict)
        except (ValueError, AssertionError):
            return self.send(400, {"error": "bad request"})
        if self.path == "/api/login":
            return self.login(b)
        sid = self.session()
        if not sid:
            return self.send(401, {"error": "sign in first"})
        if self.path == "/api/render":
            return self.queue(sid, b)
        self.send(404, {"error": "not found"})

    def login(self, b):
        now, ip = time.time(), self.ip()
        with LOCK:
            for k in [k for k, v in FAILS.items() if v[-1] < now - 600]:
                del FAILS[k]
            while ALLFAILS and ALLFAILS[0] < now - 600:
                ALLFAILS.popleft()
            recent = [t for t in FAILS.get(ip, []) if t > now - 600]
            if len(recent) >= 8 or len(ALLFAILS) >= 100:
                return self.send(429, {"error": "too many tries, wait 10 minutes"})
            if not hmac.compare_digest(str(b.get("password", "")).strip().encode(), read_private(PWFILE).encode()):
                FAILS[ip] = recent + [now]
                ALLFAILS.append(now)
                return self.send(403, {"error": "that's not the password"})
        old = re.search(r"pmf=([0-9a-f]{32})\.", self.headers.get("Cookie") or "")
        sid = secrets.token_hex(16)
        if old and any(j["sid"] == old[1] for j in list(JOBS.values())):
            sid = old[1]                             # same browser after a password change: keep its pictures
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self.send(200, {"ok": True}, extra=[("Set-Cookie",
                  f"pmf={sid}.{sign(sid)}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000{secure}")])

    def queue(self, sid, b):
        def text(k, most):
            return re.sub(r"[\s\x00-\x1f]+", " ", str(b.get(k) or "")).strip().lstrip("-").strip()[:most]
        prompt, negative = text("prompt", 800), text("negative", 400)
        # every choice must be one of ours, as text: they end up on pixelmon's command line
        opt = {k: b.get(k) if isinstance(b.get(k), str) else None for k in FIELDS[2:]}
        kind, seed = opt["kind"], opt["seed"]
        if not prompt:
            return self.send(400, {"error": "say what to draw"})
        if kind not in SHAPES or any(opt[k] not in known for k, known in (
                ("shape", SHAPES.get(kind)), ("style", STYLES.get(kind)), ("frame", FRAMES), ("palette", palettes()),
                ("strength", STRENGTHS), ("dither", DITHERS), ("engine", ENGINES), ("cfg", CFGS), ("takes", TAKES))):
            return self.send(400, {"error": "pick one of the listed options"})
        if seed is None or not re.fullmatch(r"[0-9]{0,9}", seed):
            return self.send(400, {"error": "the seed is a number of up to 9 digits, or empty"})
        if BLOCKED.search(prompt):
            return self.send(400, {"error": "keep it clean, please: try a different prompt"})
        now = time.time()
        with LOCK:
            while STARTED and STARTED[0] < now - 86400:
                STARTED.popleft()
            if sum(j["sid"] == sid and j["state"] in OPEN for j in JOBS.values()) >= MAX_MINE:
                return self.send(429, {"error": f"you have {MAX_MINE} pictures on the go, wait for one to finish"})
            if sum(j["state"] in OPEN for j in JOBS.values()) >= MAX_QUEUE:
                return self.send(429, {"error": "the queue is full, try again in a few minutes"})
            if len(STARTED) + int(opt["takes"]) > MAX_DAY:
                return self.send(429, {"error": "that's all the art for today, come back tomorrow"})
            j = {"id": time.strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(4), "sid": sid, "prompt": prompt,
                 "negative": negative, **opt, "state": "waiting" if AUTO else "asked"}
            os.makedirs(os.path.join(OUT, j["id"]), mode=0o700)
            save(j)
            JOBS[j["id"]] = j
            STARTED.extend([now] * int(opt["takes"]))
            if AUTO:
                WAITING.append(j["id"])
                LOCK.notify()
        self.send(200, {"id": j["id"]})


class Desk(Handler):
    """The owner's page: no password, so it is only for this computer and never goes through the tunnel."""

    def ours(self):
        me = f"127.0.0.1:{self.server.server_address[1]}"
        proxied = any(self.headers.get(h) for h in ("CF-Connecting-IP", "X-Forwarded-For", "Forwarded"))
        return (self.headers.get("Host") in (me, me.replace("127.0.0.1", "localhost")) and not proxied
                and self.headers.get("Origin") in (None, "http://" + me, "http://" + me.replace("127.0.0.1", "localhost")))

    def do_GET(self):
        if not self.ours():
            return self.send(403, {"error": "this computer only"})
        path = self.path.split("?")[0]
        if path == "/":
            return self.send(200, DESK, "text/html; charset=utf-8")
        if path == "/api/jobs":
            with LOCK:
                js = [{k: v for k, v in filled(j).items() if k != "sid"}
                      | {"who": j["sid"][:4], "files": pictures(j), "sent": self.shown(j)} for j in JOBS.values()]
            return self.send(200, sorted(js, key=lambda j: j["id"], reverse=True)[:150])
        if path == "/api/link":
            return self.send(200, {"link": public_link(FRIENDS_PORT), "port": FRIENDS_PORT})
        self.picture(path, lambda j, n: True)

    def do_POST(self):
        if not self.ours():
            return self.send(403, {"error": "this computer only"})
        return super().do_POST()

    def session(self):
        return "desk"

    def login(self, b):
        self.send(404, {"error": "not found"})

    def queue(self, sid, b):                         # /api/render here = a decision about one request
        with LOCK:
            j, do = JOBS.get(str(b.get("id"))), b.get("do")
            allowed = {"draw": ("asked", "review", "failed"), "send": ("review",), "decline": ("asked", "review", "done")}
            if not j or do not in allowed or j["state"] not in allowed[do]:
                return self.send(409, {"error": "that request has moved on, look again"})
            if do == "send":
                pick = b.get("pick", list(range(len(pictures(j)))))
                if not isinstance(pick, list) or not pick or any(type(n) is not int or not 0 <= n < len(pictures(j)) for n in pick):
                    return self.send(400, {"error": "tick at least one picture to send"})
                j["sent"] = sorted(set(pick))
            if do == "draw" and j["state"] == "review":
                j["seed"] = ""                       # drawing the same seed again would give the same picture
            j["error"] = None
            j["state"] = {"draw": "waiting", "send": "done", "decline": "declined"}[do]
            save(j)
            if do == "draw":
                WAITING.append(j["id"])
                LOCK.notify()
        self.send(200, {"ok": True})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


def main():
    global SERVER, AUTO, FRIENDS_PORT
    p = argparse.ArgumentParser(prog="pixelmon-friends", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8199)
    p.add_argument("--desk-port", type=int, default=8198)
    p.add_argument("--auto", action="store_true")
    p.add_argument("--server", default=SERVER)
    p.add_argument("--new-password", action="store_true")
    p.add_argument("--random", action="store_true")
    a = p.parse_args()
    if a.new_password:
        pw = secrets.token_urlsafe(15) if a.random else (getpass.getpass("New password: ") if sys.stdin.isatty()
                                                         else sys.stdin.readline()).strip()
        if len(pw) < 12:
            sys.exit("use at least 12 characters: this page can be on the internet")
        write_private(PWFILE, pw)
        print(f"password changed, everyone is signed out{': ' + pw if a.random else ''}")
        return
    if not os.path.exists(PWFILE):
        sys.exit("no password yet: run  pixelmon-friends --new-password")
    if not os.path.exists(KEYFILE):
        write_private(KEYFILE, secrets.token_hex(32))
    SERVER, AUTO, FRIENDS_PORT = a.server, a.auto, a.port
    os.makedirs(OUT, mode=0o700, exist_ok=True)
    load()
    threading.Thread(target=worker, daemon=True).start()
    desk = Server(("127.0.0.1", a.desk_port), Desk)
    threading.Thread(target=desk.serve_forever, daemon=True).start()
    link = public_link(a.port)
    print(f"\nsend friends:  {link or 'no public link yet, turn it on with:  tailscale funnel --bg ' + str(a.port)}\n"
          f"password:      {read_private(PWFILE)}\n"
          f"your desk:     http://127.0.0.1:{a.desk_port}   (never tunnel this one)\n"
          f"on this PC:    http://127.0.0.1:{a.port}   (the friends' page)\nrenders on {SERVER}, pictures in {OUT}", flush=True)
    try:
        Server(("127.0.0.1", a.port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
