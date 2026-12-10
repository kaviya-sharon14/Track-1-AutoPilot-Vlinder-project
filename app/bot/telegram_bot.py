"""Telegram Bot API integration (owner-only) for capture, confirmation, and lookup."""

import os
import tempfile
from typing import Any, Callable, Optional

import httpx

from app.config import settings
from app.db.repository import Repository
from app.models.schemas import Opportunity, OpportunityStatus
from app.services.extractor import LLMClient
from app.services.pipeline import confirm_pending_question, format_call_ready_lookup, process_capture


class TelegramBot:
    """Minimal Telegram Bot API client with strict owner chat_id enforcement."""

    def __init__(
        self,
        repo: Repository,
        token: str = "",
        owner_chat_id: str = "",
        llm_client: Optional[LLMClient] = None,
        on_saved: Optional[Callable[[Opportunity], None]] = None,
        on_check_now: Optional[Callable[[], str]] = None,
    ) -> None:
        self.repo = repo
        self.token = token or settings.telegram_bot_token
        self.owner_chat_id = str(owner_chat_id or settings.telegram_owner_chat_id).strip()
        self.llm_client = llm_client
        self.on_saved = on_saved
        self.on_check_now = on_check_now
        self._last_update_id = 0

    @property
    def base_url(self) -> str:
        return f"https://api.telegram.org/bot{self.token}"

    def is_authorized(self, chat_id: int | str) -> bool:
        return bool(self.owner_chat_id) and str(chat_id) == self.owner_chat_id

    def send_message(self, chat_id: int | str, text: str) -> bool:
        if not self.token:
            return False
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{self.base_url}/sendMessage",
                json={"chat_id": str(chat_id), "text": text},
            )
            return resp.status_code == 200

    def notify_owner(self, text: str) -> bool:
        if not self.owner_chat_id:
            return False
        return self.send_message(self.owner_chat_id, text)

    def download_file_to_temp(self, file_id: str) -> str:
        with httpx.Client(timeout=20.0) as client:
            meta = client.get(f"{self.base_url}/getFile", params={"file_id": file_id})
            meta.raise_for_status()
            file_path = meta.json()["result"]["file_path"]
            file_resp = client.get(f"https://api.telegram.org/file/bot{self.token}/{file_path}")
            file_resp.raise_for_status()

        suffix = os.path.splitext(file_path)[1] or ".jpg"
        fd, temp_path = tempfile.mkstemp(prefix="applypilot_tg_", suffix=suffix)
        with os.fdopen(fd, "wb") as f:
            f.write(file_resp.content)
        return temp_path

    def handle_update(
        self,
        update: dict[str, Any],
        screenshot_path: Optional[str] = None,
        screenshot_paths: Optional[list[str]] = None,
    ) -> Optional[str]:
        """Process a single Telegram update dict and return the reply text (or None if unauthorized)."""
        msg = update.get("message") or update.get("edited_message")
        if not msg:
            return None

        chat_id = msg.get("chat", {}).get("id")
        if not self.is_authorized(chat_id):
            self.repo.log_audit(
                actor="telegram",
                action="auth_check",
                input_summary=f"chat_id={chat_id}",
                decision="block",
                reason="Unauthorized chat_id",
                result="ignored",
            )
            return None

        text = (msg.get("text") or msg.get("caption") or "").strip()
        photos = msg.get("photo") or []

        # 1. Commands
        lower = text.lower()
        if lower in {"/start", "/help"}:
            return (
                "ApplyPilot ready.\n"
                "- Send a job/hackathon link, message, or screenshot to track it.\n"
                "- Send 'Check now' to poll Gmail.\n"
                "- Send '/lookup <company>' for call-ready details.\n"
                "- Send '/submitted <id>' to mark a hackathon submission complete."
            )

        if lower in {"/check", "check now"}:
            if self.on_check_now:
                return self.on_check_now()
            return "Gmail check triggered."

        if lower.startswith("/lookup "):
            return format_call_ready_lookup(self.repo, text[8:].strip())

        if lower.startswith("/submitted "):
            try:
                opp_id = int(text.split()[1])
                opp = self.repo.update_opportunity(opp_id, status=OpportunityStatus.SUBMITTED)
                if opp:
                    if self.on_saved:
                        self.on_saved(opp)
                    return f"Marked #{opp.id} ({opp.company}) as Submitted."
                return f"Opportunity #{opp_id} not found."
            except (IndexError, ValueError):
                return "Usage: /submitted <opportunity_id>"

        if lower == "/list":
            opps = self.repo.list_opportunities()
            if not opps:
                return "No opportunities tracked yet."
            return "\n".join(
                f"#{o.id} {o.company} — {o.role or o.type.value} [{o.status.value}]"
                for o in opps[:10]
            )

        # 2. Pending confirmation reply (yes / no)
        open_qs = self.repo.get_open_pending_questions()
        if open_qs and lower in {"yes", "y", "no", "n", "confirm", "cancel", "skip"} and not photos:
            outcome = confirm_pending_question(
                self.repo, open_qs[-1].id, text, on_saved=self.on_saved
            )
            return outcome.message

        # 3. Screenshot capture (single or multiple "My Applications" screenshots)
        paths_to_process: list[str] = list(screenshot_paths or [])
        if screenshot_path:
            paths_to_process.append(screenshot_path)
        if not paths_to_process:
            if photos:
                paths_to_process.append(self.download_file_to_temp(photos[-1]["file_id"]))
            elif msg.get("document", {}).get("mime_type", "").startswith("image/"):
                paths_to_process.append(self.download_file_to_temp(msg["document"]["file_id"]))

        if paths_to_process:
            replies: list[str] = []
            for idx, local_path in enumerate(paths_to_process, start=1):
                outcome = process_capture(
                    self.repo,
                    text=text,
                    screenshot_path=local_path,
                    source="telegram",
                    llm_client=self.llm_client,
                )
                prefix = f"[Screenshot {idx}/{len(paths_to_process)}]\n" if len(paths_to_process) > 1 else ""
                replies.append(prefix + outcome.message)
            return "\n\n".join(replies)

        # 4. Call-ready lookup heuristic for short single-line queries without URLs
        if text and "http" not in lower and len(text.split()) <= 3 and not any(
            kw in lower for kw in ("applied", "registered", "shortlisted", "interview", "round", "rejected")
        ):
            matches = self.repo.search_by_company(text)
            if matches:
                return format_call_ready_lookup(self.repo, text)

        # 5. Text/link/forwarded message capture
        if text:
            outcome = process_capture(
                self.repo,
                text=text,
                source="telegram",
                llm_client=self.llm_client,
            )
            return outcome.message

        return "Send text, a link, or a screenshot to track an opportunity."

    def poll_once(self) -> int:
        """Fetch and process new Telegram updates once. Returns count processed."""
        if not self.token:
            return 0
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(
                f"{self.base_url}/getUpdates",
                params={"offset": self._last_update_id + 1, "timeout": 0},
            )
            resp.raise_for_status()
            updates = resp.json().get("result", [])

        count = 0
        for upd in updates:
            self._last_update_id = max(self._last_update_id, upd["update_id"])
            reply = self.handle_update(upd)
            if reply:
                chat_id = (upd.get("message") or upd.get("edited_message") or {}).get("chat", {}).get("id")
                if chat_id:
                    self.send_message(chat_id, reply)
            count += 1
        return count
