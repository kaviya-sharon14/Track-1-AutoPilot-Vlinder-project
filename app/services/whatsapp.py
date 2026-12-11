"""Official Meta WhatsApp Cloud API reminder sender (env-only secrets, masked logs)."""

from datetime import datetime
from typing import Any, Optional

import httpx

from app.config import settings
from app.db.repository import Repository
from app.models.schemas import Opportunity
from app.services.retry import retry_with_backoff


def _human_date(iso: str) -> str:
    if not iso:
        return "Not mentioned"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y, %I:%M %p").lstrip("0")
    except ValueError:
        return iso


def format_whatsapp_reminder(opp: Opportunity) -> str:
    """Format a clear WhatsApp reminder with applied date, next round, task, and official link."""
    applied_str = _human_date(opp.created_at)
    next_date_str = _human_date(opp.due_at or opp.start_date or opp.registration_deadline)
    rnd = opp.round or opp.status.value
    action = opp.next_step or "Check the official portal and attend/submit on time."
    link_line = opp.link or "Link not mentioned"
    return (
        f"ApplyPilot Reminder: {opp.company} ({opp.role or opp.type.value})\n"
        f"Applied on: {applied_str}\n"
        f"Next round: {rnd} on {next_date_str}\n"
        f"What to do: {action}\n"
        f"Official link: {link_line}"
    )


class WhatsAppNotifier:
    """Sends reminders via the official WhatsApp Cloud API without exposing phone numbers."""

    def __init__(
        self,
        repo: Optional[Repository] = None,
        access_token: str = "",
        phone_number_id: str = "",
        recipient_number: str = "",
        template_name: str = "",
        use_template: Optional[bool] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.repo = repo
        self.access_token = access_token or settings.whatsapp_access_token
        self.phone_number_id = phone_number_id or settings.whatsapp_phone_number_id
        self.recipient_number = recipient_number or settings.whatsapp_recipient_number
        self.template_name = template_name or settings.whatsapp_template_name
        self.use_template = settings.whatsapp_use_template if use_template is None else use_template
        self._http_client = http_client

    def __repr__(self) -> str:
        return f"WhatsAppNotifier(configured={self.is_configured}, use_template={self.use_template})"

    @property
    def is_configured(self) -> bool:
        return bool(self.access_token and self.phone_number_id and self.recipient_number)

    def build_payload(self, text: str, opp: Optional[Opportunity] = None) -> dict[str, Any]:
        to_clean = "".join(ch for ch in self.recipient_number if ch.isdigit())
        if self.use_template:
            event_name = opp.company if opp else "ApplyPilot"
            when_str = _human_date(opp.due_at) if opp and opp.due_at else "Upcoming"
            action_str = (opp.next_step if opp and opp.next_step else text)[:120]
            link_str = (opp.link if opp and opp.link else "http://127.0.0.1:8000")
            return {
                "messaging_product": "whatsapp",
                "to": to_clean,
                "type": "template",
                "template": {
                    "name": self.template_name,
                    "language": {"code": "en"},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [
                                {"type": "text", "text": event_name},
                                {"type": "text", "text": when_str},
                                {"type": "text", "text": action_str},
                                {"type": "text", "text": link_str},
                            ],
                        }
                    ],
                },
            }

        return {
            "messaging_product": "whatsapp",
            "to": to_clean,
            "type": "text",
            "text": {"preview_url": True, "body": text},
        }

    def send_reminder(self, text: str, opp: Optional[Opportunity] = None) -> bool:
        if not self.is_configured:
            return False

        url = f"https://graph.facebook.com/v21.0/{self.phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
        payload = self.build_payload(text, opp=opp)

        def _post() -> None:
            if self._http_client is not None:
                resp = self._http_client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
            else:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()

        try:
            retry_with_backoff(_post)
            if self.repo:
                self.repo.log_audit(
                    actor="whatsapp",
                    action="send_reminder",
                    input_summary=f"recipient=[REDACTED] | {opp.company if opp else 'digest'}"[:180],
                    decision="auto",
                    reason="Scheduled reminder via WhatsApp Cloud API",
                    result="sent",
                )
            return True
        except Exception as exc:
            if self.repo:
                self.repo.log_audit(
                    actor="whatsapp",
                    action="send_reminder",
                    input_summary="recipient=[REDACTED]",
                    decision="auto",
                    reason="WhatsApp Cloud API call failed after retries",
                    result=f"error: {type(exc).__name__}",
                )
            return False
