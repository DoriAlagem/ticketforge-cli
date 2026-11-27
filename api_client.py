"""Client for the (reverse-engineered) TicketForge REST API.

All HTTP logic lives here. This module never calls input() or print().
See API_NOTES.md for how each endpoint was discovered.
"""
import time
from datetime import datetime, timezone

import requests

STAGES = ["open", "in_progress", "review", "closed"]

MAX_RETRIES = 3
MAX_WAIT_SECONDS = 60


class APIError(Exception):
    """Any failure talking to TicketForge, with a user-friendly message."""

    def __init__(self, message, status_code=None, code=None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class TicketForgeClient:
    def __init__(self, base_url, username, password, timeout=15, on_rate_limit=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # Optional callback(seconds) so the CLI can tell the user we're waiting.
        self.on_rate_limit = on_rate_limit
        self.rate_limit_remaining = None
        self.session = requests.Session()
        self.session.auth = (username, password)  # HTTP Basic Auth
        self.session.headers.update({"Accept": "application/json"})

    # ---------------- core request handling ----------------
    def _request(self, method, path, **kwargs):
        url = f"{self.base_url}/{path.lstrip('/')}"
        for attempt in range(MAX_RETRIES + 1):
            try:
                response = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.exceptions.Timeout:
                raise APIError("TicketForge took too long to respond. Please try again.")
            except requests.exceptions.ConnectionError:
                raise APIError("Could not connect to TicketForge. Check your internet connection.")
            except requests.exceptions.RequestException as e:
                raise APIError(f"Unexpected network error: {e}")

            remaining = response.headers.get("x-ratelimit-remaining")
            if remaining is not None and remaining.isdigit():
                self.rate_limit_remaining = int(remaining)

            if response.status_code == 429 and attempt < MAX_RETRIES:
                wait = self._seconds_until_reset(response)
                if self.on_rate_limit:
                    self.on_rate_limit(wait)
                time.sleep(wait)
                continue

            if not response.ok:
                raise self._build_error(response)

            if not response.content:
                return None
            try:
                return response.json()
            except ValueError:
                raise APIError("TicketForge returned an invalid (non-JSON) response.")

        raise APIError("Rate limit still exceeded after several retries. Try again in a minute.")

    @staticmethod
    def _seconds_until_reset(response):
        """How long to wait, based on x-ratelimit-reset (ISO time) or Retry-After."""
        reset = response.headers.get("x-ratelimit-reset")
        if reset:
            try:
                reset_at = datetime.fromisoformat(reset.replace("Z", "+00:00"))
                seconds = (reset_at - datetime.now(timezone.utc)).total_seconds()
                return min(max(seconds, 1), MAX_WAIT_SECONDS)
            except ValueError:
                pass
        retry_after = response.headers.get("retry-after", "")
        if retry_after.isdigit():
            return min(int(retry_after), MAX_WAIT_SECONDS)
        return 5

    @staticmethod
    def _build_error(response):
        """TicketForge errors look like {"err": "...", "message": "...", "retryable": bool}."""
        code, message = None, None
        try:
            body = response.json()
            if isinstance(body, dict):
                code, message = body.get("err"), body.get("message")
        except ValueError:
            pass

        status = response.status_code
        if status == 401:
            message = "Authentication failed. Run Setup again with a valid username/password."
        elif status == 403:
            message = message or "You don't have permission to do this."
        elif status == 429:
            message = "Rate limit exceeded. Please wait a minute and try again."
        elif status >= 500:
            message = message or "TicketForge had a server error. Please try again later."
        elif not message:
            message = f"Request failed (HTTP {status})."
        return APIError(message, status_code=status, code=code)

    # ---------------- auth ----------------
    def verify_credentials(self):
        """Cheap request used by setup to check the connection works."""
        self.list_tickets(limit=1)

    # ---------------- tickets ----------------
    def list_tickets(self, limit=10, cursor=None):
        """Returns (tickets, next_cursor). next_cursor is None when there are no more pages."""
        params = {"limit": limit}
        if cursor:
            params["cursor"] = cursor
        data = self._request("GET", "/workitems/mine", params=params) or {}
        pagination = data.get("pagination") or {}
        next_cursor = pagination.get("nextCursor") if pagination.get("hasMore") else None
        return data.get("workitems", []), next_cursor

    def get_ticket(self, ref):
        return self._request("GET", f"/workitem/{ref}")["workitem"]

    def create_ticket(self, title, description, depends_on=None, custom_fields=None):
        payload = {
            "title": title,
            "description": description,
            "dependsOn": depends_on or None,
        }
        if custom_fields:
            payload["customFields"] = custom_fields
        return self._request("POST", "/workitem/publish", json=payload)["workitem"]

    def update_ticket(self, ref, title, description, stage, depends_on=None, custom_fields=None):
        """PUT requires the full ticket (title is mandatory).

        If depends_on is None it is NOT sent, so existing dependencies are kept
        (the API doesn't return dependencies, so we can't resend them).
        Pass [] to clear dependencies.
        """
        payload = {"title": title, "description": description, "stage": stage}
        if depends_on is not None:
            payload["dependsOn"] = depends_on
        if custom_fields is not None:
            payload["customFields"] = custom_fields
        return self._request("PUT", f"/workitem/{ref}", json=payload)["workitem"]

    # ---------------- custom fields ----------------
    def list_custom_fields(self):
        return (self._request("GET", "/custom-fields") or {}).get("customFields", [])

    def create_custom_field(self, name, label):
        return self._request("POST", "/custom-fields", json={"name": name, "label": label})
