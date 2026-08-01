from __future__ import annotations

from typing import Any

from supabase import Client


TABLE_NAME = "service_failure_events"
SCHEMA_NAME = "data"


def log_failure_event(
    *,
    client: Client,
    unit_name: str,
    hostname: str,
    environment: str,
    occurred_at_utc: str,
    systemd_active_state: str | None,
    systemd_sub_state: str | None,
    systemd_result: str | None,
    exit_code: str | None,
    exit_status: str | None,
    status_output: str,
    journal_output: str,
    email_sent: bool,
    email_error: str | None,
    discord_sent: bool,
    discord_error: str | None,
) -> int | None:
    payload: dict[str, Any] = {
        "unit_name": unit_name,
        "hostname": hostname,
        "environment": environment,
        "occurred_at_utc": occurred_at_utc,
        "systemd_active_state": systemd_active_state,
        "systemd_sub_state": systemd_sub_state,
        "systemd_result": systemd_result,
        "exit_code": exit_code,
        "exit_status": exit_status,
        "status_output": status_output,
        "journal_output": journal_output,
        "email_sent": email_sent,
        "email_error": email_error,
        "discord_sent": discord_sent,
        "discord_error": discord_error,
    }

    response = (
        client.schema(SCHEMA_NAME)
        .table(TABLE_NAME)
        .insert(payload)
        .execute()
    )

    rows = response.data or []
    if not rows:
        return None

    event_id = rows[0].get("failure_event_id")
    return int(event_id) if event_id is not None else None
