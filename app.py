#!/usr/bin/env python3
"""Servidor local HTTP de InvoiceFlow. Sin framework ni conexión externa."""
from __future__ import annotations

import argparse
import base64
import binascii
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from urllib.parse import urlsplit

from invoiceflow.extract import MAX_BYTES
from invoiceflow.service import ingest
from invoiceflow.store import dashboard

ROOT = Path(__file__).resolve().parent
MAX_REQUEST = ((MAX_BYTES + 2) // 3) * 4 + 4096
SAMPLES = {
    "valida": "factura-valida.pdf",
    "escaneada": "factura-escaneada.pdf",
    "revision": "factura-revision.pdf",
    "duplicada": "factura-duplicada.pdf",
}
STATIC = {"/": ("ui/index.html", "text/html; charset=utf-8"),
          "/app.css": ("ui/app.css", "text/css; charset=utf-8"),
          "/app.js": ("ui/app.js", "text/javascript; charset=utf-8")}


def handler(db: Path, port: int):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(10)
            super().setup()

        def respond(self, code: int, body: bytes, content_type: str, **headers):
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            for key, value in headers.items():
                self.send_header(key.replace("_", "-"), value)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def json(self, code: int, data: dict):
            self.respond(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def authorized(self) -> bool:
            if self.headers.get("Host") not in allowed_hosts:
                self.json(403, {"error": "Solo se admite acceso local."})
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in allowed_origins:
                self.json(403, {"error": "Origen no autorizado."})
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            route = urlsplit(self.path).path
            if route in STATIC:
                name, content_type = STATIC[route]
                self.respond(200, (ROOT / name).read_bytes(), content_type)
            elif route == "/api/dashboard":
                self.json(200, dashboard(db))
            elif route.startswith("/samples/") and route[9:] in SAMPLES:
                name = SAMPLES[route[9:]]
                self.respond(200, (ROOT / "samples" / name).read_bytes(), "application/pdf",
                             Content_Disposition=f'attachment; filename="{name}"')
            else:
                self.json(404, {"error": "Ruta no encontrada."})

        def do_POST(self):
            if not self.authorized():
                return
            route = urlsplit(self.path).path
            if route != "/api/invoices":
                self.json(404, {"error": "Ruta no encontrada."})
                return
            if self.headers.get_content_type() != "application/json":
                self.json(415, {"error": "Usa application/json."})
                return
            try:
                length = int(self.headers["Content-Length"])
                if not 0 < length <= MAX_REQUEST:
                    self.json(413, {"error": "Solicitud demasiado grande."})
                    return
                self.connection.settimeout(10)
                body = json.loads(self.rfile.read(length))
                filename = body["filename"]
                if not isinstance(filename, str) or not isinstance(body["pdf_base64"], str):
                    raise ValueError
                raw = base64.b64decode(body["pdf_base64"], validate=True)
            except (ValueError, TypeError, KeyError, binascii.Error, TimeoutError, UnicodeDecodeError):
                self.json(400, {"error": "Solicitud JSON o base64 inválida."})
                return
            if len(raw) > MAX_BYTES:
                self.json(413, {"error": "Solo PDF de hasta 8 MB."})
                return
            self.json(200, ingest(db, filename, raw))
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--bind", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1", help="0.0.0.0 solo para contenedores con puerto publicado en loopback")
    parser.add_argument("--database", type=Path, default=ROOT / "runtime" / "invoices.sqlite")
    args = parser.parse_args()
    server = HTTPServer((args.bind, args.port), handler(args.database, args.port))
    print(f"InvoiceFlow · http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
