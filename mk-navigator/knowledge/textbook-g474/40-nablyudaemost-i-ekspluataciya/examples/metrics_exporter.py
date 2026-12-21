#!/usr/bin/env python3
"""Экспортёр метрик в текстовом формате Prometheus, чистый stdlib.

Запуск: python3 metrics_exporter.py [--port 9101] | --selftest
"""
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

class Metrics:
    def __init__(self):
        self.counters = {}
        self.gauges = {}
    def inc(self, name, labels=None, value=1):
        key = (name, tuple(sorted((labels or {}).items())))
        self.counters[key] = self.counters.get(key, 0) + value
    def set_gauge(self, name, value, labels=None):
        key = (name, tuple(sorted((labels or {}).items())))
        self.gauges[key] = value
    @staticmethod
    def _fmt(key, value):
        name, labels = key
        if labels:
            inner = ",".join(f'{k}="{v}"' for k, v in labels)
            return f"{name}{{{inner}}} {value}"
        return f"{name} {value}"
    def render(self):
        lines = []
        for key in sorted(self.counters):
            lines.append(self._fmt(key, self.counters[key]))
        for key in sorted(self.gauges):
            lines.append(self._fmt(key, self.gauges[key]))
        return "\n".join(lines) + "\n"

def selftest() -> int:
    m = Metrics()
    m.inc("http_requests_total", {"status": "200"})
    m.inc("http_requests_total", {"status": "200"})
    m.inc("errors_total", {"device": "SN-001"})
    m.set_gauge("queue_depth", 3)
    out = m.render()
    assert 'http_requests_total{status="200"} 2' in out
    assert 'errors_total{device="SN-001"} 1' in out
    assert "queue_depth 3" in out
    print("metrics_exporter selftest OK")
    return 0

def serve(port):
    m = Metrics(); m.set_gauge("up", 1)
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_response(404); self.end_headers(); return
            body = m.render().encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    HTTPServer(("127.0.0.1", port), H).serve_forever()

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 9101
    serve(port)
