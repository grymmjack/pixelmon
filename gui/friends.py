#!/usr/bin/env python3
"""pixelmon-friends: a small password-protected page where friends can render with your pixelmon.

It is a trimmed-down pixelmon-gui. Friends can only log in, ask for a render with the settings in friends_form.py,
and see or change their own pictures. You curate: each request waits on your desk until you click Draw, and the friend sees the picture only
after you click Send. Both pages listen on 127.0.0.1 only. To share, tunnel the friends' port (8199), NEVER the
desk's (8198): the desk has no password.

  pixelmon-friends                         start (friends: http://127.0.0.1:8199, your desk: http://127.0.0.1:8198)
  pixelmon-friends --auto                  start with auto-approve on (it is also a switch on your desk)
  pixelmon-friends --server NAME           render on this server (default: rtx)
  tailscale funnel --bg 8199               share it: prints the https link to give friends
  tailscale funnel --https=443 off         stop sharing
  pixelmon-friends --new-password          type a new password; everyone is signed out at once
  pixelmon-friends --new-password --random make one up and print it
"""
import argparse, collections, getpass, glob, hashlib, hmac, http.server, json, os, re, secrets, signal
import struct, subprocess, sys, threading, time, urllib.parse

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, REPO)
import friends_form as form     # noqa: E402  (what friends may set, and the command it becomes)
import friends_people as people  # noqa: E402  (names, preset folders, the pager)
PAGE, DESK = (open(os.path.join(REPO, "gui", f), "rb").read() for f in ("friends.html", "friends-desk.html"))
# read once: a page edited while this runs must not get ahead of the server behind it
CONF = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "pixelmon")
PWFILE, KEYFILE = os.path.join(CONF, "friends-password"), os.path.join(CONF, "friends-key")
OUT = os.environ.get("PIXELMON_FRIENDS_DIR") or os.path.expanduser("~/pixelmon-friends")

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


NOTE = ""                                            # the owner's message at the top of the friends' page


def settings_file():
    return os.path.join(OUT, "desk.json")


def load_settings():
    global AUTO, NOTE
    try:
        with open(settings_file()) as f:
            d = json.load(f)
        AUTO, NOTE = d.get("auto") is True, str(d.get("note") or "")
    except (OSError, ValueError, AttributeError):
        pass


def save_settings():
    with open(settings_file() + ".new", "w") as f:
        json.dump({"auto": AUTO, "note": NOTE}, f)
    os.replace(settings_file() + ".new", settings_file())


def approve_asked():
    """Auto-approve was switched on (or the page restarted with it on): start everything still waiting for a yes."""
    for j in sorted(JOBS.values(), key=lambda j: j["id"]):
        if j["state"] == "asked":
            j["state"] = "waiting"
            save(j)
            WAITING.append(j["id"])
    LOCK.notify()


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
            j.setdefault("form", None)
            j["form"] = j["form"] or form.from_old(j)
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


def command(j):
    f, init = j["form"], None
    if f["from"]:
        source, n = f["from"].rsplit("-", 1)
        init = os.path.join(OUT, source, pictures(JOBS[source])[int(n)])
    return form.argv(j["prompt"], f, SERVER, init) + ["--output-to", os.path.join(OUT, j["id"])]


def pictures(j):
    """Every take of the last draw ("file" is how requests were saved when there was only one)."""
    return j.get("files") or ([j["file"]] if j.get("file") else [])


def small(path):
    return path[:-4] + ".small.jpg"


def make_small(pairs, side=1100):
    """Previews for the pages: a 4K picture is about 4 MB. Pillow lives in ComfyUI's Python; without it, pages
    simply show the full picture. pairs: (picture, preview to write)."""
    py = os.path.join(os.environ.get("COMFYUI_DIR") or os.path.expanduser("~/ComfyUI"), ".venv", "bin", "python")
    code = ("import sys, json\nfrom PIL import Image\nfor p, q in json.load(sys.stdin):\n"
            f"    im = Image.open(p).convert('RGB'); im.thumbnail(({side}, {side})); im.save(q, quality=86)")
    try:
        subprocess.run([py, "-I", "-c", code], input=json.dumps(pairs), text=True, timeout=120, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"no previews: {e}", file=sys.stderr)


