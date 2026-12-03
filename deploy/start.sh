#!/bin/sh
set -eu
if [ "${OCR_PUBLIC_ACCESS:-false}" != "true" ] && [ -z "${OCR_HTTP_PASSWORD:-}" ]; then
  echo "Set OCR_HTTP_PASSWORD in the hosting environment before starting." >&2
  exit 1
fi
mkdir -p "${OCR_RUNTIME:-/data/runtime}"
exec python -m uvicorn ocr_app.app:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
