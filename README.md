# KarBoard Backend

Architecture decisions and the required system diagrams and workflows are documented in [docs/software-architecture.md](docs/software-architecture.md) and [docs/sequence-diagrams.md](docs/sequence-diagrams.md).

Django REST API backend for KarBoard, running with Docker Compose.

This repository provides a ready-to-use development environment for running the backend, exploring its APIs through Swagger UI, and debugging Django code directly from Visual Studio Code.

## Main Features

- Django REST API
- PostgreSQL database
- Redis
- Celery background worker
- Docker Compose development environment
- Interactive Swagger UI API documentation
- OpenAPI schema and ReDoc documentation
- Health-check endpoints
- VS Code debugging with `debugpy`

## Architecture diagrams

![KarBoard system context](docs/diagrams/c4-context.png)

![KarBoard container diagram](docs/diagrams/c4-container.png)

![KarBoard component diagram](docs/diagrams/c4-component.png)

![KarBoard use case diagram](docs/diagrams/use-case.png)

![KarBoard simplified domain ERD](docs/diagrams/erd.png)

### Sequence diagrams

![Sequence diagram notation legend](docs/diagrams/sequence-legend.png)

![OTP request flow](docs/diagrams/sequence-otp-request.png)

![OTP verification and JWT issuance](docs/diagrams/sequence-otp-verification.png)

![Password recovery](docs/diagrams/sequence-password-recovery.png)

![Refresh token flow](docs/diagrams/sequence-refresh-token.png)

![Logout flow](docs/diagrams/sequence-logout.png)

![Invitation creation](docs/diagrams/sequence-invitation-creation.png)

![Invitation retrieval](docs/diagrams/sequence-invitation-retrieval.png)

![Invitation acceptance flow](docs/diagrams/sequence-invitation-acceptance.png)

![Invitation rejection](docs/diagrams/sequence-invitation-rejection.png)

![Notifications and reminders (async Celery dispatch)](docs/diagrams/sequence-reminders.png)

