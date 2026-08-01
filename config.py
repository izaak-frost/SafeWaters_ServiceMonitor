from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)


def require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is missing or empty in {ENV_FILE}.")
    return value


def optional_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def parse_recipients(raw_value: str) -> list[str]:
    recipients = [
        value.strip()
        for value in raw_value.replace(";", ",").split(",")
        if value.strip()
    ]
    if not recipients:
        raise RuntimeError("ALERT_RECIPIENTS is missing or empty.")
    return recipients


@dataclass(frozen=True)
class Settings:
    graph_client_id: str
    graph_tenant_id: str
    graph_client_secret: str
    graph_sender: str
    alert_recipients: list[str]
    supabase_url: str
    supabase_service_api_key: str
    discord_webhook: str
    hostname: str
    environment: str

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            graph_client_id=require_env("MS_GRAPH_CLIENT_ID"),
            graph_tenant_id=require_env("MS_GRAPH_TENANT_ID"),
            graph_client_secret=require_env("MS_GRAPH_CLIENT_SECRET"),
            graph_sender=require_env("MS_GRAPH_SENDER"),
            alert_recipients=parse_recipients(require_env("ALERT_RECIPIENTS")),
            supabase_url=require_env("SUPABASE_URL"),
            supabase_service_api_key=require_env("SUPABASE_SERVICE_API_KEY"),
            discord_webhook=optional_env("DISCORD_WEBHOOK"),
            hostname=optional_env("HOSTNAME", socket.gethostname()),
            environment=optional_env("ENVIRONMENT", "Production"),
        )
