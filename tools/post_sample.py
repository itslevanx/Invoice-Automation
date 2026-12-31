"""Cliente local para probar la API o el webhook n8n sin subir datos reales."""
import argparse
import base64
import json
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080/api/invoices")
    parser.add_argument("--sample", choices=("valida", "escaneada", "duplicada", "revision"), default="valida")
    args = parser.parse_args()
    filename = "factura-" + args.sample + ".pdf"
    body = {"filename": filename, "pdf_base64": base64.b64encode((ROOT / "samples" / filename).read_bytes()).decode()}
    req = Request(args.url, data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=65) as response:
        print(json.dumps(json.load(response), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
