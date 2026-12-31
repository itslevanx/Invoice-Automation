from __future__ import annotations
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .extract import MAX_BYTES
from .parser import parse
from .store import record

ROOT = Path(__file__).resolve().parent.parent


def ingest(db: Path, filename: str, payload: bytes) -> dict:
    # El nombre nunca se utiliza para resolver rutas de disco.
    filename = re.sub(r"[^\w.\- ]", "_", filename, flags=re.UNICODE)[-120:] or "documento.pdf"
    digest = hashlib.sha256(payload).hexdigest()
    if not filename.lower().endswith(".pdf") or not payload.startswith(b"%PDF-") or not 0 < len(payload) <= MAX_BYTES:
        return record(db, filename, digest, {}, ["Solo PDF válido de hasta 8 MB."], None, rejected=True)
    with tempfile.TemporaryDirectory(prefix="invoiceflow-") as temp:
        source = Path(temp) / "source.pdf"
        source.write_bytes(payload)
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "invoiceflow.extract", str(source)],
                cwd=ROOT, capture_output=True, text=True, timeout=55, check=False,
            )
            result = json.loads(completed.stdout)
        except subprocess.TimeoutExpired:
            return record(db, filename, digest, {}, ["Tiempo máximo de extracción agotado."], None, rejected=True)
        except (ValueError, OSError):
            return record(db, filename, digest, {}, ["No se pudo leer el PDF."], None, rejected=True)
    if completed.returncode != 0 or "error" in result:
        return record(db, filename, digest, {}, [result.get("error", "PDF no procesable.")], None, rejected=True)
    fields, issues = parse(result["text"])
    return record(db, filename, digest, fields, issues, result["method"])
