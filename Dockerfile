FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_THREAD_LIMIT=1 \
    PIP_NO_CACHE_DIR=1 \
    OCR_RUNTIME=/data/runtime \
    OCR_PUBLIC_ACCESS=true \
    OCR_REQUIRE_AUTH=false \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata \
    HOME=/home/ocr \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends \
      libreoffice-writer libreoffice-calc \
      tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng tesseract-ocr-osd \
      fontconfig fonts-liberation2 fonts-crosextra-carlito fonts-crosextra-caladea \
      fonts-dejavu-core ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 ocr \
    && mkdir -p /app /data/runtime \
    && chown -R ocr:ocr /app /data /home/ocr

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install -r requirements.txt && python -m pip check
COPY configs/ocr-models.json ./configs/ocr-models.json
COPY deploy/fetch_models.py ./deploy/fetch_models.py
RUN python deploy/fetch_models.py
COPY --chown=ocr:ocr ocr_app/ ./ocr_app/
COPY --chown=ocr:ocr scripts/check_env.py ./scripts/check_env.py
COPY --chown=ocr:ocr deploy/start.sh ./deploy/start.sh
RUN chmod +x ./deploy/start.sh && fc-cache -f

USER ocr
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health',timeout=3)"
CMD ["/app/deploy/start.sh"]
