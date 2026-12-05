# -*- coding: utf-8 -*-
"""传声筒: rooms with friends through your own Cloudflare relay.
A tiny WebSocket client (standard library only) keeps one connection per room in the background."""
import os
import ssl
import json
import time
import base64
import socket
import struct
import hashlib
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CODE_ABC = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_code():
    return "-".join("".join(secrets.choice(CODE_ABC) for _ in range(4)) for _ in range(3))


def clean_code(code):
    code = "".join(ch for ch in str(code).upper() if ch.isalnum())
    if len(code) != 12:
        return None
    return "-".join(code[i:i + 4] for i in (0, 4, 8))


# ------------------------------------------------------------------ minimal WebSocket client
class WSClosed(Exception):
    pass


class WebSocket:
    def __init__(self, url, timeout=20):
        u = urllib.parse.urlparse(url)
        secure = u.scheme in ("wss", "https")
        host = u.hostname
        port = u.port or (443 if secure else 80)
        sock = socket.create_connection((host, port), timeout=timeout)
        if secure:
            ctx = ssl.create_default_context()
            sock = ctx.wrap_socket(sock, server_hostname=host)
        key = base64.b64encode(os.urandom(16)).decode()
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        hosthdr = host if u.port is None else "%s:%d" % (host, u.port)
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nUser-Agent: DeskPet/1\r\n\r\n") % (path, hosthdr, key)
        sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise WSClosed("handshake closed")
            buf += chunk
            if len(buf) > 65536:
                raise WSClosed("bad handshake")
        head, _, rest = buf.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WSClosed(lines[0])
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        hdrs = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip() for l in lines[1:] if ":" in l}
        if hdrs.get("sec-websocket-accept") != accept:
            raise WSClosed("bad accept")
        self.sock = sock
        self.buf = rest
        self.lock = threading.Lock()
        self.closed = False

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WSClosed("eof")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send(self, op, payload):
        hdr = bytearray([0x80 | op])
        n = len(payload)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload)) if n < 4096 else _mask_fast(payload, mask)
        with self.lock:
            self.sock.sendall(bytes(hdr) + masked)

    def send_text(self, s):
        self._send(1, s.encode("utf-8"))

    def recv(self, timeout=None):
        self.sock.settimeout(timeout)
        parts = []
        while True:
            b1, b2 = self._read(2)
            op = b1 & 0x0F
            fin = b1 & 0x80
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            data = self._read(n)
            if mask:
                data = _mask_fast(data, mask)
            if op == 9:                       # ping
                self._send(10, data)
                continue
            if op == 10:
                continue
            if op == 8:
                self.closed = True
                raise WSClosed("closed by server")
            parts.append(data)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    def close(self):
        self.closed = True
        try:
            self._send(8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


def _mask_fast(data, mask):
    n = len(data)
    m = (mask * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(m, "big")).to_bytes(n, "big") if n else b""


# ------------------------------------------------------------------ one room = one background connection
class RoomConn(threading.Thread):
    def __init__(self, chat, code):
        super().__init__(daemon=True)
        self.chat = chat
        self.code = code
        self.ws = None
        self.status = "connecting"
        self.online = []
        self.stop_flag = False

    def url(self):
        c = self.chat
        base = c.server.rstrip("/")
        scheme = "wss" if base.startswith("https") else "ws"
        host = base.split("://", 1)[-1]
        q = urllib.parse.urlencode({"room": self.code, "key": c.key, "uid": c.uid, "name": c.name,
                                    "since": c.last_id(self.code)})
        return "%s://%s/ws?%s" % (scheme, host, q)

    def run(self):
        delay = 2
        while not self.stop_flag:
            try:
                self.status = "connecting"
                self.ws = WebSocket(self.url())
                self.status = "online"
                delay = 2
                last_ping = time.time()
                while not self.stop_flag:
                    if time.time() - last_ping > 25:
                        self.ws.send_text("ping")          # answered by Cloudflare without waking the room
                        last_ping = time.time()
                    try:
                        txt = self.ws.recv(timeout=30)
                    except socket.timeout:
                        self.ws.send_text("ping")
                        last_ping = time.time()
                        txt = self.ws.recv(timeout=30)    # nothing even after a ping: connection is dead
                    if txt == "pong":
                        continue
                    try:
                        ev = json.loads(txt)
                    except ValueError:
                        continue
                    self.chat.incoming(self.code, ev)
            except Exception as e:
                self.status = "offline"
                self.chat.last_error = str(e)[:200]
            finally:
                if self.ws:
                    self.ws.close()
                self.ws = None
            if self.stop_flag:
                break
            time.sleep(delay)
            delay = min(60, delay * 2)

    def send(self, obj):
        if not self.ws:
            raise IOError("offline")
        self.ws.send_text(json.dumps(obj, ensure_ascii=False))

    def stop(self):
        self.stop_flag = True
        if self.ws:
            self.ws.close()


# ------------------------------------------------------------------ the chat manager
class Chat:
    KEEP = 300

    def __init__(self, home, cfg, post, on_message):
        """cfg: the app's settings dict (we use cfg['chat']); post(fn): run fn on the UI thread;
        on_message(code, msg): called (on the UI thread) for new messages from other people."""
        self.dir = os.path.join(home, "chat")
        self.media_dir = os.path.join(self.dir, "media")
        os.makedirs(self.media_dir, exist_ok=True)
        self.hist_path = os.path.join(self.dir, "history.json")
        self.cfg = cfg
        c = cfg.setdefault("chat", {})
        c.setdefault("server", "")
        c.setdefault("key", "")
        c.setdefault("name", "")
        c.setdefault("uid", secrets.token_hex(8))
        c.setdefault("rooms", [])
        c.setdefault("autoplay", True)
        c.setdefault("read", {})
        self.post = post
        self.on_message = on_message
        self.conns = {}
        self.msgs = {}
        self.last_error = ""
        self.dirty = False
        self.lock = threading.Lock()
        try:
            with open(self.hist_path, encoding="utf-8") as f:
                self.msgs = json.load(f)
        except Exception:
            self.msgs = {}

    # settings shortcuts
    @property
    def c(self):
        return self.cfg["chat"]

    @property
    def server(self):
        return self.c["server"]

    @property
    def key(self):
        return self.c["key"]

    @property
    def uid(self):
        return self.c["uid"]

    @property
    def name(self):
        return self.c["name"] or "?"

    def configured(self):
        return bool(self.server and self.c["name"])

    def last_id(self, code):
        lst = self.msgs.get(code) or []
        return lst[-1]["id"] if lst else 0

    # lifecycle
    def start(self):
        if not self.configured():
            return
        for r in self.c["rooms"]:
            self.connect(r["code"])

    def connect(self, code):
        old = self.conns.pop(code, None)
        if old:
            old.stop()
        if not self.configured():
            return
        conn = RoomConn(self, code)
        self.conns[code] = conn
        conn.start()

    def stop_all(self):
        for c in self.conns.values():
            c.stop()
        self.conns = {}

    def save(self):
        if not self.dirty:
            return
        self.dirty = False
        try:
            tmp = self.hist_path + ".tmp"
            with self.lock:
                data = json.dumps(self.msgs, ensure_ascii=False)
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(data)
            os.replace(tmp, self.hist_path)
        except Exception:
            pass

    # incoming (called from network threads)
    def incoming(self, code, ev):
        t = ev.get("t")
        if t == "who":
            conn = self.conns.get(code)
            if conn:
                conn.online = [u.get("name", "?") for u in ev.get("users", []) if u.get("uid") != self.uid]
            return
        if t == "hist":
            with self.lock:
                self._merge(code, ev.get("msgs", []))
            return
        if t == "msg":
            m = ev.get("msg") or {}
            with self.lock:
                added = self._merge(code, [m])
            if added and m.get("uid") != self.uid:
                self.post(lambda: self.on_message(code, m))
            return
        if t == "error":
            self.last_error = ev.get("error", "error")

    def _merge(self, code, items):
        lst = self.msgs.setdefault(code, [])
        have = {m["id"] for m in lst}
        added = False
        for m in items:
            if isinstance(m, dict) and m.get("id") not in have:
                lst.append(m)
                have.add(m["id"])
                added = True
        if added:
            lst.sort(key=lambda m: m["id"])
            del lst[:-self.KEEP]
            self.dirty = True
        return added

    # rooms
    def room(self, code):
        for r in self.c["rooms"]:
            if r["code"] == code:
                return r
        return None

    def create(self, title, kind):
        code = new_code()
        self.c["rooms"].append({"code": code, "title": (title or "").strip()[:20] or code, "kind": kind})
        self.connect(code)
        return code

    def join(self, code, title):
        code = clean_code(code)
        if not code:
            return None
        if not self.room(code):
            self.c["rooms"].append({"code": code, "title": (title or "").strip()[:20] or code, "kind": "group"})
        self.connect(code)
        return code

    def leave(self, code):
        r = self.room(code)
        if r:
            self.c["rooms"].remove(r)
        conn = self.conns.pop(code, None)
        if conn:
            conn.stop()
        self.msgs.pop(code, None)
        self.dirty = True

    def mark_read(self, code):
        self.c["read"][code] = self.last_id(code)

    def unread(self, code):
        rid = self.c["read"].get(code, 0)
        return sum(1 for m in self.msgs.get(code, []) if m["id"] > rid and m.get("uid") != self.uid)

    def send(self, code, kind, text="", data=None, mime=None, dur=0):
        conn = self.conns.get(code)
        if not conn:
            raise IOError("offline")
        obj = {"t": "send", "kind": kind, "text": text, "ref": secrets.token_hex(4)}
        if data is not None:
            obj.update(data=data, mime=mime or "", dur=dur)
        conn.send(obj)

    def rename(self, name):
        self.c["name"] = name
        for conn in self.conns.values():
            try:
                conn.send({"t": "rename", "name": name})
            except Exception:
                pass

    # media
    def media_file(self, code, mid, mime):
        ext = ".wav" if "wav" in (mime or "") else ".png" if "png" in (mime or "") else ".jpg"
        safe = "".join(ch for ch in code if ch.isalnum())
        return os.path.join(self.media_dir, "%s_%d%s" % (safe, int(mid), ext))

    def fetch_media(self, code, mid, mime):
        path = self.media_file(code, mid, mime)
        if os.path.exists(path):
            return path
        q = urllib.parse.urlencode({"room": code, "id": int(mid), "key": self.key})
        url = self.server.rstrip("/") + "/media?" + q
        req = urllib.request.Request(url, headers={"User-Agent": "DeskPet/1"})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_server(self, server, key):
        url = server.rstrip("/") + "/health"
        req = urllib.request.Request(url, headers={"User-Agent": "DeskPet/1"})
        with urllib.request.urlopen(req, timeout=12) as r:
            info = json.loads(r.read().decode("utf-8") or "{}")
        if info.get("app") != "deskpet-relay":
            raise IOError("not a DeskPet relay")
        # check the key with a harmless request
        q = urllib.parse.urlencode({"room": "TEST-TEST-TEST", "id": 0, "key": key})
        try:
            urllib.request.urlopen(urllib.request.Request(server.rstrip("/") + "/media?" + q,
                                                          headers={"User-Agent": "DeskPet/1"}), timeout=12)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise IOError("bad key")
        return True

    def summary(self):
        rooms = []
        for r in self.c["rooms"]:
            conn = self.conns.get(r["code"])
            rooms.append({"code": r["code"], "title": r["title"], "kind": r.get("kind", "group"),
                          "unread": self.unread(r["code"]), "online": conn.online if conn else [],
                          "status": conn.status if conn else "offline"})
        return {"configured": self.configured(), "server": self.server, "has_key": bool(self.key),
                "name": self.c["name"], "uid": self.uid, "rooms": rooms, "autoplay": self.c["autoplay"],
                "unread": sum(r["unread"] for r in rooms), "error": self.last_error}

    def messages(self, code, after=0):
        with self.lock:
            return [m for m in self.msgs.get(code, []) if m["id"] > after]
