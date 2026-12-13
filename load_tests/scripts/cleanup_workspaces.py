#!/usr/bin/env python3
"""Delete only empty Locust workspaces from one explicitly named run."""

import os
import sys

import requests


def main():
    host = os.getenv("LOCUST_HOST", "http://localhost:8000").rstrip("/")
    phone = os.getenv("LOCUST_PHONE")
    password = os.getenv("LOCUST_PASSWORD")
    run_id = os.getenv("LOCUST_RUN_ID")
    if not all((phone, password, run_id)) or run_id == "manual":
        print("Set LOCUST_PHONE, LOCUST_PASSWORD, and the exact LOCUST_RUN_ID to clean.", file=sys.stderr)
        return 2

    session = requests.Session()
    response = session.post(
        f"{host}/api/accounts/login/",
        json={"phone": phone, "password": password},
        timeout=15,
    )
    response.raise_for_status()
    token = response.json().get("access")
    if not token:
        raise RuntimeError("Login response did not contain an access token")
    session.headers["Authorization"] = f"Bearer {token}"

    response = session.get(f"{host}/api/boards/workspaces/", timeout=15)
    response.raise_for_status()
    workspaces = response.json()
    if not isinstance(workspaces, list):
        raise RuntimeError("Unexpected workspace list response; no cleanup was attempted")

    prefix = f"Locust Test Workspace - {run_id}-"
    targets = [item for item in workspaces if str(item.get("name", "")).startswith(prefix)]
    for workspace in targets:
        result = session.delete(
            f"{host}/api/boards/workspaces/{workspace['id']}/",
            timeout=15,
        )
        if result.status_code != 204:
            print(
                f"Could not delete workspace id={workspace['id']} "
                f"(HTTP {result.status_code}): {result.text[:300]}",
                file=sys.stderr,
            )
            return 1
    print(f"Deleted {len(targets)} empty workspace(s) for run {run_id}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
