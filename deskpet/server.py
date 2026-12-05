# -*- coding: utf-8 -*-
"""Tiny local web server for the control panel (127.0.0.1 only, secret token)."""
import io
import json
import os
import queue
import secrets
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Bridge:
    """Runs panel requests on the Tk main thread and waits for the answer."""

    def __init__(self):
        self.q = queue.Queue()

    def call(self, fn, *args, timeout=60):
        done = threading.Event()
        box = {}

        def job():
            try:
                box["ok"] = fn(*args)
            except Exception as e:          # report to panel instead of crashing
                box["err"] = repr(e)
            finally:
                done.set()
        self.q.put(job)
        if not done.wait(timeout):
            return {"error": "timeout"}
        if "err" in box:
            return {"error": box["err"]}
        return box.get("ok")

    def pump(self, max_jobs=20):
        for _ in range(max_jobs):
            try:
                job = self.q.get_nowait()
            except queue.Empty:
                return
            job()


class PanelServer:
    def __init__(self, app, html_path):
        self.app = app
        self.html_path = html_path
        self.token = secrets.token_urlsafe(16)
        self.bridge = Bridge()
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok_host(self):
                host = (self.headers.get("Host") or "").split(":")[0]
                return host in ("127.0.0.1", "localhost")

            def _send(self, code, body, ctype="application/json; charset=utf-8"):
                if isinstance(body, (dict, list)):
                    body = json.dumps(body, ensure_ascii=False).encode("utf-8")
                elif isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _query(self):
                u = urllib.parse.urlparse(self.path)
                return u.path, {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}

            def do_GET(self):
                path, q = self._query()
                if path == "/favicon.ico":
                    return self._send(204, b"", "image/x-icon")
                if not self._ok_host() or q.get("t") != server.token:
                    return self._send(403, {"error": "forbidden"})
                if path == "/":
                    with open(server.html_path, encoding="utf-8") as f:
                        html = f.read().replace("__TOKEN__", server.token)
                    return self._send(200, html, "text/html; charset=utf-8")
                if path == "/api/state":
                    return self._send(200, server.bridge.call(server.app.panel_state))
                if path == "/api/chat":
                    try:
                        after = int(q.get("after", "0"))
                    except ValueError:
                        after = 0
                    return self._send(200, server.app.chat_messages(q.get("room", ""), after))
                if path == "/api/media":
                    try:
                        data, mime = server.app.chat_media(q.get("room", ""), int(q.get("id", "0")))
                    except Exception:
                        data, mime = None, None
                    if not data:
                        return self._send(404, {"error": "no media"})
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.send_header("Cache-Control", "max-age=86400")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if path == "/api/notes":
                    return self._send(200, {"text": server.app.read_notes()})
                if path == "/api/thumb":
                    try:
                        size = int(q.get("s", "96"))
                    except ValueError:
                        size = 96
                    data = server.bridge.call(server.app.thumb_png, q.get("k", "pet"), q.get("id", ""), size)
                    if isinstance(data, bytes):
                        self.send_response(200)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Cache-Control", "max-age=60")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                    return self._send(404, {"error": "no thumb"})
                return self._send(404, {"error": "not found"})

            def do_POST(self):
                path, q = self._query()
                if not self._ok_host() or q.get("t") != server.token:
                    return self._send(403, {"error": "forbidden"})
                n = int(self.headers.get("Content-Length") or 0)
                if n > 25 * 1024 * 1024:
                    return self._send(413, {"error": "too big"})
                try:
                    data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except Exception:
                    return self._send(400, {"error": "bad json"})
                if path == "/api/act":
                    return self._send(200, server.bridge.call(server.app.panel_action, data) or {})
                return self._send(404, {"error": "not found"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def url(self):
        return "http://127.0.0.1:%d/?t=%s" % (self.port, self.token)

    def stop(self):
        try:
            self.httpd.shutdown()
        except Exception:
            pass
