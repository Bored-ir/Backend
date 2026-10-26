
# syntax=docker/dockerfile:1

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_INDEX=1

WORKDIR /app

# Copy dependency definitions and local packages.
COPY requirements.txt /app/requirements.txt
COPY wheelhouse/ /wheelhouse/

# Install exclusively from the local wheelhouse.
RUN python -m pip install \
        --no-index \
        --find-links=/wheelhouse \
        -r /app/requirements.txt \
    && useradd --create-home --uid 10001 appuser

# Copy the application.
COPY --chown=appuser:appuser . /app/

# Prepare media directories.
RUN mkdir -p /app/media/avatars /app/media/resumes \
    && chown -R appuser:appuser /app/media \
    && chmod -R 755 /app/media

USER appuser

EXPOSE 8000 5678

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
