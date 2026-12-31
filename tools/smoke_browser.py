"""Prueba opcional del panel en Chromium y capturas reproducibles."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from http.server import HTTPServer
import os
import sys

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import handler


def main():
    with TemporaryDirectory() as temp:
        server = HTTPServer(("127.0.0.1", 0), None)
        port = server.server_port
        server.RequestHandlerClass = handler(Path(temp) / "ui.sqlite", port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                options = {"headless": True}
                if os.environ.get("CHROMIUM_PATH"):
                    options["executable_path"] = os.environ["CHROMIUM_PATH"]
                browser = p.chromium.launch(**options)
                page = browser.new_page(viewport={"width":1440,"height":970}, device_scale_factor=1)
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(f"http://127.0.0.1:{port}/")
                expect(page.get_by_role("heading", name="Centro de procesamiento.")).to_be_visible()
                for sample, status in [("Válida","Válida"),("Escaneada","Válida"),("Por revisar","Revisión"),("Duplicada","Duplicada")]:
                    button = page.get_by_role("button", name=sample, exact=False)
                    button.click()
                    expect(button).to_be_enabled(timeout=60000)
                    expect(page.locator("#progress")).to_have_text("Procesamiento finalizado: "+status+".", timeout=60000)
                expect(page.locator("#metric-invoices")).to_have_text("2")
                expect(page.locator("#metric-total")).to_have_text("S/ 2,596.00")
                expect(page.locator("#metric-review")).to_have_text("1")
                expect(page.locator("#metric-duplicate")).to_have_text("1")
                expect(page.locator("#history-rows tr")).to_have_count(4)
                page.select_option("#status-filter","review")
                expect(page.locator("#history-rows tr")).to_have_count(1)
                page.locator("#history-rows button").click()
                expect(page.locator("#result-status")).to_have_text("Revisión")
                page.select_option("#status-filter","")
                page.locator("#history-rows button").filter(has_text="factura-escaneada.pdf").click()
                expect(page.locator("#result-method")).to_have_text("OCR local")
                expect(page.locator("#result-status")).to_have_text("Válida")
                page.reload()
                expect(page.locator("#metric-invoices")).to_have_text("2")
                page.locator("#history-rows button").filter(has_text="factura-escaneada.pdf").click()
                expect(page.locator("#result-method")).to_have_text("OCR local")
                assert not errors, errors
                assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
                (ROOT/"docs").mkdir(exist_ok=True)
                page.screenshot(path=str(ROOT/"docs"/"dashboard.png"),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
                page.screenshot(path=str(ROOT/"docs"/"mobile.png"),full_page=True)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
    print("Prueba Chromium terminada: 4 escenarios, filtro, persistencia y vista móvil.")


if __name__ == "__main__":
    main()
