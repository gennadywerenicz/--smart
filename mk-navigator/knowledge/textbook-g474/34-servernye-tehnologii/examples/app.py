#!/usr/bin/env python3
"""Маленькое приложение для модуля 34: /health, /api/time, статика-текст.

Чистая стандартная библиотека, слушает только 127.0.0.1: наружу его
выставляет nginx обратным прокси (см. nginx-site.conf рядом).
Запуск: python3 app.py [--port 8000]; проверка: python3 app.py --selftest
Идея: Геннадий Веренич, реализация: Muse.
"""
import argparse
import json
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

START = time.time()
VERSION = "1.0"


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, json.dumps({
                "status": "ok", "version": VERSION,
                "uptime_s": round(time.time() - START, 1)}))
        elif self.path == "/api/time":
            self._send(200, json.dumps({"unix": int(time.time())}))
        elif self.path in ("/", "/index.html"):
            self._send(200, "<h1>myapp</h1><p>alive</p>\n", "text/html")
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def log_message(self, fmt, *args):  # лог в stderr -> journald
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


def serve(port):
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"myapp {VERSION} on 127.0.0.1:{port}", flush=True)
    srv.serve_forever()


def selftest():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    checks = []
    def get(path):
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    code, body = get("/health")
    checks.append(("health 200 + ok", code == 200 and '"ok"' in body))
    code, body = get("/api/time")
    checks.append(("api/time unix", code == 200 and "unix" in body))
    code, _ = get("/nope")
    checks.append(("404 на чужой путь", code == 404))
    code, body = get("/")
    checks.append(("index html", code == 200 and "myapp" in body))
    srv.shutdown()
    ok = all(v for _, v in checks)
    for name, v in checks:
        print(("OK  " if v else "FAIL"), name)
    print("selftest:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    sys.exit(selftest() if a.selftest else serve(a.port))
