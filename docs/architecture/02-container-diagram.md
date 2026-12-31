# Container diagram (C4 level 2)

The diagram reflects the repository's Compose configuration. The Django API, Celery worker, and Celery Beat are separate processes built from the same application image. PostgreSQL and the two Redis services are separate containers. No reverse proxy or frontend container is defined here.

```mermaid
flowchart LR
    client[Browser or other HTTP client]
    api[Django REST API<br/>Python 3.12 / Django / DRF]
    worker[Celery worker<br/>boards.tasks]
    beat[Celery Beat<br/>periodic schedule]
    db[(PostgreSQL 16<br/>persistent volume)]
    broker[(Redis 7<br/>Celery broker/results + recent-item sorted sets)]
    cache[(Redis 7<br/>burndown cache, bounded LRU)]
    media[(Docker media volume<br/>avatars, resumes, attachments, backgrounds)]
    sms[SMS.IR]
    ai[OpenAI-compatible embedding API]

    client -->|HTTP JSON / multipart; Bearer access JWT| api
    api -->|ORM and migrations| db
    api -->|enqueue tasks| broker
    api -->|recent board/workspace sorted sets| broker
    worker -->|consume / publish task results| broker
    beat -->|publish scheduled tasks| broker
    worker -->|ORM| db
    api -->|JSON cache reads/writes| cache
    api -->|Django FileField storage| media
    api -->|OTP SMS| sms
    api -->|semantic query embedding| ai
    worker -->|card embedding request| ai
```

## Runtime units

| Unit | Evidence and purpose |
|---|---|
| Django API | `compose.yaml` service `web`; runs `manage.py runserver` under `debugpy` for this development Compose configuration. URL roots are registered in `config/urls.py`. |
| Migration job | Compose `migrate` service runs `manage.py migrate --noinput` before `web`, worker, and Beat. |
| Celery worker | Compose `celery` service starts `celery -A config worker`; task discovery uses `config/celery.py` and app `tasks.py` modules. |
| Celery Beat | Compose `celery-beat` service runs Beat with a schedule file under `/tmp`; periodic entries are in `config/settings.py`. |
| PostgreSQL | Compose `db` service uses `postgres:16-alpine` and persistent `postgres_data`. Django reads `DATABASE_URL` or the `POSTGRES_*` variables. |
| Celery Redis | Compose `redis` service; configured as the default broker at database 0 and result backend at database 1. No persistent volume is configured for it. |
| Burndown cache Redis | Compose `redis-cache` service with a 64 MB max memory, `allkeys-lru`, persistence disabled, and a container memory limit. Django's `burndown` cache alias targets it. |
| Media volume | `media_data` is mounted at `/app/media` in application containers. It is local Docker volume storage, not a separately managed object-storage service. |

The environment example includes SMS and AI keys, `FRONTEND_URL`, Celery URLs, and cache controls. Runtime behavior depends on deployment values; the diagrams do not imply a production topology. The project's `Dockerfile` installs dependencies from a local `wheelhouse/`; `Dockerfile.ci` is used by CI to fetch/build separately. The CI workflow composes `compose.yaml` with `compose.ci.yaml` and runs pytest.