The notation legend and diagram index are documented in [docs/sequence-diagrams.md](docs/sequence-diagrams.md#notation-and-legend).

The editable diagram sources live in [docs/software-architecture.md](docs/software-architecture.md), [docs/architecture/c4-diagrams.md](docs/architecture/c4-diagrams.md), [docs/sequence-diagrams.md](docs/sequence-diagrams.md), and [docs/architecture/05-database-architecture.md](docs/architecture/05-database-architecture.md) (Mermaid), and [docs/architecture/use-case-diagram.md](docs/architecture/use-case-diagram.md) (PlantUML).

Component technology choices and their rationale are summarized in [docs/architecture/scope.md](docs/architecture/scope.md).

## Branching strategy

KarBoard uses a GitFlow-inspired, pull-request-based workflow. `main` is the
protected release branch. `develop` is the protected integration branch and
the target for day-to-day work. Changes must not be committed directly to
`main`; work is developed on a short-lived branch and merged through a pull
request after review and the required checks pass. A release is promoted from
`develop` to `main` through a pull request.

Create work branches from the latest `develop` and use one of the established
prefixes below:

| Prefix | Purpose | Example |
|---|---|---|
| `feature/` | New functionality | `feature/amin/application-logging` |
| `fix/` | Bug fixes | `fix/amin/csv-to-card` |

Use the format `feature/<owner>/<short-description>` or
`fix/<owner>/<short-description>`. Replace `<owner>` with the contributor's
GitHub username or team name. Use lowercase kebab-case and keep the description
short. Open pull requests against `develop` and keep them focused. Before
merging, bring the branch up to date with `develop`, resolve conflicts, and
make sure the final diff contains no conflict markers. Keep commits focused
and descriptive; do not rewrite shared branches. Delete a work branch after
its pull request has been merged.

## Requirements

Install the following tools:

- [Git](https://git-scm.com/)
- [Docker](https://www.docker.com/) with Docker Compose v2
- [Visual Studio Code](https://code.visualstudio.com/) — required only if you want to debug the backend

You do not need to install Python, PostgreSQL, Redis, or Celery directly on your computer when using the provided Docker environment.

---

# Part 1: Run the Backend and View APIs in Swagger

This is the simplest way to start the project and explore its API endpoints. You do not need to configure VS Code debugging to use Swagger.

## Step 1: Clone the Repository

Clone the project from GitHub:

```bash
git clone <YOUR_REPOSITORY_URL>
cd KarBoard/Backend
```

Replace `<YOUR_REPOSITORY_URL>` with the actual GitHub repository URL.

Run the following commands from the directory containing the project's `docker-compose.yml` file.

## Step 2: Configure the Environment

Create your local environment file:

```bash
cp .env.example .env
```

Open `.env` and configure the required environment variables.

If `.env.example` is not included in the repository, ask the project maintainers for the required configuration.

**Important:** Use the variable names and values expected by the project's Django settings and Docker Compose configuration. The example below is illustrative, not a replacement for the project's actual configuration.

```dotenv
DEBUG=True
SECRET_KEY=replace-with-a-local-development-secret

DATABASE_URL=postgres://postgres:your-password@db:5432/karboard

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
```

Remember:

- Use the Compose service names, such as `db` and `redis`, for connections from inside containers.
- Do not commit your real `.env` file or secret keys to GitHub.
- Use the project's actual database credentials and environment variable names.

## Step 3: Start the Backend

Run:

```bash
docker compose up --build -d
```

Docker Compose builds the required images and starts the configured services in the background.

Check the status of the services:

```bash
docker compose ps
```

If the application does not start correctly, inspect the logs:

```bash
docker compose logs -f --tail=100
```

To inspect only Django's logs:

```bash
docker compose logs -f web
```

## Step 4: Apply Database Migrations

Run the database migrations:

```bash
docker compose exec web python manage.py migrate
```

This command requires the `web` container to be running.

If the container fails to start, check its logs before continuing.

## Step 5: Open Swagger UI

Once the Django service is running and port `8000` is available, open the following URL in your browser:

**Swagger UI:**

http://localhost:8000/api/docs/

Swagger UI displays the API endpoints documented by the project. You can expand endpoints, inspect parameters and request bodies, and execute requests directly from the browser.

Other available documentation URLs:

| Resource | URL |
|---|---|
| Swagger UI | http://localhost:8000/api/docs/ |
| OpenAPI schema | http://localhost:8000/api/schema/ |
| ReDoc | http://localhost:8000/api/redoc/ |

The root URL (`http://localhost:8000/`) may not display a page because this is an API backend.

## Step 6: Test an API in Swagger

1. Open http://localhost:8000/api/docs/.
2. Find the endpoint you want to test.
3. Expand the endpoint.
4. Click **Try it out**.
5. Enter the required parameters or request body, if any.
6. Click **Execute**.
7. Review the HTTP status code, response body, and response headers.

Some endpoints require authentication or specific request data. Follow the information shown in Swagger.

For example, the backend provides these health-check endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health/` | Combined backend health report |
| `GET` | `/api/health/django/` | Check Django |
| `GET` | `/api/health/database/` | Check database connectivity |
| `GET` | `/api/health/redis/` | Check Redis connectivity |
| `GET` | `/api/health/celery/` | Check Celery worker responsiveness |

You can also test the combined health endpoint directly:

```bash
curl -i http://localhost:8000/api/health/
```

The combined endpoint should return `200 OK` when all configured checks are healthy. It may return `503 Service Unavailable` when a dependency is unhealthy.

**At this point, the backend is ready to explore through Swagger.** You can stop here if you only need to view and test the APIs.

---

# Part 2: Debug the APIs in Visual Studio Code

Use this workflow when you want to set breakpoints, inspect variables, follow code execution, or investigate how an API request is handled.

The repository includes a VS Code debugging configuration in `.vscode/launch.json`. It is designed to attach VS Code to Django running inside Docker using `debugpy`.

## Step 1: Install the Required VS Code Extensions

Open Visual Studio Code and install these extensions:

- **Python** — `ms-python.python`
- **Python Debugger** — `ms-python.debugpy`

You can find them in the VS Code Extensions panel by searching for their names.

You do not need to run Django directly on your computer. Django continues to run inside Docker; VS Code connects to the running process.

## Step 2: Open the Backend Directory in VS Code

Open a terminal in the backend directory and run:

```bash
code .
```

Alternatively, open VS Code and select **File → Open Folder**, then choose the `Backend` directory.

Make sure you open the backend project root, where `docker-compose.yml` and `.vscode/launch.json` are located.

The repository's shared `launch.json` configuration should appear under `.vscode/`. If it is missing, verify that the file has been committed to GitHub and that you opened the correct directory.

## Step 3: Start Django in Docker

Start the development environment:

```bash
docker compose up --build -d
```

For debugging to work, the `web` service must start Django through `debugpy` and publish port `5678` to the host.

The relevant parts of the Docker Compose configuration should be equivalent to:

```yaml
services:
  web:
    ports:
      - "8000:8000"
      - "5678:5678"
    volumes:
      - .:/app
    command:
      - python
      - -m
      - debugpy
      - --listen
      - 0.0.0.0:5678
      - manage.py
      - runserver
      - 0.0.0.0:8000
```

**This is an illustrative configuration fragment, not a complete replacement for your existing Compose file.** Preserve the project's other settings, environment variables, dependencies, and commands. If the existing `web` service already launches `debugpy`, do not duplicate the configuration.

The container also needs the `debugpy` dependency installed.

## Step 4: Set a Breakpoint

Open a Python file that handles an API request, such as:

```text
core/views.py
```

Find the view corresponding to an endpoint you want to investigate.

For example, you could set a breakpoint inside `health_check()`.

Click to the left of a line number in VS Code. A breakpoint marker should appear.

When a request executes that line, the debugger can pause execution and let you inspect the code.

## Step 5: Select the Attach Debugger

In VS Code:

1. Open **Run and Debug** from the sidebar.
2. Open the debugging configuration dropdown.
3. Select **Django: Attach to Docker** (or the equivalent name specified in `.vscode/launch.json`).
4. Press **F5**.

VS Code will attempt to attach to the Python process listening on port `5678`.

Keep Docker Compose running while debugging.

## Step 6: Send an API Request

With the debugger attached, open Swagger:

http://localhost:8000/api/docs/

Choose an endpoint that executes the code where you placed a breakpoint, then click **Try it out** and **Execute**.

Alternatively, send a request from the terminal:

```bash
curl -i http://localhost:8000/api/health/
```

When the request reaches your breakpoint, VS Code should pause execution.

You can then:

- Inspect variable values.
- Step over or into function calls.
- Continue execution.
- Examine the call stack.
- Investigate how the API produces its response.

**The important distinction:** Swagger sends requests to the API; VS Code's debugger lets you inspect the Python code that handles those requests. You can use both together.

## How the Debugger Configuration Works

The shared `.vscode/launch.json` should contain a configuration similar to:

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "Django: Attach to Docker",
            "type": "debugpy",
            "request": "attach",
            "connect": {
                "host": "localhost",
                "port": 5678
            },
            "pathMappings": [
                {
                    "localRoot": "${workspaceFolder}",
                    "remoteRoot": "/app"
                }
            ],
            "justMyCode": true
        }
    ]
}
```

This configuration tells VS Code to:

- Connect to the Python debugger at `localhost:5678`.
- Map local source files to `/app` inside the container.
- Use the local source code to display and debug the executing code.

The paths must match the actual volume mount and working directory in Docker Compose.

If the repository already contains a working `launch.json`, use the committed configuration rather than replacing it with this example.

---

# Troubleshooting

## Swagger Does Not Open

Check whether the Django service is running:

```bash
docker compose ps
docker compose logs --tail=100 web
```

Confirm that port `8000` is published and that Django has started without errors.

## An API Does Not Appear in Swagger

Check that the endpoint is registered in the relevant app's `urls.py`, that the app's URLs are included in the project's main URL configuration, and that the schema configuration is correct.

Swagger only displays endpoints included in the generated OpenAPI schema.

## VS Code Cannot Attach

Check the following:

- The Python and Python Debugger extensions are installed.
- The `web` container is running.
- `debugpy` is installed in the container.
- Port `5678` is published.
- Django is started using the debugger configuration.
- The selected VS Code configuration has the correct host, port, and path mappings.

Inspect the logs if necessary:

```bash
docker compose logs --tail=100 web
```

## A Breakpoint Is Not Hit

Make sure the request actually executes the line containing the breakpoint.

Also verify that:

- The debugger is attached before you send the request.
- The local file corresponds to the code mounted inside Docker.
- The `localRoot` and `remoteRoot` settings match the project paths.
- The endpoint is reaching the expected Django view.

The provided debugger configuration targets Django. Debugging Celery background tasks may require a separate debugger configuration.

---

# Useful Docker Commands

Check service status:

```bash
docker compose ps
```

Follow Django logs:

```bash
docker compose logs -f web
```

Follow Celery logs:

```bash
docker compose logs -f celery
```

Run Django system checks:

```bash
docker compose exec web python manage.py check
```

Create a Django superuser:

```bash
docker compose exec web python manage.py createsuperuser
```

Restart Django:

```bash
docker compose restart web
```

Stop the development environment:

```bash
docker compose down
```

---

# Quick Start

## To View and Test APIs

```bash
git clone <YOUR_REPOSITORY_URL>
cd KarBoard/Backend
cp .env.example .env
```

Configure `.env`, then run:

```bash
docker compose up --build -d
docker compose exec web python manage.py migrate
```

Open Swagger:

**http://localhost:8000/api/docs/**

## To Debug APIs in VS Code

1. Install the **Python** and **Python Debugger** extensions.
2. Open the `Backend` folder in VS Code.
3. Start Docker Compose and make sure the `web` service is configured for `debugpy`.
4. Set a breakpoint in the relevant Python view.
5. Open **Run and Debug**.
6. Select **Django: Attach to Docker**.
7. Press **F5**.
8. Send a request from Swagger and inspect execution when the breakpoint is reached.

For normal API exploration, you only need Docker Compose and the Swagger URL. VS Code and the debugger are optional and are needed when you want to inspect or troubleshoot the backend code.

## Board activity

Board activity is a separate history available to the board owner and members through
`GET /api/boards/{board_id}/activities/`, including for public boards. Activity
descriptions are generated from action codes and event snapshots. Approved values,
including names, card titles, checklist item text, and selected old and new values,
are retained in activity history and returned in the API and card activity export.
Comment text and board and card descriptions are not retained in new activity snapshots.
Historical legacy values remain in the database but are suppressed in these outputs. The response
includes `target_type` and `target_id` when the target is known; older records may not
have these fields populated. Public board exports omit card activity for nonmembers.
New card activities include the card title at the time of the event. Older activities
without a snapshot use a generic description; member display names may reflect later changes.
Activity records are retained after board or card deletion, but deleted boards have no
activity API. Apply the Django migrations before deploying this change.

## Application logging

Application logs are JSON lines on stdout. Set `DJANGO_LOG_LEVEL` (default `INFO`) to control verbosity. Each record includes a UTC timestamp, level, logger, request ID, user ID and Celery task ID where available. HTTP completion records include a route template, status and duration. The server generates the request ID and returns it in `X-Request-ID`; client-supplied IDs are not trusted. Tasks published during a request carry its ID, while scheduled tasks have no request ID.

Do not log request bodies, credentials, OTPs, tokens, phone numbers or private card content. Sensitive structured field names and common secret patterns are redacted as a safeguard; arbitrary free text cannot be guaranteed safe. Exception logs contain the exception type and stack locations, but omit exception messages and source lines. Existing Celery Compose loglevel flags remain unchanged; application logging uses `DJANGO_LOG_LEVEL`.