def small_samples():
    """Light copies of the bigger sample pictures; pixel art under 100 KB is left as it is, to stay crisp."""
    d = os.path.join(OUT, ".samples")
    os.makedirs(d, mode=0o700, exist_ok=True)
    todo = [(p, os.path.join(d, hashlib.sha256(p.encode()).hexdigest()[:20] + ".jpg")) for p in form.PICS.values()
            if os.path.isfile(p) and os.path.getsize(p) > 100_000]
    todo = [(p, q) for p, q in todo if not os.path.exists(q)]
    if todo:
        make_small(todo, 480)


def render(j):
    before = set(glob.glob(os.path.join(OUT, j["id"], "*.png")))     # a redraw keeps the earlier takes
    p = subprocess.Popen(command(j), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         text=True, start_new_session=True)
    try:
        log, _ = p.communicate(timeout=RENDER_SECS * j["form"]["n"])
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
    if j["form"]["art"]:
        make_small([(x, small(x)) for x in pics])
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
        people.did(j["sid"], f"got {len(pics)} picture{'s' if len(pics) != 1 else ''}: {j['prompt']}" if pics else f"had a drawing fail: {j['prompt']}")


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 20
    server_version, sys_version = "pixelmon-friends", ""

    def log_request(self, code="-", size="-"):       # the pages ask for news all the time: log only what matters
        if self.command != "GET" or str(code) not in ("200", "401"):
            super().log_request(code, size)

    def log_message(self, fmt, *args):
        print(f"{time.strftime('%F %T')} {self.ip()} {fmt % args}", file=sys.stderr)

    def ip(self):
        """The visitor. Tailscale Funnel connects from this computer and puts their address in X-Forwarded-For,
        replacing whatever they sent; the last entry is the one the proxy itself added."""
        fwd = (self.headers.get("X-Forwarded-For") or "") if getattr(self, "headers", None) else ""
        return fwd.split(",")[-1].strip()[:45] or self.client_address[0]

    def send(self, code, body, ctype="application/json", extra=(), cache="no-store"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Length", str(len(body))), ("Cache-Control", cache),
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
                mine = [{**{k: j.get(k) for k in ("id", "state", "error", "prompt", "form")}, "what": form.describe(j["form"]),
                         "pics": self.shown(j) if j["state"] == "done" else []} for j in JOBS.values() if j["sid"] == sid]
            return self.send(200, sorted(mine, key=lambda j: j["id"], reverse=True)[:60])
        if path == "/api/me":
            p = people.person(sid)
            p["seen"] = time.time()
            return self.send(200, {"note": NOTE, "name": p["name"], "folder": p["folder"], "chat": p["chat"][-60:],
                                   "presets": people.presets(sid)})
        if path.startswith("/preset/"):
            return self.preset_picture(sid, path[8:])
        if path == "/api/options":
            return self.send(200, form.options())
        if path.startswith("/pic/"):                 # samples of the looks, styles and dithers
            return self.sample(urllib.parse.unquote(path[5:]))
        self.picture(path, lambda j, n: j["sid"] == sid and j["state"] == "done" and n in self.shown(j))

    def sample(self, name):
        path = form.PICS.get(name)                   # a name we listed ourselves, never a path
        if not path or not os.path.isfile(path):
            return self.send(404, {"error": "not found"})
        thumb = os.path.join(OUT, ".samples", hashlib.sha256(path.encode()).hexdigest()[:20] + ".jpg")
        path = thumb if os.path.exists(thumb) else path
        with open(path, "rb") as f:
            data = f.read()
        png = data[:4] == b"\x89PNG"
        self.send(200, strip_png(data) if png else data, "image/png" if png else "image/jpeg", cache="private, max-age=86400")

    def preset_picture(self, sid, name):
        path = people.preset_picture(sid, urllib.parse.unquote(name))
        if not path:
            return self.send(404, {"error": "not found"})
        with open(path, "rb") as f:
            data = f.read()
        png = data[:4] == b"\x89PNG"
        self.send(200, strip_png(data) if png else data, "image/png" if png else "image/jpeg")

    def friend(self, sid, b):                        # only the desk names friends
        self.send(404, {"error": "not found"})

    def settings(self, b):                           # only the desk may change anything
        self.send(404, {"error": "not found"})

    def page(self, sid, b):
        people.say(sid, b.get("text"), False)
        self.send(200, {"ok": True})

    def preset(self, sid, b):
        """Save one of their finished pictures as a preset, or delete a preset of theirs."""
        if isinstance(b.get("delete"), str):
            people.delete_preset(sid, b["delete"])
            people.did(sid, f"deleted the preset {b['delete']}")
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"([0-9]{14}-[0-9a-f]{8})-([0-9])", str(b.get("picture")))
        name = str(b.get("name") or "")
        if BLOCKED.search(name):
            raise ValueError("keep it clean, please: try a different name")
        with LOCK:
            j, n = (JOBS.get(m[1]), int(m[2])) if m else (None, 0)
            if not j or j["sid"] != sid or j["state"] != "done" or n not in self.shown(j):
                raise ValueError("pick one of your own pictures")
            full, source = os.path.join(OUT, j["id"], pictures(j)[n]), None
            if j["form"]["from"]:
                src, k = j["form"]["from"].rsplit("-", 1)
                source = os.path.join(OUT, src, pictures(JOBS[src])[int(k)])
        saved = people.save_preset(sid, name, j["prompt"], j["form"], full, small(full), source)
        people.did(sid, f"saved a preset: {saved}")
        self.send(200, {"name": saved})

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
        if not 0 < n <= 16384 or "application/json" not in (self.headers.get("Content-Type") or ""):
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
        if self.path == "/api/settings":
            return self.settings(b)
        act = {"/api/page": self.page, "/api/preset": self.preset, "/api/friend": self.friend}.get(self.path)
        if act:
            try:
                return act(sid, b)
            except ValueError as e:
                return self.send(400, {"error": str(e)})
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
        prompt = text("prompt", 1200)
        if not prompt:
            return self.send(400, {"error": "say what to draw"})
        try:
            f, init = form.clean(b.get("form")), None
            if f["from"]:
                source, n = f["from"].rsplit("-", 1)
                with LOCK:
                    j = JOBS.get(source)
                    if not j or j["sid"] != sid or j["state"] != "done" or int(n) not in self.shown(j):
                        raise ValueError("pick one of your own pictures to change")
                init = "picture"
            form.argv(prompt, f, SERVER, init)       # refused now rather than when it is drawn
        except (ValueError, TypeError) as e:
            return self.send(400, {"error": str(e)})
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
            if len(STARTED) + f["n"] > MAX_DAY:
                return self.send(429, {"error": "that's all the art for today, come back tomorrow"})
            j = {"id": time.strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(4), "sid": sid, "prompt": prompt,
                 "form": f, "state": "waiting" if AUTO else "asked"}
            os.makedirs(os.path.join(OUT, j["id"]), mode=0o700)
            save(j)
            JOBS[j["id"]] = j
            STARTED.extend([now] * f["n"])
            people.did(sid, f"asked for: {prompt}")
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
                js = [{k: v for k, v in j.items() if k != "sid"}
                      | {"what": form.describe(j["form"]) + (f", without: {j['form']['negative'][:200]}" if j["form"]["negative"] else ""),
                         "who": people.person(j["sid"])["name"], "sid": j["sid"][:8], "files": pictures(j), "sent": self.shown(j)} for j in JOBS.values()]
            return self.send(200, sorted(js, key=lambda j: j["id"], reverse=True)[:150])
        if path == "/api/settings":
            return self.send(200, {"auto": AUTO, "note": NOTE})
        if path == "/api/friends":
            return self.send(200, self.friends())
        m = re.fullmatch(r"/preset/([0-9a-f]{8})/([^/]+)", path)
        if m and self.sid_of(m[1]):
            return self.preset_picture(self.sid_of(m[1]), m[2])
        if path == "/api/link":
            return self.send(200, {"link": public_link(FRIENDS_PORT), "port": FRIENDS_PORT})
        self.picture(path, lambda j, n: True)

    def do_POST(self):
        if not self.ours():
            return self.send(403, {"error": "this computer only"})
        return super().do_POST()

    def session(self):
        return "desk"

    def sid_of(self, short):                         # the desk knows friends by the first 8 characters
        return next((s for s in people.PEOPLE if s[:8] == str(short)), None)

    def friends(self):
        with LOCK:
            jobs = [(j["sid"], j["state"], j["prompt"], len(self.shown(j)) if j["state"] == "done" else 0) for j in JOBS.values()]
            order = list(WAITING)
        out, now = [], time.time()
        for sid, p in list(people.PEOPLE.items()):
            mine = [j for j in jobs if j[0] == sid]
            busy = next((f"drawing: {j[2]}" for j in mine if j[1] == "drawing"), None) or next(
                (f"in line ({len(order)} waiting): {j[2]}" for j in mine if j[1] == "waiting"), None) or next(
                (f"waiting for your yes: {j[2]}" for j in mine if j[1] == "asked"), None)
            out.append({"sid": sid[:8], "name": p["name"], "folder": p["folder"], "ago": round(now - p["seen"]) if p["seen"] else None,
                        "here": now - p["seen"] < 40, "busy": busy, "asked": len(mine), "pictures": sum(j[3] for j in mine),
                        "failed": sum(j[1] == "failed" for j in mine), "chat": p["chat"][-60:], "presets": people.presets(sid),
                        "feed": [{"t": x["t"], "what": x["what"]} for x in people.FEED if x["sid"] == sid][-8:][::-1]})
        return sorted(out, key=lambda x: (x["ago"] is None, x["ago"] or 0))

    def friend(self, _, b):
        """The desk's side: name a friend and their folder, or write to them."""
        sid = self.sid_of(b.get("sid"))
        if not sid:
            raise ValueError("no such friend")
        if "text" in b:
            people.say(sid, b["text"], True)
        else:
            people.rename(sid, b.get("name"), b.get("folder"))
        self.send(200, {"ok": True})

    def page(self, sid, b):
        self.send(404, {"error": "not found"})

    def preset(self, sid, b):
        self.send(404, {"error": "not found"})

    def settings(self, b):
        global AUTO, NOTE
        with LOCK:
            if isinstance(b.get("auto"), bool):
                AUTO = b["auto"]
                if AUTO:
                    approve_asked()
            if isinstance(b.get("note"), str):
                NOTE = re.sub(r"[\s\x00-\x1f]+", " ", b["note"]).strip()[:300]
            save_settings()
        self.send(200, {"auto": AUTO, "note": NOTE})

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
                j["form"]["seed"] = ""                       # drawing the same seed again would give the same picture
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
    SERVER, FRIENDS_PORT = a.server, a.port
    form.gui.SERVER_ARG = SERVER                     # its lists of LoRAs, checkpoints and samplers come from there
    os.makedirs(OUT, mode=0o700, exist_ok=True)
    people.start(OUT)
    load()
    for j in JOBS.values():
        people.person(j["sid"])
    load_settings()
    print("getting ready...", flush=True)
    form.options()                                   # so the first visitor doesn't wait for it
    AUTO = AUTO or a.auto
    if AUTO:
        with LOCK:
            approve_asked()
    threading.Thread(target=small_samples, daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    desk = Server(("127.0.0.1", a.desk_port), Desk)
    threading.Thread(target=desk.serve_forever, daemon=True).start()
    link = public_link(a.port)
    print(f"\nsend friends:  {link or 'no public link yet, turn it on with:  tailscale funnel --bg ' + str(a.port)}\n"
          f"password:      {read_private(PWFILE)}\n"
          f"your desk:     http://127.0.0.1:{a.desk_port}   (never tunnel this one)\n"
          f"on this PC:    http://127.0.0.1:{a.port}   (the friends' page)\nrenders on {SERVER}, pictures in {OUT}\n"
          f"auto-approve:  {'ON, every request is drawn and sent by itself' if AUTO else 'off, you approve each request'}"
          " (switch it on your desk)", flush=True)
    try:
        Server(("127.0.0.1", a.port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
