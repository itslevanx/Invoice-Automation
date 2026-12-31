# Invoice Automation · InvoiceFlow

**Demostración de automatización documental local.** Una factura PDF pasa de un archivo no estructurado a un registro persistente y trazable. El sistema extrae texto, utiliza reconocimiento óptico de caracteres si la factura es escaneada, aplica reglas de validación y evita registrar facturas duplicadas.

## Qué hace

- Extrae texto de archivos PDF con PyMuPDF; aplica OCR local con Tesseract cuando una página no ofrece texto suficiente.
- Identifica emisor, RUC, número de factura, fecha, subtotal, IGV y total mediante patrones verificables.
- Comprueba aritmética monetaria en céntimos enteros e IGV esperado del 18 % para la plantilla de demostración.
- Previene duplicados por SHA-256 y por RUC + número normalizado; una transacción SQLite evita registrar el mismo documento dos veces.
- Conserva un historial de eventos (válida, revisión, duplicada, rechazada), con los campos extraídos, método y motivos; **no** guarda el PDF ni el texto completo.
- Presenta un panel web adaptable con ingreso por arrastre, procesamiento de ejemplos sintéticos, indicadores y filtro de actividad.
- Proporciona una API JSON y un flujo de n8n que puede reenviar solicitudes a esa API en un equipo local.

No requiere Supabase, cuentas de terceros, ni APIs de pago.

## Arquitectura

```mermaid
flowchart LR
  A[PDF o webhook n8n] --> B[API HTTP local]
  B --> C[Extracción aislada]
  C --> D{¿Texto nativo?}
  D -->|Sí| E[PyMuPDF]
  D -->|No| F[OCR Tesseract]
  E --> G[Parser y validación]
  F --> G
  G --> H{¿Duplicado o inconsistente?}
  H -->|Válida| I[(SQLite: facturas)]
  H -->|Revisión / duplicada / rechazada| J[(SQLite: eventos)]
  I --> J
  J --> K[Panel de actividad]
```

## Instalación

Requiere **Python 3.10 o posterior** (en macOS, por ejemplo, `brew install python@3.12` y usa `python3.12 -m venv .venv`). Para OCR necesita el ejecutable gratuito Tesseract instalado y disponible en PATH con el idioma inglés (las etiquetas de las muestras no tienen tildes). En macOS con Homebrew: `brew install tesseract`. En Debian/Ubuntu: `sudo apt install tesseract-ocr`. Para Windows, usa una instalación de Tesseract compatible con tu sistema y agrega su directorio a PATH.

```bash
python -m venv .venv
source .venv/bin/activate  # macOS/Linux; en PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Abre **http://127.0.0.1:8080/**. El servidor está limitado a la interfaz local. Usa `python app.py --port 8090 --database runtime/demo.sqlite` para una base y puerto separados. Si no tienes Tesseract, los PDF con texto nativo siguen funcionando, pero los escaneados se rechazan de manera explícita.

### Alternativa con Docker Desktop

En macOS (Apple Silicon incluido), Windows o Linux con Docker:

```bash
docker compose up --build
```

Abre http://127.0.0.1:8080/. El contenedor incorpora Python y Tesseract, ejecuta sin privilegios de root y persiste SQLite en un volumen. El puerto se publica exclusivamente en loopback. No uses `--bind 0.0.0.0` directamente fuera de un contenedor protegido. Compilación, arranque y OCR verificados en Docker Desktop sobre Mac Apple Silicon con PyMuPDF 1.28.2.

### Demostración reproducible

1. En la interfaz pulsa **Válida**: registra S/ 1,475.00.
2. Pulsa **Escaneada**: registra S/ 1,121.00 mediante OCR.
3. Pulsa **Por revisar**: detecta un total que no coincide con subtotal + IGV, sin registrar una factura válida.
4. Pulsa **Duplicada**: encuentra el RUC y número de la primera factura, incluso aunque el archivo tenga otra huella SHA-256.

El panel mostrará dos facturas válidas y un total de **S/ 2,596.00**, un caso por revisar y un duplicado. Si vuelves a procesar la misma factura, aumenta el historial pero no el monto acumulado. Estos escenarios son ejemplos construidos, no métricas de rendimiento de un conjunto externo.

Todos los PDF son ficticios y se incluyen en `samples/`. Para regenerarlos:

```bash
python -m pip install -r requirements-dev.txt
python tools/generate_samples.py
```

## API local

| Ruta | Método | Descripción |
| --- | --- | --- |
| `/api/dashboard` | GET | Totales y hasta 40 eventos recientes |
| `/api/invoices` | POST | Analiza un PDF y registra su resultado |
| `/` | GET | Panel web |

El cuerpo de POST es JSON: `{"filename":"factura.pdf","pdf_base64":"contenido en Base64"}`. Devuelve `status`, `fields`, `issues`, `method`, `event_id` e `invoice_id` (nulo salvo factura registrada o duplicada). Los importes devueltos son céntimos enteros. Ejemplo de envío sin intervención gráfica:

```bash
python tools/post_sample.py --sample valida
python tools/post_sample.py --sample duplicada
```

**Estados de negocio:** `approved` (registrada), `review` (requiere revisión), `duplicate` (ya registrada), `rejected` (archivo no procesable). Los cuatro son resultados de procesamiento; los errores de solicitud devuelven HTTP 4xx.

### Integración opcional n8n

En una instalación local de n8n (no expuesta a Internet), importa `n8n/invoiceflow-webhook.json`. Está diseñado para un n8n que se ejecuta en el mismo host que Python, sin contenedor ni proxy. El flujo recibe el mismo JSON que la API, llama al motor de Python y devuelve su resultado. En n8n, selecciona **Listen for test event** en el nodo de webhook y ejecuta:

```bash
python tools/post_sample.py --url http://127.0.0.1:5678/webhook-test/invoiceflow
```

La API y el flujo Docker opcional se verificaron con n8n 2.46.4: una factura ficticia repetida devolvió el estado `duplicate` desde el webhook hasta SQLite. El flujo para instalación nativa conserva su URL de loopback. No actives un webhook público sin autenticación y límites de red; no se requiere publicar el motor.

### Variante n8n con Docker (opcional)

Usa `n8n/invoiceflow-docker-webhook.json` en un n8n conectado a la misma red Docker que `invoiceflow`. El nodo HTTP llama a `http://invoiceflow:8080/api/invoices` e incluye el Host local esperado, sin ampliar los hosts permitidos de la API. Ejemplo aislado, sin servicios de pago (en la carpeta del repositorio):

