from __future__ import annotations

import uuid
from typing import Any
from typing import AsyncGenerator

import httpx
from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from config import settings

APP_NAME = "log_analyzer"
AGENT_USER_ID = "system"

LOG_ANALYZER_INSTRUCTION = """
You are a UiPath automation expert and RPA developer.
You will receive a UiPath error log entry and, when available, the relevant XAML source code snippet from the process that caused the error.

Respond in plain text only - no JSON, no markdown, no code blocks.
Write the entire analysis report in Turkish, including section headings and fix steps.
Keep XAML element names, file names, activity names, attributes, and error messages exactly as they appear in the source.
Structure your response exactly as:

HATALI AKTİVİTE: <aktivite adı ve varsa dosya adı>

KÖK NEDEN: <2-3 cümlelik açıklama>

ÇÖZÜM ADIMLARI:
1. <adım>
2. <adım>
3. <adım>

Be specific and reference XAML element names and attributes directly.
"""


def _require_settings(values: dict[str, str]) -> None:
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(f"Missing required env value(s): {', '.join(missing)}")


def _proxy_extra_headers() -> dict[str, str]:
    _require_settings(
        {
            "LLM_API_KEY": settings.llm_api_key,
            "X_IBM_CLIENT_ID": settings.x_ibm_client_id,
            "X_IBM_CLIENT_SECRET": settings.x_ibm_client_secret,
        }
    )
    return {
        "LLM_Api_Key": settings.llm_api_key,
        "X-IBM-Client-Id": settings.x_ibm_client_id,
        "X-IBM-Client-Secret": settings.x_ibm_client_secret,
    }


def _content_text(content: types.Content) -> str:
    return "\n".join(
        part.text for part in content.parts or [] if hasattr(part, "text") and part.text
    )


def _message_role(role: str | None) -> str:
    if role == "model":
        return "assistant"
    return role or "user"


def _messages_from_request(llm_request: LlmRequest) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if llm_request.config.system_instruction:
        messages.append(
            {
                "role": "system",
                "content": str(llm_request.config.system_instruction),
            }
        )

    for content in llm_request.contents:
        text = _content_text(content)
        if text:
            messages.append({"role": _message_role(content.role), "content": text})
    return messages


def _response_text(data: dict[str, Any]) -> str:
    if data.get("choices"):
        choice = data["choices"][0]
        message = choice.get("message") or {}
        return message.get("content") or choice.get("text") or ""
    if isinstance(data.get("message"), dict):
        return data["message"].get("content", "")
    return data.get("output_text") or data.get("text") or data.get("response") or ""


class CustomProxyLlm(BaseLlm):
    access_token: str

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        if stream:
            raise ValueError("Custom proxy LLM does not support streaming")

        payload: dict[str, Any] = {"messages": _messages_from_request(llm_request)}
        if self.model:
            payload["model"] = self.model

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.access_token}",
            **_proxy_extra_headers(),
        }
        async with httpx.AsyncClient(verify=settings.proxy_verify_ssl) as client:
            response = await client.post(
                settings.proxy_url(settings.proxy_chat_path, "PROXY_CHAT_PATH"),
                headers=headers,
                json=payload,
                timeout=120,
            )
            response.raise_for_status()

        text = _response_text(response.json())
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            model_version=self.model,
        )


def build_log_analyzer_agent(access_token: str) -> LlmAgent:
    _require_settings({"PROXY_MODEL": settings.proxy_model})
    model = CustomProxyLlm(model=settings.proxy_model, access_token=access_token)
    return LlmAgent(
        name="uipath_log_analyzer",
        model=model,
        instruction=LOG_ANALYZER_INSTRUCTION,
        description="Analyzes UiPath error logs and recommends concrete fixes.",
    )


async def run_log_analyzer_agent(prompt: str, access_token: str) -> str:
    session_service = InMemorySessionService()
    session_id = str(uuid.uuid4())
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=AGENT_USER_ID,
        session_id=session_id,
    )

    runner = Runner(
        agent=build_log_analyzer_agent(access_token),
        app_name=APP_NAME,
        session_service=session_service,
    )
    content = types.Content(role="user", parts=[types.Part(text=prompt)])
    final_response = ""

    async for event in runner.run_async(
        user_id=AGENT_USER_ID,
        session_id=session_id,
        new_message=content,
    ):
        if event.is_final_response():
            parts = getattr(event.content, "parts", [])
            final_response = "\n".join(
                part.text for part in parts if hasattr(part, "text") and part.text
            )
    return final_response
