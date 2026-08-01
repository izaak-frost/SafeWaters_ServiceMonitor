#!/usr/bin/env python3
"""Record and notify when a SafeWaters systemd unit fails."""

from __future__ import annotations

import html
import subprocess
import sys
from datetime import datetime, timezone

from config import Settings
from resources.discord import (
    DiscordNotificationError,
    send_discord_notification,
)
from resources.graph_email import GraphEmailClient, GraphEmailError
from resources.service_event_logger import log_failure_event
from resources.supabase_client import create_supabase_client


MAX_LOG_CHARACTERS = 30_000
DEFAULT_LOG_LINES = 150


def run_command(command: list[str]) -> str:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Unable to run {' '.join(command)}: {exc}"

    output_parts: list[str] = []

    if result.stdout.strip():
        output_parts.append(result.stdout.strip())

    if result.stderr.strip():
        output_parts.append(f"STDERR:\n{result.stderr.strip()}")

    return "\n\n".join(output_parts) or "No output returned."


def get_service_status(unit_name: str) -> str:
    return run_command(
        ["systemctl", "--no-pager", "--full", "status", unit_name]
    )


def get_service_logs(unit_name: str) -> str:
    output = run_command(
        [
            "journalctl",
            "--no-pager",
            "--utc",
            "--unit",
            unit_name,
            "--lines",
            str(DEFAULT_LOG_LINES),
        ]
    )

    if len(output) > MAX_LOG_CHARACTERS:
        return (
            "[Earlier log output truncated]\n\n"
            + output[-MAX_LOG_CHARACTERS:]
        )

    return output


def get_systemd_properties(unit_name: str) -> dict[str, str | None]:
    output = run_command(
        [
            "systemctl",
            "show",
            unit_name,
            "--property=ActiveState",
            "--property=SubState",
            "--property=Result",
            "--property=ExecMainCode",
            "--property=ExecMainStatus",
        ]
    )

    properties: dict[str, str | None] = {
        "ActiveState": None,
        "SubState": None,
        "Result": None,
        "ExecMainCode": None,
        "ExecMainStatus": None,
    }

    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in properties:
            properties[key] = value or None

    return properties


def build_text_body(
    *,
    unit_name: str,
    hostname: str,
    environment: str,
    occurred_at: str,
    properties: dict[str, str | None],
    status_output: str,
    journal_output: str,
) -> str:
    return f"""SafeWaters service failure detected.

Service: {unit_name}
Environment: {environment}
Server: {hostname}
Detected at: {occurred_at}
Active state: {properties.get("ActiveState")}
Sub state: {properties.get("SubState")}
Result: {properties.get("Result")}
Exit code: {properties.get("ExecMainCode")}
Exit status: {properties.get("ExecMainStatus")}

SYSTEMD STATUS
==============
{status_output}

RECENT JOURNAL LOGS
===================
{journal_output}
"""


def build_html_body(
    *,
    unit_name: str,
    hostname: str,
    environment: str,
    occurred_at: str,
    properties: dict[str, str | None],
    status_output: str,
    journal_output: str,
) -> str:
    rows = [
        ("Service", unit_name),
        ("Environment", environment),
        ("Server", hostname),
        ("Detected at", occurred_at),
        ("Active state", properties.get("ActiveState") or "Unknown"),
        ("Sub state", properties.get("SubState") or "Unknown"),
        ("Result", properties.get("Result") or "Unknown"),
        ("Exit code", properties.get("ExecMainCode") or "Unknown"),
        ("Exit status", properties.get("ExecMainStatus") or "Unknown"),
    ]

    table_rows = "\n".join(
        "<tr>"
        '<td style="padding:4px 12px 4px 0;"><strong>'
        f"{html.escape(label)}</strong></td>"
        f"<td>{html.escape(value)}</td>"
        "</tr>"
        for label, value in rows
    )

    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>SafeWaters service failure</title>
</head>
<body style="font-family:Arial,sans-serif;color:#1f2937;">
    <h2 style="color:#b91c1c;">SafeWaters service failure</h2>
    <table style="border-collapse:collapse;margin-bottom:20px;">
        {table_rows}
    </table>

    <h3>Systemd status</h3>
    <pre style="background:#f3f4f6;border:1px solid #d1d5db;
        padding:12px;white-space:pre-wrap;word-break:break-word;">{
        html.escape(status_output)
    }</pre>

    <h3>Recent journal logs</h3>
    <pre style="background:#f3f4f6;border:1px solid #d1d5db;
        padding:12px;white-space:pre-wrap;word-break:break-word;">{
        html.escape(journal_output)
    }</pre>
