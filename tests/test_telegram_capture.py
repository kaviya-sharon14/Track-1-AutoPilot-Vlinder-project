"""Tests for Phase 4: Telegram owner check, screenshot capture, confirmation, and lookup."""

import json
import os
from typing import Optional

from app.bot.telegram_bot import TelegramBot
from app.db.database import init_db
from app.db.repository import Repository


class StubLLM:
    def __init__(self, payload: dict) -> None:
        self.payload = json.dumps(payload)

    def generate_json(
        self,
        prompt: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/png",
    ) -> str:
        return self.payload


def test_telegram_rejects_non_owner(tmp_path) -> None:
    db_file = str(tmp_path / "tg.db")
    init_db(db_file)
    repo = Repository(db_file)
    bot = TelegramBot(repo=repo, token="fake", owner_chat_id="12345")

    reply = bot.handle_update({"message": {"chat": {"id": 99999}, "text": "/start"}})
    assert reply is None
    logs = repo.list_audit_logs()
    assert logs[0].decision == "block"


def test_telegram_screenshot_capture_confirm_and_lookup(tmp_path) -> None:
    db_file = str(tmp_path / "tg_cap.db")
    init_db(db_file)
    repo = Repository(db_file)

    shot = tmp_path / "round1.png"
    shot.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    llm = StubLLM(
        {
            "type": "hackathon",
            "company": "VlinderHack",
            "role": "Track 1 Autopilot",
            "platform": "Devfolio",
            "link": "https://devfolio.co/vlinder",
            "status": "Shortlisted",
            "round": "Round 1",
            "next_step": "Build MVP",
            "due_at": "2026-12-20T18:00:00+05:30",
            "confidence": 0.95,
            "summary": "Shortlisted for Round 1",
            "is_relevant": True,
        }
    )
    bot = TelegramBot(repo=repo, token="fake", owner_chat_id="12345", llm_client=llm)

    # Step 1: Send screenshot -> preview + pending question, screenshot deleted
    preview = bot.handle_update(
        {"message": {"chat": {"id": 12345}, "caption": "Round 1 shortlisted!"}},
        screenshot_path=str(shot),
    )
    assert preview is not None
    assert "VlinderHack" in preview
    assert "Reply 'yes' to save" in preview
    assert not os.path.exists(shot)
    assert len(repo.list_opportunities()) == 0

    # Step 2: Confirm with 'yes' -> saved row
    saved_msg = bot.handle_update({"message": {"chat": {"id": 12345}, "text": "yes"}})
    assert saved_msg is not None
    assert "Saved #1: VlinderHack" in saved_msg
    opps = repo.list_opportunities()
    assert len(opps) == 1
    assert opps[0].company == "VlinderHack"

    # Step 3: Call-ready lookup
    lookup_msg = bot.handle_update({"message": {"chat": {"id": 12345}, "text": "VlinderHack"}})
    assert lookup_msg is not None
    assert "Track 1 Autopilot" in lookup_msg
    assert "https://devfolio.co/vlinder" in lookup_msg
