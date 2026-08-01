from __future__ import annotations

from dataclasses import dataclass

import requests


GRAPH_ROOT = "https://graph.microsoft.com/v1.0"


class GraphEmailError(RuntimeError):
    """Raised when Microsoft Graph authentication or email delivery fails."""


@dataclass(frozen=True)
class GraphEmailClient:
    tenant_id: str
    client_id: str
    client_secret: str
    sender: str

    def _get_access_token(self) -> str:
        token_url = (
            f"https://login.microsoftonline.com/{self.tenant_id}"
            "/oauth2/v2.0/token"
        )

        response = requests.post(
            token_url,
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            },
            timeout=30,
        )

        if not response.ok:
            raise GraphEmailError(
                "Microsoft Graph token request failed "
                f"({response.status_code}): {response.text}"
            )

        token = response.json().get("access_token")
        if not token:
            raise GraphEmailError(
                "Microsoft Graph token response did not contain access_token."
            )

        return str(token)

    def send_email(
        self,
        *,
        subject: str,
        body: str,
        recipients: list[str],
        content_type: str = "HTML",
        save_to_sent_items: bool = True,
    ) -> None:
        token = self._get_access_token()

        endpoint = f"{GRAPH_ROOT}/users/{self.sender}/sendMail"
        payload = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": content_type,
                    "content": body,
                },
                "toRecipients": [
                    {"emailAddress": {"address": recipient}}
                    for recipient in recipients
                ],
            },
            "saveToSentItems": save_to_sent_items,
        }

        response = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )

        if response.status_code != 202:
            raise GraphEmailError(
                "Microsoft Graph sendMail request failed "
                f"({response.status_code}): {response.text}"
            )
