"""Prueba de integración con el servidor HTTP real."""
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import base64
from http.server import HTTPServer
import json
import unittest

from app import handler

ROOT = Path(__file__).resolve().parents[1]


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.server = HTTPServer(("127.0.0.1", 0), None)
        self.port = self.server.server_port
        self.server.RequestHandlerClass = handler(Path(self.temp.name) / "http.sqlite", self.port)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            if isinstance(body, dict):
                body = json.dumps(body)
            conn.request(method, path, body, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_dashboard_static_assets(self):
        for path, expected in (("/", "text/html"), ("/app.js", "text/javascript"), ("/app.css", "text/css")):
            status, headers, body = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertTrue(headers["Content-Type"].startswith(expected))
            self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
            self.assertTrue(body)

    def test_same_origin_and_pipeline(self):
        data = {"filename": "factura-valida.pdf", "pdf_base64": base64.b64encode((ROOT / "samples" / "factura-valida.pdf").read_bytes()).decode()}
        headers = {"Content-Type":"application/json","Origin":f"http://127.0.0.1:{self.port}"}
        status, _, body = self.request("POST", "/api/invoices", data, headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "approved")
        status, _, body = self.request("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["summary"]["total_cents"], 147500)

    def test_foreign_origin_and_host_denied(self):
        status, _, _ = self.request("POST", "/api/invoices", {}, {"Content-Type":"application/json", "Origin":"https://externo.example"})
        self.assertEqual(status, 403)
        status, _, _ = self.request("GET", "/api/dashboard", headers={"Host":"externo.example"})
        self.assertEqual(status, 403)

    def test_invalid_body_type(self):
        status, _, _ = self.request("POST", "/api/invoices", b"bad", {"Content-Type":"text/plain"})
        self.assertEqual(status, 415)
        status, _, _ = self.request("POST", "/api/invoices", {"filename":"sample.pdf", "pdf_base64":"*!"}, {"Content-Type":"application/json"})
        self.assertEqual(status, 400)

    def test_path_traversal_and_unlisted_data_denied(self):
        for url in ("/samples/../../app.py", "/runtime/invoices.sqlite", "/app.py"):
            self.assertEqual(self.request("GET",url)[0],404)


if __name__ == "__main__":
    unittest.main()
