
FROM python:3.12-slim

# Keep Python output visible and avoid unnecessary cache files.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies and create the application user.
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser

# Copy application source with correct ownership.
COPY --chown=appuser:appuser . .

# Prepare the media directory for uploaded files.
RUN mkdir -p /app/media/avatars /app/media/resumes \
    && chown -R appuser:appuser /app/media \
    && chmod -R 755 /app/media

# Run Django and Celery as a non-root user.
USER appuser

EXPOSE 8000 5678

# Default command for running Django without a debugger.
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
