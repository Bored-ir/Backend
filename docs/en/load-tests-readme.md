# KarBoard backend load tests

This folder contains an isolated Locust suite for the existing Django APIs. It does not change Django application code. Each simulated user has its own HTTP session, logs in, stores its own access JWT, creates one uniquely named empty workspace, exercises all six GET APIs once during startup, then repeats the GET operations using the configured task weights. Locust calls `on_stop` to delete only that user's workspace.

## Set up

From the backend repository root:

```bash
python3 -m venv .venv-load
. .venv-load/bin/activate
python -m pip install -r load_tests/requirements.txt
cp load_tests/.env.example load_tests/.env
```

Edit `load_tests/.env` and set `LOCUST_PHONE` and `LOCUST_PASSWORD` for a local test account. The provided values from the task should only be used with the intended local development database. The `.env` file is ignored by Git. The default target is `http://localhost:8000`.

Start the backend and database using the repository's normal development procedure. Before starting a test, the runner calls `POST /api/accounts/login/`, reads the `access` JWT from the response, then checks `GET /api/health/` with `Authorization: Bearer <access>`. The token is obtained at runtime and is never stored in source or printed. The target account needs access to board `1` and a shared board with member `3`. It needs an avatar and a resume file for those download endpoints to return 200; missing files are reported as failed prerequisite requests (404), never treated as success. Workspace creation/deletion requires the account to be active and able to create workspaces. The source confirms authentication is JWT Bearer, member profile access is shared-board restricted, and deletion succeeds only for an owned workspace with no boards.

## Run one concurrency level

```bash
./load_tests/scripts/run_test.sh 10
```

The accepted levels are `10`, `20`, `30`, `50`, `100`, and `250`. To override the env file for one shell, set `LOCUST_ENV_FILE=/path/to/file` before invoking the script. To change the spawn rate or duration, edit `LOCUST_SPAWN_RATE` and `LOCUST_RUN_TIME` in the env file. Durations use Locust syntax such as `5m` or `30s`.

Run every level sequentially:

```bash
./load_tests/scripts/run_all_tests.sh
```

The script runs the health check first and stops at the first infrastructure or Locust failure. It prints a unique `LOCUST_RUN_ID`; keep that value if the process is interrupted so any workspaces left behind can be cleaned up. Set `LOCUST_RUN_TIME=30s` in the env file for a short smoke run. Each Locust process saves its own statistics, history, failures, and exceptions CSV files. The combined run generates `load_tests/reports/comparison.csv` from actual stats files; it has one row per request name and user level. GET rows are kept separate from `POST Login`, `POST Create Workspace`, and `DELETE Workspace`.

Locust's `--run-time` timer starts when the headless run starts, including the user spawn ramp. Thus a five-minute run means five minutes total from start, and the time spent at the full target is shorter by approximately target users divided by spawn rate. This is the duration semantics of these commands. Locust's stats CSV includes request totals, failures, average, median, percentiles including P95/P99, min/max and RPS. History CSV records the time series.

To make a comparison file after running each level separately, run:

```bash
python load_tests/scripts/generate_comparison.py
```

It requires stats CSVs for all six levels and exits with an error if any are missing.

## Open the Locust GUI

Start the backend first, then run this from the backend repository root:

```bash
./load_tests/scripts/run_web.sh
```

The script loads `load_tests/.env`, uses the project `.venv-load` interpreter when available, and binds the UI to `127.0.0.1:8089`. Open **http://localhost:8089**, set the number of users (for example `10`) and spawn rate (default `10`), then start the test. The UI shows live per-request names, requests, failures, response times, and RPS. Stop the run in the UI to invoke graceful workspace cleanup. Use **Download Data** to export CSV reports.

If port 8089 is occupied, choose another local port, for example:

```bash
LOCUST_WEB_PORT=8090 ./load_tests/scripts/run_web.sh
```

Then open **http://localhost:8090**. The Locust page is a separate local web server; it is not served by Django and will not appear at the backend root or Swagger URL.

## Clean up after interruption

Locust's graceful stop invokes each user's cleanup, but a forced process kill, machine shutdown, or crash may prevent cleanup. Run this only with the exact run id printed by the runner:

```bash
set -a
source load_tests/.env
set +a
export LOCUST_RUN_ID='paste-the-printed-run-id-here'
python load_tests/scripts/cleanup_workspaces.py
```

The cleanup script authenticates, lists only the current account's workspaces, and requests deletion only for names beginning `Locust Test Workspace - <exact-run-id>-`. The API rejects deletion if one has boards, and the script stops on any non-204 result. It never selects pre-existing workspaces with other names.

## Test environment notes

Run against a disposable local development database with local test data. The sample account must be permitted to read board `1`, share a board with user `3`, and have both profile files. Check the profile in the admin or API before interpreting a 404. Do not target production data. Running Locust and Django on one machine makes them compete for CPU and memory; use separate machines or a production-like setup for meaningful capacity measurements. Results describe only the tested machine, database, and configuration and do not claim production capacity.

The reports directory contains generated results and is not populated with invented sample metrics. Install Locust in the selected Python environment before running either script.
