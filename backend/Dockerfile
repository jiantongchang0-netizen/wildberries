FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# Install third-party dependencies in a source-independent layer. Hatchling needs
# the configured package directory to exist while it builds the local wheel; the
# real application source is copied only after the expensive Playwright layer.
COPY pyproject.toml ./
RUN mkdir app \
    && touch app/__init__.py \
    && pip install --retries 10 --timeout 120 --no-cache-dir ".[collector]" \
    && rm -rf app \
    && python -m playwright install --with-deps chromium

COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
RUN chmod +x /app/scripts/entrypoint.sh
EXPOSE 8000
ENTRYPOINT ["/app/scripts/entrypoint.sh"]
