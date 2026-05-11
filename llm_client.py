from __future__ import annotations

import httpx

from agents import run_log_analyzer_agent
from config import settings


def _build_prompt(error_row: dict, xaml_context: str) -> str:
    return f"""Error Details:
- Time: {error_row.get('time', '')}
- Process: {error_row.get('process', '')}
- Robot: {error_row.get('robot_name', '')}
- Message: {error_row.get('message', '')}

Relevant XAML Source Code:
{xaml_context if xaml_context else "No XAML source found for this process."}
"""


async def analyze_error(error_row: dict, xaml_context: str) -> str:
    prompt = _build_prompt(error_row, xaml_context)
    return await _call_proxy_adk(prompt)


def _require_env(values: dict[str, str]) -> None:
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(f"Missing required env value(s): {', '.join(missing)}")


def _token_form_data() -> dict[str, str]:
    _require_env(
        {
            "PROXY_TOKEN_CLIENT_ID": settings.proxy_token_client_id,
            "PROXY_TOKEN_CLIENT_SECRET": settings.proxy_token_client_secret,
            "PROXY_TOKEN_USERNAME": settings.proxy_token_username,
            "PROXY_TOKEN_PASSWORD": settings.proxy_token_password,
        }
    )
    return {
        "client_id": settings.proxy_token_client_id,
        "client_secret": settings.proxy_token_client_secret,
        "username": settings.proxy_token_username,
        "password": settings.proxy_token_password,
        "scope": settings.proxy_token_scope,
        "grant_type": settings.proxy_token_grant_type,
    }


async def _fetch_proxy_access_token(client: httpx.AsyncClient) -> str:
    token_url = settings.proxy_url(settings.proxy_token_url, "PROXY_TOKEN_URL")
    resp = await client.post(
        token_url,
        data=_token_form_data(),
        headers={"Accept": "application/json"},
        timeout=60,
    )
    resp.raise_for_status()

    access_token = resp.json().get("access_token")
    if not access_token:
        raise ValueError("Token response did not include access_token")
    return access_token


async def _call_proxy_adk(prompt: str) -> str:
    if not settings.proxy_base_url:
        raise ValueError("PROXY_BASE_URL must be set")

    async with httpx.AsyncClient(verify=settings.proxy_verify_ssl) as client:
        access_token = await _fetch_proxy_access_token(client)

    return await run_log_analyzer_agent(prompt, access_token)