```bash
docker compose -p invoiceflow-demo up -d --build --wait
docker run --rm --network none --entrypoint n8n -v invoiceflow-demo-n8n:/home/node/.n8n -v "$PWD/n8n:/flows:ro" -e N8N_DIAGNOSTICS_ENABLED=false docker.n8n.io/n8nio/n8n:2.46.4 import:workflow --input=/flows/invoiceflow-docker-webhook.json
docker run --rm --network none --entrypoint n8n -v invoiceflow-demo-n8n:/home/node/.n8n -e N8N_DIAGNOSTICS_ENABLED=false docker.n8n.io/n8nio/n8n:2.46.4 publish:workflow --id=InvoiceFlowLocal2027
docker run -d --name invoiceflow-demo-n8n --network invoiceflow-demo_default -p 127.0.0.1:5679:5678 -v invoiceflow-demo-n8n:/home/node/.n8n -e N8N_DIAGNOSTICS_ENABLED=false -e N8N_VERSION_NOTIFICATIONS_ENABLED=false -e N8N_TEMPLATES_ENABLED=false -e N8N_HOST=localhost -e N8N_PROTOCOL=http docker.n8n.io/n8nio/n8n:2.46.4
python3 tools/post_sample.py --url http://127.0.0.1:5679/webhook/invoiceflow --sample valida
docker stop invoiceflow-demo-n8n
```

La creación/importación anterior se hace una sola vez; para una sesión posterior usa `docker start invoiceflow-demo-n8n` y `docker stop invoiceflow-demo-n8n` al terminar. Utiliza solo la instancia local. No compartas ni publiques el volumen de n8n ni el de facturas.

## Captura real

![Interfaz local tras procesar las cuatro muestras](docs/dashboard.jpg)

[Captura móvil](docs/mobile.jpg).

## Pruebas

```bash
python -m unittest discover -s tests -v
```

Se prueban extracción de texto, OCR de PDF escaneado, deduplicación exacta y lógica, persistencia, importes, errores de formato y fecha, PDF corrupto, límites de páginas, PDF con contraseña, API HTTP real, origen y host y rutas no permitidas. El caso OCR se omite si Tesseract no está instalado.

### Prueba opcional de interfaz

Para ejecutar el flujo real con navegador Chromium y generar capturas de escritorio/móvil en `docs/`:

```bash
python -m pip install playwright
python -m playwright install chromium
python tools/smoke_browser.py
```

Si ya hay un navegador Chromium compatible, establece `CHROMIUM_PATH` con su ruta absoluta. El script utiliza una base de datos de pruebas temporal independiente y requiere Tesseract. 

## Alcance y seguridad

Este es un **prototipo de portafolio**, no software de homologación tributaria ni producto financiero listo para producción. Fue diseñado para documentos sintéticos con una plantilla concreta. RUC solo significa un identificador de 11 dígitos dentro del ejercicio: no se consulta SUNAT ni se verifica la existencia de una empresa. Se rechazan formatos monetarios ambiguos y se controlan montos máximos, tamaño del archivo (8 MiB), firma PDF, páginas (4), dimensiones, resolución OCR, longitud de texto y tiempos de procesamiento. El extractor usa un subprocess con timeout; en Linux dentro de Docker limita memoria virtual y CPU, además del límite de memoria del contenedor. No sustituye antimalware ni aislamiento de producción. Un PDF no se ejecuta ni se sirve de vuelta al navegador; solo los ejemplos incluidos son descargables.

El servidor local no tiene autenticación multiusuario ni protección antivirus; una firma PDF válida no garantiza que un archivo sea inocuo. No lo uses con documentos reales o confidenciales sin una revisión de seguridad, cifrado de almacenamiento, sandbox robusto, limpieza y controles de acceso. El operador debe revisar los resultados y excepciones. En documentos reales, el IGV puede excluirse, variar por régimen o requerir otro tratamiento; la regla aquí corresponde solo a las muestras. El OCR puede equivocarse y no se afirma una tasa de exactitud general.

## Organización del código

| Carpeta / archivo | Propósito |
| --- | --- |
| `invoiceflow/` | Extracción, parser, servicio y persistencia |
| `app.py` | Servidor HTTP, límites de solicitud y API |
| `ui/` | Panel web |
| `samples/` | Cuatro documentos de prueba |
| `tools/` | Generación y cliente de muestras |
| `tests/` | Pruebas unitarias e integración |
| `n8n/` | Flujo de integración local opcional |

Proyecto de portafolio de Leonardo Sullón. Los datos de muestra se incluyen únicamente para fines de demostración.
