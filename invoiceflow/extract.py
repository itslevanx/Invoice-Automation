"""Extractor aislado: texto nativo y OCR local (Tesseract)."""
from __future__ import annotations
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf as fitz

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 4
MAX_TEXT = 100_000
MAX_OCR_PIXELS = 4_000_000


class ExtractionError(Exception):
    """El documento no puede procesarse de forma segura."""


def extract_pdf(path: Path) -> tuple[str, str]:
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ExtractionError("PDF vacío o mayor de 8 MB.")
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise ExtractionError("El archivo no tiene firma PDF.")
    try:
        document = fitz.open(str(path), filetype="pdf")
    except Exception as exc:
        raise ExtractionError("PDF dañado o ilegible.") from exc
    pages: list[str] = []
    used_ocr = False
    try:
        if document.needs_pass:
            raise ExtractionError("No se aceptan PDF protegidos con contraseña.")
        if not 1 <= document.page_count <= MAX_PAGES:
            raise ExtractionError("Se admiten de 1 a 4 páginas.")
        for page in document:
            native = page.get_text("text")
            if len("".join(c for c in native if c.isalnum())) >= 40:
                pages.append(native)
            else:
                if not shutil.which("tesseract"):
                    raise ExtractionError("Se requiere Tesseract para documentos escaneados.")
                w, h = page.rect.width, page.rect.height
                if not 0 < w <= 6000 or not 0 < h <= 6000:
                    raise ExtractionError("Dimensiones de página no admitidas.")
                scale = min(2.5, (MAX_OCR_PIXELS / (w * h)) ** .5)
                with tempfile.TemporaryDirectory(prefix="invoice-ocr-") as temp:
                    image = str(Path(temp) / "page.png")
                    page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).save(image)
                    try:
                        result = subprocess.run(
                            ["tesseract", image, "stdout", "-l", "eng", "--psm", "6"],
                            capture_output=True, text=True, timeout=12, check=True,
                        )
                    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
                        raise ExtractionError("El OCR no pudo completar la página.") from exc
                pages.append(result.stdout)
                used_ocr = True
            if sum(map(len, pages)) > MAX_TEXT:
                raise ExtractionError("El documento tiene demasiado texto.")
    finally:
        document.close()
    return "\n".join(pages), ("OCR local" if used_ocr else "Texto PDF")


def main() -> int:
    try:
        if sys.platform.startswith("linux"):
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
            resource.setrlimit(resource.RLIMIT_CPU, (45, 45))
        text, method = extract_pdf(Path(sys.argv[1]))
        print(json.dumps({"text": text, "method": method}, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"error": str(exc) if isinstance(exc, ExtractionError) else "PDF no procesable."}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