</body>
</html>
"""


def main() -> int:
    settings = Settings.from_environment()

    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print(
            "Usage: notify_service_failure.py <systemd-unit-name>",
            file=sys.stderr,
        )
        return 2

    unit_name = sys.argv[1].strip()
    occurred_at_datetime = datetime.now(timezone.utc)
    occurred_at_iso = occurred_at_datetime.isoformat()
    occurred_at_display = occurred_at_datetime.strftime(
        "%d/%m/%Y %H:%M:%S UTC"
    )

    print(f"Preparing failure alert for {unit_name}...", flush=True)

    status_output = get_service_status(unit_name)
    journal_output = get_service_logs(unit_name)
    properties = get_systemd_properties(unit_name)

    subject = (
        f"[SafeWaters][{settings.environment}] Service failed: "
        f"{unit_name} on {settings.hostname}"
    )

    text_body = build_text_body(
        unit_name=unit_name,
        hostname=settings.hostname,
        environment=settings.environment,
        occurred_at=occurred_at_display,
        properties=properties,
        status_output=status_output,
        journal_output=journal_output,
    )

    html_body = build_html_body(
        unit_name=unit_name,
        hostname=settings.hostname,
        environment=settings.environment,
        occurred_at=occurred_at_display,
        properties=properties,
        status_output=status_output,
        journal_output=journal_output,
    )

    email_sent = False
    email_error: str | None = None
    discord_sent = False
    discord_error: str | None = None

    try:
        GraphEmailClient(
            tenant_id=settings.graph_tenant_id,
            client_id=settings.graph_client_id,
            client_secret=settings.graph_client_secret,
            sender=settings.graph_sender,
        ).send_email(
            subject=subject,
            body=html_body,
            recipients=settings.alert_recipients,
            content_type="HTML",
            save_to_sent_items=True,
        )
        email_sent = True
        print(
            "Email notification accepted by Microsoft Graph for: "
            + ", ".join(settings.alert_recipients),
            flush=True,
        )
    except GraphEmailError as exc:
        email_error = str(exc)
        print(f"Failed to send Graph email: {exc}", file=sys.stderr)
        print(text_body, file=sys.stderr)

    if settings.discord_webhook:
        try:
            send_discord_notification(
                webhook_url=settings.discord_webhook,
                unit_name=unit_name,
                hostname=settings.hostname,
                environment=settings.environment,
                occurred_at=occurred_at_display,
                result=properties.get("Result"),
            )
            discord_sent = True
            print("Discord notification sent.", flush=True)
        except DiscordNotificationError as exc:
            discord_error = str(exc)
            print(f"Failed to send Discord notification: {exc}", file=sys.stderr)

    supabase_error: str | None = None
    try:
        client = create_supabase_client(
            url=settings.supabase_url,
            service_api_key=settings.supabase_service_api_key,
        )
        event_id = log_failure_event(
            client=client,
            unit_name=unit_name,
            hostname=settings.hostname,
            environment=settings.environment,
            occurred_at_utc=occurred_at_iso,
            systemd_active_state=properties.get("ActiveState"),
            systemd_sub_state=properties.get("SubState"),
            systemd_result=properties.get("Result"),
            exit_code=properties.get("ExecMainCode"),
            exit_status=properties.get("ExecMainStatus"),
            status_output=status_output,
            journal_output=journal_output,
            email_sent=email_sent,
            email_error=email_error,
            discord_sent=discord_sent,
            discord_error=discord_error,
        )
        print(f"Supabase failure event recorded: {event_id}", flush=True)
    except Exception as exc:
        supabase_error = str(exc)
        print(
            f"Failed to record failure event in Supabase: {exc}",
            file=sys.stderr,
        )

    # Return failure only when every configured delivery/audit mechanism failed.
    delivered_or_recorded = email_sent or discord_sent or supabase_error is None
    return 0 if delivered_or_recorded else 1


if __name__ == "__main__":
    raise SystemExit(main())
