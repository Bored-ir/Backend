"""KarBoard API scenario used by Locust."""

import uuid

from locust import HttpUser, between, task
from locust.exception import StopUser

from config import PASSWORD, PHONE, RUN_ID, TASK_WEIGHTS, WAIT_MAX, WAIT_MIN


class KarBoardUser(HttpUser):
    wait_time = between(WAIT_MIN, WAIT_MAX)

    @staticmethod
    def _weight(name):
        return TASK_WEIGHTS[name]

    def on_start(self):
        self.access_token = None
        self.workspace_id = None
        self.workspace_name = f"Locust Test Workspace - {RUN_ID}-{uuid.uuid4().hex}"

        if not PHONE or not PASSWORD:
            self.environment.runner.quit()
            raise StopUser("Set LOCUST_PHONE and LOCUST_PASSWORD before starting Locust")

        with self.client.post(
            "/api/accounts/login/",
            json={"phone": PHONE, "password": PASSWORD},
            name="POST Login",
            catch_response=True,
        ) as response:
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            token = payload.get("access") if isinstance(payload, dict) else None
            if response.status_code != 200 or not token:
                response.failure(
                    f"Login failed (HTTP {response.status_code}); expected HTTP 200 and an access token"
                )
                raise StopUser("Authentication failed; user will not make unauthenticated requests")
            self.access_token = token

        self.client.headers.update({"Authorization": f"Bearer {self.access_token}"})
        with self.client.post(
            "/api/boards/workspaces/",
            json={
                "name": self.workspace_name,
                "description": "Created during Locust load testing",
                "icon_id": 1,
            },
            name="POST Create Workspace",
            catch_response=True,
        ) as response:
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            workspace_id = payload.get("id") if isinstance(payload, dict) else None
            if response.status_code != 201 or not isinstance(workspace_id, int):
                response.failure(
                    f"Workspace creation failed (HTTP {response.status_code}); expected HTTP 201 and integer id"
                )
                raise StopUser("Workspace creation failed")
            self.workspace_id = workspace_id

        # One startup pass guarantees every configured GET endpoint is exercised
        # even during a short GUI inspection; later calls use the configured weights.
        for operation in (
            self.get_profile,
            self.get_member_profile,
            self.get_avatar,
            self.get_resume,
            self.get_boards,
            self.get_board_details,
        ):
            operation()

    def _get(self, path, name, *, expected=200, content_type=None):
        if not self.access_token:
            raise StopUser("No access token available")
        with self.client.get(path, name=name, catch_response=True) as response:
            if response.status_code != expected:
                response.failure(f"Expected HTTP {expected}, received HTTP {response.status_code}")
                return
            if not response.content:
                response.failure("Expected a non-empty response body")
                return
            if content_type and not response.headers.get("Content-Type", "").lower().startswith(content_type):
                response.failure(f"Expected Content-Type beginning with {content_type!r}")
            if name == "GET Resume":
                actual_type = response.headers.get("Content-Type", "").lower()
                if actual_type.startswith(("application/json", "text/")):
                    response.failure(f"Expected a binary resume response, received {actual_type!r}")

    @task(TASK_WEIGHTS["profile"])
    def get_profile(self):
        self._get("/api/accounts/profile/", "GET Profile")

    @task(TASK_WEIGHTS["member_profile"])
    def get_member_profile(self):
        self._get("/api/accounts/profile/members/3/", "GET Member Profile")

    @task(TASK_WEIGHTS["avatar"])
    def get_avatar(self):
        self._get("/api/accounts/profile/avatar/file/", "GET Avatar", content_type="image/")

    @task(TASK_WEIGHTS["resume"])
    def get_resume(self):
        self._get("/api/accounts/profile/resume/file/", "GET Resume")

    @task(TASK_WEIGHTS["boards"])
    def get_boards(self):
        self._get("/api/boards/", "GET Boards")

    @task(TASK_WEIGHTS["board_details"])
    def get_board_details(self):
        self._get("/api/boards/1/", "GET Board Details")

    def on_stop(self):
        if self.workspace_id is None or not self.access_token:
            return
        with self.client.delete(
            f"/api/boards/workspaces/{self.workspace_id}/",
            name="DELETE Workspace",
            catch_response=True,
        ) as response:
            if response.status_code == 204:
                self.workspace_id = None
            else:
                response.failure(
                    f"Could not delete this user's workspace {self.workspace_id} "
                    f"(HTTP {response.status_code}); cleanup by run id {RUN_ID}"
                )
