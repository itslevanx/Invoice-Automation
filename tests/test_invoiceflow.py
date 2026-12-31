from pathlib import Path
import tempfile
import unittest

import pymupdf as fitz

from invoiceflow.parser import money, parse
from invoiceflow.service import ingest
from invoiceflow.store import dashboard
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "test.sqlite"

    def sample(self, name):
        path = ROOT / "samples" / name
        return ingest(self.db, name, path.read_bytes())

    def test_valid_invoice(self):
        out = self.sample("factura-valida.pdf")
        self.assertEqual(out["status"], "approved", out)
        self.assertEqual(out["fields"]["number"], "F001-001001")
        self.assertEqual(out["fields"]["total"], 147500)
        self.assertEqual(out["method"], "Texto PDF")
        self.assertEqual(dashboard(self.db)["summary"]["total_cents"], 147500)

    def test_scanned_ocr(self):
        import shutil
        if not shutil.which("tesseract"):
            self.skipTest("Tesseract no instalado")
        out = self.sample("factura-escaneada.pdf")
        self.assertEqual(out["status"], "approved", out)
        self.assertEqual(out["fields"]["total"], 112100)
        self.assertEqual(out["method"], "OCR local")

    def test_duplicate_same_hash_and_identity(self):
        self.sample("factura-valida.pdf")
        exact = self.sample("factura-valida.pdf")
        logical = self.sample("factura-duplicada.pdf")
        self.assertEqual(exact["status"], "duplicate")
        self.assertEqual(logical["status"], "duplicate")
        stats = dashboard(self.db)["summary"]
        self.assertEqual(stats["invoices"], 1)
        self.assertEqual(stats["duplicate"], 2)
        self.assertEqual(stats["total_cents"], 147500)

    def test_invalid_total_requires_review(self):
        out = self.sample("factura-revision.pdf")
        self.assertEqual(out["status"], "review", out)
        self.assertIn("Subtotal + IGV", " ".join(out["issues"]))
        self.assertEqual(dashboard(self.db)["summary"]["invoices"], 0)

    def test_masquerading_file_rejected(self):
        out = ingest(self.db, "../../malicioso.pdf", b"Not a real PDF")
        self.assertEqual(out["status"], "rejected")
        self.assertEqual(dashboard(self.db)["summary"]["rejected"], 1)

    def test_fake_pdf_header_rejected(self):
        out = ingest(self.db, "falso.pdf", b"%PDF-1.7 bogus")
        self.assertEqual(out["status"], "rejected")

    def test_max_pages(self):
        with fitz.open() as doc:
            for _ in range(5):
                doc.new_page()
            data = doc.tobytes()
        out = ingest(self.db, "cinco.pdf", data)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("4 páginas", out["issues"][0])

    def test_password_rejected(self):
        with fitz.open() as doc:
            doc.new_page()
            data = doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="demo", owner_pw="demo")
        out = ingest(self.db, "protegido.pdf", data)
        self.assertEqual(out["status"], "rejected")

    def test_persistence_between_connections(self):
        out = self.sample("factura-valida.pdf")
        db = dashboard(self.db)
        self.assertEqual(db["events"][0]["invoice_id"], out["invoice_id"])
        self.assertEqual(db["events"][0]["fields"]["total"], 147500)
        self.assertNotIn("raw_text", db["events"][0])


class ParserTests(unittest.TestCase):
    def test_number_formats(self):
        for value in ("1,250.00", "1250.00", "1.250,00", "1250,00", "1250"):
            self.assertEqual(money(value), Decimal("1250.00"))
        for value in ("1,250", "12.34.56", "1,250.0", "-20"):
            with self.assertRaises(ValueError):
                money(value)

    def test_missing_and_multiple_fields(self):
        fields, issues = parse("FACTURA: F001-001001\nTOTAL: 50.00\nTOTAL: 55.00")
        self.assertGreater(len(issues), 1)
        self.assertNotIn("total", fields)

    def test_blank_supplier_does_not_consume_next_line(self):
        fields, issues = parse("EMISOR: \nRUC: 00000000001\nFACTURA: F001-1\nFECHA: 2026-12-31\nSUBTOTAL: 100.00\nIGV: 18.00\nTOTAL: 118.00")
        self.assertNotIn("supplier", fields)
        self.assertIn("Emisor", " ".join(issues))

    def test_invalid_dates(self):
        fields, issues = parse("FECHA: 2026-02-30")
        self.assertNotIn("date", fields)
        self.assertIn("Fecha: valor inválido.", issues)


if __name__ == "__main__":
    unittest.main()
