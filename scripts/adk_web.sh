#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export KYC_BACKEND="${1:-local}"
PY="${PYTHON:-.venv/bin/python}"
exec "$PY" -m google.adk.cli web adk_web --port "${PORTA:-8000}"
