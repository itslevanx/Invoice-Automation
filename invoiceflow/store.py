"""Registro SQLite: datos estructurados y trazabilidad, sin guardar PDF ni texto completo."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import sqlite3
from pathlib import Path


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.executescript("""
      CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY,
        supplier TEXT NOT NULL, tax_id TEXT NOT NULL,
        number TEXT NOT NULL, invoice_date TEXT NOT NULL,
        subtotal_cents INTEGER NOT NULL, tax_cents INTEGER NOT NULL,
        total_cents INTEGER NOT NULL,
        sha256 TEXT NOT NULL UNIQUE, method TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(tax_id, number)
      );
      CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, filename TEXT NOT NULL, sha256 TEXT,
        status TEXT NOT NULL CHECK(status IN ('approved','duplicate','review','rejected')),
        method TEXT, fields_json TEXT NOT NULL, issues_json TEXT NOT NULL,
        invoice_id INTEGER REFERENCES invoices(id), created_at TEXT NOT NULL
      );
    """)
    return conn


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record(path: Path, filename: str, digest: str | None, fields: dict, issues: list[str],
           method: str | None, *, rejected: bool = False) -> dict:
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        status = "rejected" if rejected else "review" if issues else "approved"
        invoice_id = None
        duplicate = None
        if not rejected and digest:
            duplicate = conn.execute("SELECT id FROM invoices WHERE sha256=?", (digest,)).fetchone()
            if duplicate is None and "tax_id" in fields and "number" in fields:
                duplicate = conn.execute("SELECT id FROM invoices WHERE tax_id=? AND number=?", (fields["tax_id"], fields["number"])).fetchone()
        if duplicate is not None:
            status, invoice_id = "duplicate", duplicate["id"]
            issues = [*issues, "Factura ya registrada: huella SHA-256 o combinación RUC y número."]
        elif status == "approved":
            cursor = conn.execute("""
                INSERT INTO invoices(supplier,tax_id,number,invoice_date,subtotal_cents,tax_cents,total_cents,sha256,method,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
            """, (fields["supplier"], fields["tax_id"], fields["number"], fields["date"],
                  fields["subtotal"], fields["tax"], fields["total"], digest, method, utc_now()))
            invoice_id = cursor.lastrowid
        cursor = conn.execute("""
            INSERT INTO events(filename,sha256,status,method,fields_json,issues_json,invoice_id,created_at)
            VALUES(?,?,?,?,?,?,?,?)
        """, (filename, digest, status, method, json.dumps(fields, ensure_ascii=False),
              json.dumps(issues, ensure_ascii=False), invoice_id, utc_now()))
        conn.commit()
        return {"event_id": cursor.lastrowid, "status": status, "fields": fields,
                "issues": issues, "invoice_id": invoice_id, "method": method}
    finally:
        conn.close()


def dashboard(path: Path) -> dict:
    conn = connect(path)
    try:
        summary = dict(conn.execute("""
            SELECT COUNT(*) AS invoices, COALESCE(SUM(total_cents),0) AS total_cents FROM invoices
        """).fetchone())
        statuses = {r["status"]: r["n"] for r in conn.execute("SELECT status,COUNT(*) AS n FROM events GROUP BY status")}
        summary.update({s: statuses.get(s, 0) for s in ("approved", "duplicate", "review", "rejected")})
        events = []
        for row in conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 40"):
            item = dict(row)
            item["fields"] = json.loads(item.pop("fields_json"))
            item["issues"] = json.loads(item.pop("issues_json"))
            events.append(item)
        return {"summary": summary, "events": events}
    finally:
        conn.close()
