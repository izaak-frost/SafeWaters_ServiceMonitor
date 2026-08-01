from __future__ import annotations

import requests


class DiscordNotificationError(RuntimeError):
    """Raised when a Discord webhook notification cannot be delivered."""


def send_discord_notification(
    *,
    webhook_url: str,
    unit_name: str,
    hostname: str,
    environment: str,
    occurred_at: str,
    result: str | None,
) -> None:
    if not webhook_url:
        return

    content = (
        f"🚨 **SafeWaters service failure**\n"
        f"**Service:** `{unit_name}`\n"
        f"**Environment:** `{environment}`\n"
        f"**Server:** `{hostname}`\n"
        f"**Detected:** `{occurred_at}`\n"
        f"**Result:** `{result or 'unknown'}`"
    )

    response = requests.post(
        webhook_url,
        json={"content": content},
        timeout=30,
    )

    if response.status_code not in {200, 204}:
        raise DiscordNotificationError(
            "Discord webhook request failed "
            f"({response.status_code}): {response.text}"
        )
