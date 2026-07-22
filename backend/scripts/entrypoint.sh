#!/bin/sh
set -eu

python -m app.tools.initialize
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
