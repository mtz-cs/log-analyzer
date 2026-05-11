from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from analysis_service import process_log_file
from config import settings
from error_cache import get_all_errors, get_error, get_stats, set_jira
from jira_client import JiraApiError, JiraConfigError, create_issue

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


class JiraCreateRequest(BaseModel):
    summary: str | None = None
    project_key: str | None = None
    issue_type: str | None = None
    extra_description: str | None = None
    labels: list[str] | None = None


@router.get("/errors")
async def list_errors(limit: int = 50, offset: int = 0):
    return get_all_errors(limit=limit, offset=offset)


@router.get("/errors/{hash_}")
async def get_error_detail(hash_: str):
    result = get_error(hash_)
    if not result:
        raise HTTPException(status_code=404, detail="Error not found")
    return result


@router.get("/stats")
async def stats():
    return get_stats()


@router.post("/analyze")
async def trigger_analysis():
    result = await process_log_file(settings.log_file_path)
    logger.info("Manual analysis finished: %s", result)
    return {"status": "ok", **result}


def _build_jira_description(err: dict, extra: str | None) -> str:
    parts = [
        f"h3. Error",
        "{code}" + (err.get("error_text") or "") + "{code}",
        "",
        f"*Process:* {err.get('process_name') or '-'}",
        f"*Robot:* {err.get('robot_name') or '-'}",
        f"*Hash:* {err.get('hash')}",
        f"*First seen:* {err.get('first_seen') or '-'}",
        f"*Last seen:* {err.get('last_seen') or '-'}",
        f"*Occurrences:* {err.get('occurrence_count')}",
    ]
    rec = err.get("recommendation")
    if rec:
        parts += ["", "h3. AI Recommendation", rec]
    xaml = err.get("xaml_snippet")
    if xaml:
        parts += ["", "h3. XAML Snippet", "{code:xml}", xaml, "{code}"]
    if extra:
        parts += ["", "h3. Notes", extra]
    return "\n".join(parts)


@router.post("/errors/{hash_}/jira")
async def create_jira_for_error(hash_: str, body: JiraCreateRequest | None = None):
    err = get_error(hash_)
    if not err:
        raise HTTPException(status_code=404, detail="Error not found")
    if err.get("jira_key"):
        return {
            "status": "exists",
            "key": err["jira_key"],
            "url": err.get("jira_url"),
        }

    body = body or JiraCreateRequest()
    process = err.get("process_name") or "Unknown"
    err_text = (err.get("error_text") or "").strip().splitlines()[0] if err.get("error_text") else ""
    summary = body.summary or f"[UiPath] {process}: {err_text}" or f"[UiPath] {process} error"
    description = _build_jira_description(err, body.extra_description)

    try:
        result = await create_issue(
            summary=summary,
            description=description,
            project_key=body.project_key,
            issue_type=body.issue_type,
            labels=body.labels,
        )
    except JiraConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except JiraApiError as e:
        raise HTTPException(status_code=502, detail=f"Jira API error {e.status_code}: {e.body}")
    except Exception:
        logger.exception("Unexpected error calling Jira")
        raise HTTPException(status_code=500, detail="Failed to create Jira issue")

    set_jira(hash_, result["key"], result["url"] or "")
    return {"status": "created", "key": result["key"], "url": result["url"]}
