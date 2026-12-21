#!/usr/bin/env python3
"""Stdlib-сервер дашборда: статика + JSON API с демо-данными.

Запуск: python3 server.py   -> http://127.0.0.1:8765/
Проверка без сети: python3 server.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
          "/manifest.webmanifest": ("manifest.webmanifest",
                                    "application/manifest+json"),
          "/icon-192.png": ("icon-192.png", "image/png"),
          "/icon-512.png": ("icon-512.png", "image/png")}


def demo_state(now=None):
    """Состояние как из контракта модуля 35: значение + время события +
    качество. Один узел специально 'молчит' - дашборд обязан это показать."""
    now = int(now if now is not None else time.time())
    return {
        "server_ts": now,
        "nodes": [
            {"id": "node-01", "name": "Теплица", "temp_c_x10": 235,
             "soil_pct": 41, "battery_mv": 3910, "ts": now - 120,
             "quality": "ok"},
            {"id": "node-02", "name": "Периметр, ворота", "temp_c_x10": 112,
             "soil_pct": None, "battery_mv": 3705, "ts": now - 900,
             "quality": "stale"},
            {"id": "node-03", "name": "Колодец", "temp_c_x10": None,
             "soil_pct": None, "battery_mv": None, "ts": now - 21600,
             "quality": "fault"},
        ],
    }


def handle_command(body):
    """Команда идемпотентна по форме: 'установи порог', а не 'увеличь'.
    Ответ честный: применится при сеансе узла, а не 'готово'."""
    try:
        cmd = json.loads(body)
    except (ValueError, TypeError):
        return 400, {"ok": False, "error": "bad json"}
    if cmd.get("type") != "set_threshold" or "value" not in cmd:
        return 400, {"ok": False, "error": "unknown command"}
    return 200, {"ok": True, "status": "queued",
                 "message": "принято базой, применится при следующем "
                            "сеансе узла (до 15 мин)",
                 "value": cmd["value"]}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        # sw.js нельзя кэшировать по HTTP, иначе новая версия не заметится
        if self.path == "/sw.js":
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/state":
            data = json.dumps(demo_state()).encode()
            return self._send(200, data, "application/json")
        if self.path in STATIC:
            name, ctype = STATIC[self.path]
            f = HERE / name
            if f.exists():
                return self._send(200, f.read_bytes(), ctype)
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if self.path != "/api/command":
            return self._send(404, b"not found", "text/plain")
        length = int(self.headers.get("Content-Length", 0))
        code, obj = handle_command(self.rfile.read(length))
        self._send(code, json.dumps(obj).encode(), "application/json")

    def log_message(self, *args):
        pass


def selftest():
    s = demo_state(now=1_700_000_000)
    assert s["nodes"][0]["temp_c_x10"] == 235
    assert s["nodes"][2]["quality"] == "fault"
    assert s["nodes"][2]["temp_c_x10"] is None  # нет данных != 0
    code, obj = handle_command(b'{"type":"set_threshold","value":35}')
    assert code == 200 and obj["status"] == "queued"
    assert handle_command(b'{"type":"increment"}')[0] == 400
    assert handle_command(b'not json')[0] == 400
    for name, _ in STATIC.values():
        assert (HERE / name).exists(), f"missing static {name}"
    print("server selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print("http://127.0.0.1:8765/  (Ctrl+C - стоп)")
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
