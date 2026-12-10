"""Tests for Phase 6: Chrome extension backend endpoints & secret token auth."""

import asyncio
import json
from typing import Optional

import httpx

from app.db.database import init_db
from app.db.repository import Repository
from app.main import app, state


class StubLLM:
    def generate_json(
        self,
        prompt: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/png",
    ) -> str:
        return json.dumps(
            {
                "type": "job",
                "company": "NaukriTestCo",
                "role": "Python Intern",
                "platform": "Naukri",
                "link": "https://naukri.com/job/555",
                "status": "Applied",
                "round": "",
                "next_step": "",
                "due_at": "",
                "confidence": 0.93,
                "summary": "Applied to NaukriTestCo",
                "is_relevant": True,
            }
        )


def test_extension_track_button_flow_and_token_auth(tmp_path) -> None:
    db_file = str(tmp_path / "ext.db")
    init_db(db_file)
    prev_repo, prev_llm, prev_token, prev_cb = (
        state.repo,
        state.llm_client,
        state.extension_token,
        state.on_saved,
    )
    state.repo = Repository(db_file)
    state.llm_client = StubLLM()
    state.extension_token = "super-secret-token"
    state.on_saved = None

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Missing token -> 401
            unauth = await client.post("/api/capture", json={"url": "https://x.com", "text": "hi"})
            assert unauth.status_code == 401

            headers = {"X-Extension-Token": "super-secret-token"}
            # 2. Track button -> preview
            cap = await client.post(
                "/api/capture",
                headers=headers,
                json={
                    "url": "https://naukri.com/job/555",
                    "title": "Python Intern - NaukriTestCo",
                    "text": "Application submitted successfully",
                },
            )
            assert cap.status_code == 200
            cap_data = cap.json()
            assert cap_data["status"] == "pending_confirmation"
            qid = cap_data["question_id"]

            # 3. Confirm -> saved
            conf = await client.post(
                "/api/confirm",
                headers=headers,
                json={"question_id": qid, "answer": "yes"},
            )
            assert conf.status_code == 200
            assert conf.json()["status"] == "saved"
            assert conf.json()["opportunity"]["company"] == "NaukriTestCo"

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.llm_client, state.extension_token, state.on_saved = (
            prev_repo,
            prev_llm,
            prev_token,
            prev_cb,
        )
