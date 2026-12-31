"""Extracción por patrones auditable y controles aritméticos; no usa servicios externos."""
from __future__ import annotations
from datetime import date
from decimal import Decimal, InvalidOperation
import re
import unicodedata

CENT = Decimal("0.01")
AMOUNT = r"([0-9][0-9.,]*)"
PATTERNS = {
    "supplier": r"^EMISOR\s*[:\-]\s*(.+?)\s*$",
    "tax_id": r"^RUC\s*[:\-]\s*([0-9]{11})\s*$",
    "number": r"^FACTURA\s*[:\-]\s*([A-Z0-9]{3,5})\s*[-–]\s*([0-9]{1,12})\s*$",
    "date": r"^FECHA\s*[:\-]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{2}/[0-9]{2}/[0-9]{4})\s*$",
    "subtotal": rf"^SUBTOTAL\s*[:\-]\s*(?:S/\.?\s*)?{AMOUNT}\s*$",
    "tax": rf"^IGV(?:\s*\(?18\s*%\)?)?\s*[:\-]\s*(?:S/\.?\s*)?{AMOUNT}\s*$",
    "total": rf"^TOTAL\s*[:\-]\s*(?:S/\.?\s*)?{AMOUNT}\s*$",
}


def normalized(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.upper()) if not unicodedata.combining(c))


def money(raw: str) -> Decimal:
    """Acepta 1,250.00, 1250.00, 1.250,00 y 1250,00; rechaza ambigüedad."""
    raw = raw.strip()
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{2}", raw):
        raw = raw.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{2}", raw):
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{2}", raw):
        raw = raw.replace(",", ".")
    elif not re.fullmatch(r"\d+(?:\.\d{2})?", raw):
        raise ValueError("Importe ambiguo")
    amount = Decimal(raw).quantize(CENT)
    if not Decimal("0") <= amount <= Decimal("99999999.99"):
        raise ValueError("Importe fuera de rango")
    return amount


def parse(text: str) -> tuple[dict, list[str]]:
    text = normalized(text)
    fields: dict = {}
    issues: list[str] = []
    labels = {"supplier": "Emisor", "tax_id": "RUC", "number": "Número de factura", "date": "Fecha", "subtotal": "Subtotal", "tax": "IGV", "total": "Total"}
    for key, pattern in PATTERNS.items():
        matches = [m.groups() if key == 'number' else m.group(1) for line in text.splitlines() if (m := re.fullmatch(pattern, line))]
        if len(matches) != 1:
            issues.append(f"{labels[key]}: {'no encontrado' if not matches else 'más de una coincidencia'}.")
            continue
        value = matches[0]
        try:
            if key == "number":
                series, sequence = value
                fields[key] = f"{series}-{int(sequence):06d}"
            elif key == "date":
                if "/" in value:
                    day, month, year = map(int, value.split("/"))
                    fields[key] = date(year, month, day).isoformat()
                else:
                    fields[key] = date.fromisoformat(value).isoformat()
            elif key in ("subtotal", "tax", "total"):
                fields[key] = int(money(value) * 100)
            else:
                if not value.strip():
                    raise ValueError('Campo vacío')
                fields[key] = value.strip()[:120]
        except (ValueError, InvalidOperation):
            issues.append(f"{labels[key]}: valor inválido.")
    if all(k in fields for k in ("subtotal", "tax", "total")):
        subtotal, tax, total = (fields[k] for k in ("subtotal", "tax", "total"))
        if subtotal + tax != total:
            issues.append("Subtotal + IGV no coincide con el total.")
        # Redondeo monetario a un céntimo, admite diferencia máxima de un céntimo.
        expected_tax = (subtotal * 18 + 50) // 100
        if abs(tax - expected_tax) > 1:
            issues.append("IGV distinto del 18 % esperado en esta plantilla de demostración.")
        if total <= 0:
            issues.append("El total debe ser positivo.")
    return fields, issues
