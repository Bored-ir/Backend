
# syntax=docker/dockerfile:1

FROM python:3.12-slim AS dependencies

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_INDEX=1

WORKDIR /build

# Install dependencies from the local wheelhouse so builds remain offline.
COPY requirements.txt /build/requirements.txt
COPY wheelhouse/ /wheelhouse/

RUN python -m pip install --no-cache-dir --prefix=/install \
        --no-index \
        --find-links=/wheelhouse \
        -r /build/requirements.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_INDEX=1

WORKDIR /app

# Keep installed packages and console scripts, without the wheel archives.
COPY --from=dependencies /install/ /usr/local/

RUN useradd --create-home --uid 10001 appuser

# Copy the application.
COPY --chown=appuser:appuser . /app/

# Prepare media directories.
RUN mkdir -p /app/media/avatars /app/media/resumes \
    && chown -R appuser:appuser /app/media \
    && chmod -R 755 /app/media

USER appuser

EXPOSE 8000 5678

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
