
FROM python:3.12-slim

# Keep Python output visible and avoid unnecessary cache files.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies.
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser

# Copy application source.
COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8000 5678

# Default command for running Django without a debugger.
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
