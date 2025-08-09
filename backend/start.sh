#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH=$(dirname "$0")
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload