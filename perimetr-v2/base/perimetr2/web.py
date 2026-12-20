"""Минимальный веб-интерфейс базы: статус, снимки, архив.

Слушает по умолчанию только localhost; снаружи — через Tailscale.
Токен из конфига обязателен, если задан: ?token=... или заголовок.
"""
import html
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .archive import free_gb, list_segments


def make_handler(cfg, state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _authorized(self, query):
            token = cfg.get("web_token") or ""
            if not token:
                return True
            given = (parse_qs(query).get("token") or [""])[0]
            return given == token or self.headers.get("X-Token") == token

        def do_GET(self):
            parsed = urlparse(self.path)
            if not self._authorized(parsed.query):
                return self._send(403, "нет доступа", "text/plain; charset=utf-8")
            if parsed.path == "/api/status":
                return self._send(200, json.dumps(state.status(), ensure_ascii=False),
                                  "application/json; charset=utf-8")
            if parsed.path == "/":
                return self._send(200, self._index(), "text/html; charset=utf-8")
            return self._send(404, "нет такого", "text/plain; charset=utf-8")

        def _index(self):
            st = state.status()
            rows = "".join(
                f"<tr><td>{html.escape(c['name'])}</td>"
                f"<td>{'пишет' if c['recording'] else 'нет потока'}</td></tr>"
                for c in st["cameras"])
            segs = list_segments(cfg["archive_dir"])[-20:][::-1]
            seg_rows = "".join(
                f"<tr><td>{html.escape(os.path.relpath(p, cfg['archive_dir']))}</td>"
                f"<td>{size // 1048576} МБ</td></tr>"
                for _m, p, size in segs)
            return ("<!doctype html><html lang=ru><meta charset=utf-8>"
                    "<title>ПЕРИМЕТР v2</title>"
                    "<h1>ПЕРИМЕТР v2</h1>"
                    f"<p>Охрана: {'включена' if st['armed'] else 'выключена'}; "
                    f"свободно на диске архива: {free_gb(cfg['archive_dir']):.0f} ГБ</p>"
                    f"<table>{rows}</table><h2>Свежие сегменты</h2>"
                    f"<table>{seg_rows}</table></html>")

        def _send(self, code, body, ctype):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler


def serve(cfg, state):
    server = ThreadingHTTPServer((cfg["web_host"], cfg["web_port"]),
                                 make_handler(cfg, state))
    server.daemon_threads = True
    return server
