from __future__ import annotations

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM: custom company proxy only
    proxy_base_url: str = Field(default="")
    proxy_chat_path: str = "/v1/chat/completions"
    proxy_model: str = Field(default="")
    proxy_token_url: str = Field(default="")
    proxy_token_client_id: str = Field(default="")
    proxy_token_client_secret: str = Field(default="")
    proxy_token_username: str = Field(default="")
    proxy_token_password: str = Field(default="")
    proxy_token_scope: str = "security"
    proxy_token_grant_type: str = "password"
    proxy_verify_ssl: bool = True
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "LLM_Api_Key"),
    )
    x_ibm_client_id: str = Field(
        default="",
        validation_alias=AliasChoices("X_IBM_CLIENT_ID", "X-IBM-Client-Id"),
    )
    x_ibm_client_secret: str = Field(
        default="",
        validation_alias=AliasChoices("X_IBM_CLIENT_SECRET", "X-IBM-Client-Secret"),
    )

    # App
    log_file_path: str = "./sample.log"
    scan_interval_seconds: int = 300
    sqlite_db_path: str = "./data/errors.db"
    uipath_projects_dir: str = "./uipath-projects"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Jira (on-premises / Data Center) — Personal Access Token auth
    jira_base_url: str = Field(default="")
    jira_pat: str = Field(default="")
    jira_project_key: str = Field(default="")
    jira_issue_type: str = "Task"
    jira_verify_ssl: bool = True

    def proxy_url(self, path_or_url: str, setting_name: str) -> str:
        if not path_or_url:
            raise ValueError(f"{setting_name} must be set")
        if path_or_url.startswith(("http://", "https://")):
            return path_or_url
        if not self.proxy_base_url:
            raise ValueError(
                f"PROXY_BASE_URL must be set when {setting_name} is relative"
            )
        return f"{self.proxy_base_url.rstrip('/')}/{path_or_url.lstrip('/')}"


settings = Settings()
