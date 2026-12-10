"""Gmail read-only watcher that extracts updates, checks safety, and updates matching rows."""

import base64
import json
from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol

from app.db.repository import Repository
from app.models.schemas import Opportunity, OpportunityStatus
from app.services.extractor import LLMClient, extract_opportunity
from app.services.retry import retry_with_backoff
from app.services.shield import mask_pii, scan_untrusted_input
from app.services.validator import evaluate_policy


@dataclass
class EmailMessage:
    message_id: str
    subject: str
    sender: str
    body: str


class GmailClientProtocol(Protocol):
    def fetch_recent_messages(self, max_results: int = 10) -> list[EmailMessage]:
        ...


def _decode_b64(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8", errors="replace")


def _extract_body_from_payload(payload: dict[str, Any]) -> str:
    if payload.get("body", {}).get("data"):
        return _decode_b64(payload["body"]["data"])
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            return _decode_b64(part["body"]["data"])
    return ""


class GoogleGmailClient:
    """Thin read-only Gmail API v1 client."""

    def __init__(self, creds: Any) -> None:
        from googleapiclient.discovery import build

        self._service = build("gmail", "v1", credentials=creds, cache_discovery=False)

    def fetch_recent_messages(self, max_results: int = 10) -> list[EmailMessage]:
        listing = (
            self._service.users()
            .messages()
            .list(userId="me", maxResults=max_results, q="newer_than:7d")
            .execute()
        )
        messages: list[EmailMessage] = []
        for item in listing.get("messages", []):
            msg_id = item["id"]
            full = (
                self._service.users()
                .messages()
                .get(userId="me", id=msg_id, format="full")
                .execute()
            )
            payload = full.get("payload", {})
            headers = {
                h["name"].lower(): h["value"]
                for h in payload.get("headers", [])
            }
            body = _extract_body_from_payload(payload) or full.get("snippet", "")
            messages.append(
                EmailMessage(
                    message_id=msg_id,
                    subject=headers.get("subject", ""),
                    sender=headers.get("from", ""),
                    body=body,
                )
            )
        return messages


class GmailWatcher:
    """Polls Gmail, guards against prompt injection, and updates matching opportunities."""

    def __init__(
        self,
        repo: Repository,
        gmail_client: Optional[GmailClientProtocol] = None,
        llm_client: Optional[LLMClient] = None,
        on_updated: Optional[Callable[[Opportunity], None]] = None,
        on_notify: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.repo = repo
        self.gmail_client = gmail_client
        self.llm_client = llm_client
        self.on_updated = on_updated
        self.on_notify = on_notify

    def poll_and_process(self, max_results: int = 10) -> dict[str, int]:
        if self.gmail_client is None:
            return {"processed": 0, "updated": 0, "asked": 0, "blocked": 0, "skipped": 0}
        messages = retry_with_backoff(
            lambda: self.gmail_client.fetch_recent_messages(max_results=max_results)
        )
        return self.process_messages(messages)

    def process_messages(self, messages: list[EmailMessage]) -> dict[str, int]:
        stats = {"processed": 0, "updated": 0, "asked": 0, "blocked": 0, "skipped": 0}

        for msg in messages:
            if self.repo.has_update_message(msg.message_id):
                stats["skipped"] += 1
                continue

            stats["processed"] += 1
            raw_text = f"From: {msg.sender}\nSubject: {msg.subject}\n\n{msg.body}"
            shield = scan_untrusted_input(raw_text)

            if shield.is_flagged:
                self.repo.mark_message_seen(msg.message_id, "blocked")
                self.repo.log_audit(
                    actor="gmail_watcher",
                    action="scan_email",
                    input_summary=mask_pii(f"{msg.subject} | {msg.sender}")[:200],
                    decision="block",
                    reason=f"Hidden instruction detected: {', '.join(shield.reasons)}",
                    result="blocked",
                )
                stats["blocked"] += 1
                if self.on_notify:
                    self.on_notify(
                        f"Blocked suspicious email '{msg.subject}' ({', '.join(shield.reasons)})."
                    )
                continue

            ext_res = extract_opportunity(shield.sanitized_text, client=self.llm_client)
            matches: list[Opportunity] = []
            if ext_res.opportunity and ext_res.opportunity.company:
                matches = self.repo.find_duplicates(
                    ext_res.opportunity.company,
                    ext_res.opportunity.role,
                    ext_res.opportunity.link,
                )

            decision = evaluate_policy(
                ext_res.opportunity,
                shield,
                matches,
                is_new_capture=False,
                repo=self.repo,
                actor="gmail_watcher",
                raw_summary=msg.subject,
            )

            if decision.action == "block":
                self.repo.mark_message_seen(msg.message_id, "blocked")
                stats["blocked"] += 1
                continue

            if decision.action == "auto" and ext_res.opportunity and len(matches) == 1:
                target = matches[0]
                ext = ext_res.opportunity
                updated = self.repo.update_opportunity(
                    target.id,
                    status=ext.status,
                    round=ext.round or target.round,
                    next_step=ext.next_step or target.next_step,
                    due_at=ext.due_at or target.due_at,
                )
                self.repo.add_update(
                    target.id,
                    source="gmail",
                    source_message_id=msg.message_id,
                    summary=ext.summary or msg.subject,
                )
                if updated and self.on_updated:
                    self.on_updated(updated)
                stats["updated"] += 1
                if self.on_notify and updated:
                    self.on_notify(
                        f"Updated #{updated.id} {updated.company} -> {updated.status.value} "
                        f"({updated.round or 'update'})"
                    )
                continue

            # ask_user path (0 matches, >1 matches, Rejected, low confidence, or missing date)
            stats["asked"] += 1
            if ext_res.opportunity and len(matches) == 1:
                ext = ext_res.opportunity
                payload = {
                    "kind": "update_opportunity",
                    "source": "gmail",
                    "source_message_id": msg.message_id,
                    "opportunity_id": matches[0].id,
                    "summary": ext.summary or msg.subject,
                    "updates": {
                        "status": ext.status.value,
                        "round": ext.round or matches[0].round,
                        "next_step": ext.next_step or matches[0].next_step,
                        "due_at": ext.due_at or matches[0].due_at,
                    },
                }
            elif ext_res.opportunity:
                payload = {
                    "kind": "new_capture",
                    "source": "gmail",
                    "extracted": ext_res.opportunity.model_dump(mode="json"),
                }
            else:
                payload = {"kind": "manual", "subject": msg.subject}

            question_text = (
                f"Gmail update '{msg.subject}': "
                + (" ".join(decision.questions) if decision.questions else "Please confirm.")
                + " Reply 'yes' to apply or 'no' to skip."
            )
            self.repo.add_pending_question(json.dumps(payload), question_text)
            self.repo.mark_message_seen(msg.message_id, "asked")
            if self.on_notify:
                self.on_notify(question_text)

        return stats
