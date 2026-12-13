#!/usr/bin/env python3
"""Log in and check the backend health endpoint using the access JWT."""

import os
import sys

import requests


def main():
    host = os.getenv("LOCUST_HOST", "http://localhost:8000").rstrip("/")
    phone = os.getenv("LOCUST_PHONE")
    password = os.getenv("LOCUST_PASSWORD")
    if not phone or not password:
        print("Set LOCUST_PHONE and LOCUST_PASSWORD in the Locust environment file.", file=sys.stderr)
        return 2

    try:
        login = requests.post(
            f"{host}/api/accounts/login/",
            json={"phone": phone, "password": password},
            timeout=15,
        )
    except requests.RequestException as exc:
        print(f"Could not reach login endpoint at {host}: {exc}", file=sys.stderr)
        return 3

    if login.status_code != 200:
        print(f"Login precheck failed with HTTP {login.status_code}; check the local test credentials.", file=sys.stderr)
        return 4
    try:
        token = login.json().get("access")
    except (ValueError, AttributeError):
        token = None
    if not isinstance(token, str) or not token:
        print("Login precheck failed: response did not contain an access JWT.", file=sys.stderr)
        return 4

    try:
        health = requests.get(
            f"{host}/api/health/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
    except requests.RequestException as exc:
        print(f"Could not reach health endpoint at {host}: {exc}", file=sys.stderr)
        return 3

    if health.status_code != 200:
        print(
            f"Authenticated health check failed with HTTP {health.status_code} at {host}/api/health/.",
            file=sys.stderr,
        )
        return 3
    print("Authenticated backend health check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
