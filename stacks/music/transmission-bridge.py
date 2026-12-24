"""qBittorrent Web API -> Transmission RPC, just the calls Aurral makes.

Aurral can only drive qBittorrent; the homelab's torrent client is Transmission
(stacks/jellyfin), shared with Radarr and Sonarr. So:
  - every torrent added here gets the label LABEL, and nothing without that
    label is ever listed, changed or deleted: films and series are out of reach;
  - Aurral signs in with Transmission's own login, passed through and kept in
    memory only (a restart makes Aurral sign in again).
qBittorrent tags are Transmission labels. Standard library only.
"""
import base64, json, os, re, secrets, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

RPC = os.environ.get("TRANSMISSION_URL", "http://transmission:9091/transmission/rpc")
DIR = os.environ.get("DOWNLOAD_DIR", "/data/torrents/music")
LABEL = os.environ.get("LABEL", "aurral")
PORT = int(os.environ.get("PORT", "8080"))
# Magnets must run to fetch their file list; this label marks the ones to stop
# as soon as it is there, so Aurral can pick files first (its stopCondition).
META = "bridge-metadata"
FIELDS = ["id", "hashString", "name", "labels", "status", "error", "errorString", "percentDone",
          "metadataPercentComplete", "downloadedEver", "downloadDir", "secondsDownloading",
          "activityDate", "isPrivate", "files", "fileStats"]
sessions = {}                 # cookie -> Authorization header
lock = threading.Lock()       # label edits are read-modify-write
rpc_session = ""


class Denied(Exception):
    pass


def rpc(auth, method, **args):
    global rpc_session
    body = json.dumps({"method": method, "arguments": args}).encode()
    for _ in range(3):
        req = urllib.request.Request(RPC, body, {"Authorization": auth, "Content-Type": "application/json",
                                                 "X-Transmission-Session-Id": rpc_session})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                out = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 409:          # CSRF token: retry with the one it hands out
                rpc_session = e.headers["X-Transmission-Session-Id"]
                continue
            if e.code in (401, 403):
                raise Denied from None
            raise
        if out["result"] != "success":
            raise RuntimeError(f"{method}: {out['result']}")
        return out["arguments"]
    raise RuntimeError("Transmission keeps refusing its session id")


def ours(auth):
    """Our torrents. Also stops magnets whose file list has arrived."""
    with lock:
        found = [t for t in rpc(auth, "torrent-get", fields=FIELDS)["torrents"] if LABEL in t["labels"]]
        for t in found:
            if META in t["labels"] and t["metadataPercentComplete"] >= 1:
                # The stop takes effect after the reply: hand the torrent over only
                # once it has stopped, or it would cancel the start that follows.
                if t["status"] != 0:
                    rpc(auth, "torrent-stop", ids=[t["id"]])
                else:
                    t["labels"].remove(META)
                    rpc(auth, "torrent-set", ids=[t["id"]], labels=t["labels"])
        return found


def watch_metadata(auth):
    end = time.time() + 86400
    while time.time() < end:
        time.sleep(1)
        try:
            if not any(META in t["labels"] for t in ours(auth)):
                return
        except Denied:
            return
        except Exception as e:
            print("metadata watch:", e, flush=True)


def files_in_place(t):
    """Transmission moves finished files from its NVMe to DIR; wait for that."""
    for f, s in zip(t["files"], t["fileStats"]):
        if s["wanted"]:
            try:
                if os.path.getsize(os.path.join(t["downloadDir"], f["name"])) < f["length"]:
                    return False
            except OSError:
                return False
    return True


def state(t):
    done = t["metadataPercentComplete"] >= 1 and t["percentDone"] >= 1
    if t["error"] == 3:                # 1 and 2 are tracker messages, not failures
        return "error"
    if META in t["labels"]:
        return "metaDL"
    if t["status"] in (1, 2):
        return "checkingUP" if done else "checkingDL"
    if done and not files_in_place(t):
        return "moving"
    if t["status"] == 0:
        return "stoppedUP" if done else "stoppedDL"
    if t["status"] == 3:
        return "queuedDL"
    return "uploading" if done else "downloading"


def info(t):
    return {"hash": t["hashString"], "name": t["name"], "state": state(t),
            "progress": t["percentDone"] if t["metadataPercentComplete"] >= 1 else 0,
            "downloaded": t["downloadedEver"], "category": LABEL, "save_path": t["downloadDir"],
            "tags": ", ".join(l for l in t["labels"] if l not in (LABEL, META)),
            "time_active": t["secondsDownloading"], "last_activity": t["activityDate"],
            "private": t["isPrivate"]}


