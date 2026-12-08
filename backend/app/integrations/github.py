"""GitHub REST client. Tokens stay on the server; nothing here is sent to the browser."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import httpx
import jwt

from app.config import Settings, get_settings


class GitHubError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class GitHubAuth:
    """A GitHub App installation token (preferred: short-lived, own identity) or a PAT."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._token: str | None = None
        self._expires_at = 0.0

    @property
    def kind(self) -> str:
        if self.settings.github_app_id and self.settings.github_app_private_key_path:
            return "github_app"
        return "token" if self.settings.github_token else "none"

    async def token(self, client: httpx.AsyncClient) -> str:
        if self.kind == "token":
            return self.settings.github_token
        if self.kind == "none":
            raise GitHubError("GitHub is not configured: set GITHUB_REPO and GitHub App or token credentials.")
        if self._token and time.time() < self._expires_at - 300:
            return self._token
        key = Path(self.settings.github_app_private_key_path).expanduser().read_text()
        now = int(time.time())
        app_jwt = jwt.encode({"iat": now - 60, "exp": now + 540, "iss": self.settings.github_app_id}, key, algorithm="RS256")
        headers = {"Authorization": f"Bearer {app_jwt}", "Accept": "application/vnd.github+json"}
        owner, repo = self.settings.github_repo.split("/", 1)
        r = await client.get(f"/repos/{owner}/{repo}/installation", headers=headers)
        if r.status_code != 200:
            raise GitHubError(f"GitHub App is not installed on {self.settings.github_repo} ({r.status_code})", r.status_code)
        installation_id = r.json()["id"]
        # Least privilege: only what the factory needs. No workflows, no administration.
        r = await client.post(
            f"/app/installations/{installation_id}/access_tokens",
            headers=headers,
            json={"permissions": {"contents": "write", "issues": "write", "pull_requests": "write", "metadata": "read", "checks": "read"}},
        )
        if r.status_code != 201:
            raise GitHubError(f"Could not mint an installation token ({r.status_code}): {r.text[:200]}", r.status_code)
        data = r.json()
        self._token = data["token"]
        self._expires_at = time.time() + 3600
        return self._token


class GitHubClient:
    def __init__(self, settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings or get_settings()
        self.auth = GitHubAuth(self.settings)
        self._transport = transport

    @property
    def repo(self) -> str:
        return self.settings.github_repo

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=self.settings.github_api_url, timeout=30, transport=self._transport)

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        async with self._client() as client:
            token = await self.auth.token(client)
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            r = await client.request(method, path, headers=headers, **kwargs)
        if r.status_code >= 400:
            detail = r.json().get("message", r.text) if r.headers.get("content-type", "").startswith("application/json") else r.text
            raise GitHubError(f"GitHub {method} {path} failed ({r.status_code}): {detail}", r.status_code)
        return r.json() if r.content else None

    async def git_token(self) -> str:
        async with self._client() as client:
            return await self.auth.token(client)

    # Repository
    async def get_repo(self) -> dict[str, Any]:
        return await self.request("GET", f"/repos/{self.repo}")

    # Issues
    async def list_issues(self, state: str = "all") -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        for page in range(1, 6):
            batch = await self.request("GET", f"/repos/{self.repo}/issues", params={"state": state, "per_page": 100, "page": page})
            issues.extend(i for i in batch if "pull_request" not in i)
            if len(batch) < 100:
                break
        return issues

    async def get_issue(self, number: int) -> dict[str, Any]:
        return await self.request("GET", f"/repos/{self.repo}/issues/{number}")

    async def create_issue(self, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        return await self.request("POST", f"/repos/{self.repo}/issues", json={"title": title, "body": body, "labels": labels})

    async def update_issue(self, number: int, **fields: Any) -> dict[str, Any]:
        return await self.request("PATCH", f"/repos/{self.repo}/issues/{number}", json=fields)

    async def add_labels(self, number: int, labels: list[str]) -> None:
        await self.request("POST", f"/repos/{self.repo}/issues/{number}/labels", json={"labels": labels})

    async def remove_label(self, number: int, label: str) -> None:
        try:
            await self.request("DELETE", f"/repos/{self.repo}/issues/{number}/labels/{label}")
        except GitHubError as e:
            if e.status != 404:
                raise

    async def comment(self, number: int, body: str) -> dict[str, Any]:
        return await self.request("POST", f"/repos/{self.repo}/issues/{number}/comments", json={"body": body})

    async def timeline(self, number: int) -> list[dict[str, Any]]:
        return await self.request("GET", f"/repos/{self.repo}/issues/{number}/timeline", params={"per_page": 100})

    async def ensure_label(self, name: str, color: str, description: str) -> None:
        try:
            await self.request("POST", f"/repos/{self.repo}/labels", json={"name": name, "color": color, "description": description})
        except GitHubError as e:
            if e.status != 422:  # already exists
                raise

    # Pull requests
    async def create_pull(self, title: str, body: str, head: str, base: str) -> dict[str, Any]:
        return await self.request("POST", f"/repos/{self.repo}/pulls", json={"title": title, "body": body, "head": head, "base": base})

    async def get_pull(self, number: int) -> dict[str, Any]:
        return await self.request("GET", f"/repos/{self.repo}/pulls/{number}")

    async def check_runs(self, sha: str) -> list[dict[str, Any]]:
        data = await self.request("GET", f"/repos/{self.repo}/commits/{sha}/check-runs")
        return data.get("check_runs", [])
