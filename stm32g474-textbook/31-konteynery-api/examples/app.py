#!/usr/bin/env python3
"""Маленький HTTP-сервис для примера контейнера.

Отвечает на /health и /, пишет счётчик запросов в /app/data,
чтобы было видно: данные в томе переживают пересоздание
контейнера. Только стандартная библиотека.
"""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DATA = Path(os.environ.get("DATA_DIR", "/app/data"))
PORT = int(os.environ.get("PORT", "8080"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = b"ok"
        else:
            DATA.mkdir(parents=True, exist_ok=True)
            counter = DATA / "counter.txt"
            n = int(counter.read_text()) if counter.exists() else 0
            n += 1
            counter.write_text(str(n))
            body = f"requests: {n}\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # логи в stdout контейнера
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)


if __name__ == "__main__":
    print(f"listening on {PORT}, data {DATA}", flush=True)
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