def multipart(body, content_type):
    boundary = re.search(r'boundary="?([^";]+)', content_type)[1].encode()
    form = {}
    for part in body.split(b"--" + boundary)[1:-1]:
        head, _, value = part.partition(b"\r\n\r\n")
        form[re.search(rb'name="([^"]*)"', head)[1].decode()] = value[:-2]      # trailing CRLF
    return form


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if self.command != "GET":      # polls would drown the rest
            print(self.command, urlsplit(self.path).path, *args[1:2], flush=True)

    def reply(self, data="Ok.", code=200, cookie=None):
        body = (data if isinstance(data, str) else json.dumps(data)).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain" if isinstance(data, str) else "application/json")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", f"SID={cookie}; HttpOnly; path=/")
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):    # Aurral gave up waiting
            self.close_connection = True

    def do_GET(self):
        self.handle_call()

    def do_POST(self):
        self.handle_call()

    def handle_call(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        url = urlsplit(self.path)
        ctype = self.headers.get("Content-Type", "")
        try:
            if ctype.startswith("multipart/"):
                form = multipart(body, ctype)
            else:
                form = {k: v[0] for k, v in parse_qs(url.query + "&" + body.decode()).items()}
            path = url.path.removeprefix("/api/v2/")
            if path == "auth/login":
                return self.login(form)
            sid = re.search(r"SID=([\w-]+)", self.headers.get("Cookie", ""))
            auth = sessions.get(sid[1]) if sid else None
            if not auth:
                return self.reply("Forbidden", 403)
            action = getattr(self, "do_" + path.replace("/", "_"), None)
            action(auth, form) if action else self.reply("Not Found", 404)
        except Denied:
            self.reply("Forbidden", 403)
        except (KeyError, TypeError, ValueError) as e:
            self.reply(f"Bad request: {e!r}", 400)
        except Exception as e:
            print("error:", url.path, repr(e), flush=True)
            self.reply(f"Transmission: {e}", 502)

    def login(self, form):
        user = f"{form.get('username', '')}:{form.get('password', '')}"
        auth = "Basic " + base64.b64encode(user.encode()).decode()
        try:
            rpc(auth, "session-get", fields=["version"])
        except Denied:
            return self.reply("Fails.")
        sid = secrets.token_urlsafe(32)
        while len(sessions) > 50:
            sessions.pop(next(iter(sessions)), None)
        sessions[sid] = auth
        self.reply(cookie=sid)

    def do_app_version(self, auth, form):
        self.reply("v5.0.0 (Transmission " + rpc(auth, "session-get", fields=["version"])["version"] + ")")

    def do_torrents_add(self, auth, form):
        text = lambda k: form.get(k, b"").decode().strip()
        labels = [LABEL] + [t.strip() for t in text("tags").split(",") if t.strip()]
        magnet = text("urls")
        if magnet:
            if not magnet.startswith("magnet:"):
                return self.reply("Only magnet links and torrent files", 415)
            args = {"filename": magnet, "paused": False, "labels": labels + [META]}
        else:
            args = {"metainfo": base64.b64encode(form["torrents"]).decode(), "paused": True, "labels": labels}
        out = rpc(auth, "torrent-add", **{"download-dir": DIR}, **args)
        if "torrent-added" not in out:     # already there, ours or not: leave it alone
            return self.reply("Fails.", 409)
        if magnet:
            threading.Thread(target=watch_metadata, args=(auth,), daemon=True).start()
        self.reply()

    def do_torrents_info(self, auth, form):
        tag = form.get("tag")
        self.reply([info(t) for t in ours(auth) if not tag or tag in t["labels"]])

    def do_torrents_tags(self, auth, form):
        self.reply(sorted({l for t in ours(auth) for l in t["labels"]} - {LABEL, META}))

    def do_torrents_files(self, auth, form):
        for t in self.pick(auth, form["hash"]):
            ready = t["metadataPercentComplete"] >= 1 and META not in t["labels"]
            return self.reply([{"index": i, "name": f["name"], "size": f["length"], "priority": int(s["wanted"])}
                               for i, (f, s) in enumerate(zip(t["files"], t["fileStats"]))] if ready else [])
        self.reply("Not Found", 404)

    def do_torrents_filePrio(self, auth, form):
        ids = [int(i) for i in form["id"].split("|")]
        key = "files-wanted" if int(form["priority"]) else "files-unwanted"
        for t in self.pick(auth, form["hash"]):
            rpc(auth, "torrent-set", ids=[t["id"]], **{key: ids})
        self.reply()

    def do_torrents_start(self, auth, form):
        for t in self.pick(auth, form["hashes"]):
            # "now": skip the queue, where hundreds of films can be waiting
            rpc(auth, "torrent-start-now", ids=[t["id"]])
        self.reply()

    def do_torrents_addTags(self, auth, form):
        self.relabel(auth, self.hashes(form["hashes"]), add=form["tags"].split(","))

    def do_torrents_deleteTags(self, auth, form):
        self.relabel(auth, None, remove=form["tags"].split(","))

    def do_torrents_delete(self, auth, form):
        ids = [t["id"] for t in self.pick(auth, form["hashes"])]
        if ids:                            # an empty list would mean "all" to Transmission
            rpc(auth, "torrent-remove", ids=ids, **{"delete-local-data": form.get("deleteFiles") == "true"})
        self.reply()

    @staticmethod
    def hashes(value):
        return {h.lower() for h in value.split("|") if h}

    def pick(self, auth, value):
        wanted = self.hashes(value)
        return [t for t in ours(auth) if t["hashString"].lower() in wanted]

    def relabel(self, auth, hashes, add=(), remove=()):
        add, remove = ({x.strip() for x in s} - {"", LABEL, META} for s in (add, remove))
        found = ours(auth)
        with lock:
            for t in found:
                if hashes is not None and t["hashString"].lower() not in hashes:
                    continue
                new = [l for l in t["labels"] if l not in remove] + sorted(add - set(t["labels"]))
                if new != t["labels"]:
                    rpc(auth, "torrent-set", ids=[t["id"]], labels=new)
        self.reply()


if __name__ == "__main__":
    print(f"qBittorrent API on :{PORT} -> {RPC}, label {LABEL}, into {DIR}", flush=True)
    ThreadingHTTPServer(("", PORT), Handler).serve_forever()
