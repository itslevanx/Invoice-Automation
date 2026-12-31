FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_THREAD_LIMIT=2
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 appuser
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=appuser:appuser app.py /app/
COPY --chown=appuser:appuser invoiceflow/ /app/invoiceflow/
COPY --chown=appuser:appuser ui/ /app/ui/
COPY --chown=appuser:appuser samples/ /app/samples/
RUN mkdir -p /app/runtime && chown appuser:appuser /app/runtime
USER appuser
EXPOSE 8080
CMD ["python", "app.py", "--bind", "0.0.0.0", "--database", "/app/runtime/invoices.sqlite"]
