from __future__ import annotations

import logging
from typing import Optional

import httpx

from config import settings

logger = logging.getLogger(__name__)


class JiraConfigError(RuntimeError):
    pass


class JiraApiError(RuntimeError):
    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"Jira API error {status_code}: {body}")
        self.status_code = status_code
        self.body = body


def _require_config() -> tuple[str, str, str, str]:
    base_url = (settings.jira_base_url or "").rstrip("/")
    pat = settings.jira_pat or ""
    project_key = settings.jira_project_key or ""
    issue_type = settings.jira_issue_type or "Task"

    missing = [
        name for name, val in (
            ("JIRA_BASE_URL", base_url),
            ("JIRA_PAT", pat),
            ("JIRA_PROJECT_KEY", project_key),
        ) if not val
    ]
    if missing:
        raise JiraConfigError(f"Missing Jira config: {', '.join(missing)}")
    return base_url, pat, project_key, issue_type


def _browse_url(base_url: str, key: str) -> str:
    return f"{base_url}/browse/{key}"


async def create_issue(
    summary: str,
    description: str,
    project_key: Optional[str] = None,
    issue_type: Optional[str] = None,
    labels: Optional[list[str]] = None,
) -> dict:
    base_url, pat, default_project, default_type = _require_config()
    project = project_key or default_project
    itype = issue_type or default_type

    payload: dict = {
        "fields": {
            "project": {"key": project},
            "summary": summary[:250],
            "description": description,
            "issuetype": {"name": itype},
        }
    }
    if labels:
        payload["fields"]["labels"] = labels

    headers = {
        "Authorization": f"Bearer {pat}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    url = f"{base_url}/rest/api/2/issue"

    async with httpx.AsyncClient(verify=settings.jira_verify_ssl, timeout=30.0) as client:
        resp = await client.post(url, json=payload, headers=headers)

    if resp.status_code >= 300:
        logger.error("Jira create_issue failed: %s %s", resp.status_code, resp.text)
        raise JiraApiError(resp.status_code, resp.text)

    data = resp.json()
    key = data.get("key", "")
    return {
        "key": key,
        "id": data.get("id"),
        "url": _browse_url(base_url, key) if key else None,
        "raw": data,
    }
