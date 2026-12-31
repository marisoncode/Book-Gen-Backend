FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STORAGE_ROOT=/app/storage

WORKDIR /app

# Install Python dependencies first for better Docker layer caching
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Install libatomic1 (needed by Playwright's bundled Node driver on python:3.11-slim) + Indic fonts for Tamil/Hindi PDFs
RUN apt-get update && apt-get install -y --no-install-recommends \
        libatomic1 \
        fonts-lohit-taml \
        fonts-lohit-deva \
    && rm -rf /var/lib/apt/lists/*

# Install Playwright Chromium + required Linux system libraries for PDF export
RUN python -m playwright install --with-deps chromium

# Copy application code and static assets (fonts, logo, HD 3D characters, cached emojis)
COPY app ./app
COPY storage/assets/emojis ./storage/assets/emojis

# Ensure writable runtime storage directories exist
RUN mkdir -p /app/storage/projects /app/storage/assets/emojis

EXPOSE 8001

# Render injects $PORT dynamically; default to 8001 locally
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8001}"]
