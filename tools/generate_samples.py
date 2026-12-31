"""Genera facturas sintéticas sin RUC o razón social de terceros."""
from pathlib import Path
from tempfile import TemporaryDirectory
import io

import pymupdf as fitz
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def invoice(path: Path, *, supplier: str, ruc: str, serial: str, subtotal: str, tax: str, total: str, note: str = ""):
    c = Canvas(str(path), pagesize=A4, invariant=True)
    w, h = A4
    c.setFillColor(colors.HexColor("#182A46"))
    c.roundRect(42, h - 145, w - 84, 103, 12, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 26)
    c.setFillColor(colors.white)
    c.drawString(62, h - 91, "FACTURA DE DEMOSTRACION")
    c.setFont("Helvetica", 13)
    c.drawString(62, h - 118, "Documento ficticio · Sin validez tributaria")
    c.setFillColor(colors.HexColor("#26364E"))
    c.setFont("Helvetica-Bold", 16)
    y = h - 205
    for line in [f"EMISOR: {supplier}", f"RUC: {ruc}", f"FACTURA: {serial}", "FECHA: 2026-12-15"]:
        c.drawString(62, y, line)
        y -= 32
    c.setStrokeColor(colors.HexColor("#D6DFEC"))
    c.line(62, y, w - 62, y)
    y -= 42
    c.setFont("Helvetica", 14)
    c.drawString(62, y, "Concepto: Servicio digital simulado")
    y -= 60
    c.setFont("Helvetica-Bold", 17)
    for line in [f"SUBTOTAL: S/ {subtotal}", f"IGV 18%: S/ {tax}", f"TOTAL: S/ {total}"]:
        c.drawString(62, y, line)
        y -= 37
    c.setFont("Helvetica", 10)
    c.drawString(62, 72, "Datos inventados exclusivamente para pruebas de software.")
    if note:
        c.drawString(62, 56, note)
    c.save()


def main():
    SAMPLES.mkdir(exist_ok=True)
    invoice(SAMPLES / "factura-valida.pdf", supplier="EMPRESA FICTICIA ALFA", ruc="00000000001", serial="F001-001001", subtotal="1250.00", tax="225.00", total="1475.00")
    # Diferente huella digital, misma identidad de factura.
    invoice(SAMPLES / "factura-duplicada.pdf", supplier="EMPRESA FICTICIA ALFA", ruc="00000000001", serial="F001-001001", subtotal="1250.00", tax="225.00", total="1475.00", note="Segunda copia generada para verificar deduplicacion.")
    invoice(SAMPLES / "factura-revision.pdf", supplier="EMPRESA FICTICIA BETA", ruc="00000000002", serial="F002-000042", subtotal="600.00", tax="108.00", total="700.00")
    with TemporaryDirectory() as temp:
        original = Path(temp) / "original.pdf"
        invoice(original, supplier="EMPRESA FICTICIA GAMMA", ruc="00000000003", serial="F003-000011", subtotal="950.00", tax="171.00", total="1121.00")
        with fitz.open(original) as source:
            pix = source[0].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            jpeg = io.BytesIO()
            im.save(jpeg, format="JPEG", quality=90)
            with fitz.open() as scanned:
                page = scanned.new_page(width=A4[0], height=A4[1])
                page.insert_image(page.rect, stream=jpeg.getvalue())
                scanned.save(SAMPLES / "factura-escaneada.pdf")
    print("Cuatro muestras generadas.")


if __name__ == "__main__":
    main()
