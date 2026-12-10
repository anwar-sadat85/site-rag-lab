# Site crawler: Playwright (Chromium) + trafilatura -> Markdown -> Azure Blob Storage
# bookworm: a Debian release Playwright's --with-deps installer supports
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

COPY requirements.txt .
# libatomic1: needed by Playwright's bundled Node.js driver (not in the slim image).
# Installing Chromium via the pip package keeps the browser version in lock-step with the library.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && pip install -r requirements.txt \
 && playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

COPY src/ ./src/

# Run as non-root
RUN useradd --create-home --uid 10001 crawler \
 && chmod -R a+rx /ms-playwright
USER crawler

ENTRYPOINT ["python", "src/crawl_to_blob.py"]
