"""Tests for Chrome extension immediate-save capture, duplicates, unclear ask, and undo."""

import asyncio
import json
from typing import Optional

import httpx

from app.db.database import init_db
from app.db.repository import Repository
from app.main import app, state


class SequenceLLM:
    def __init__(self, payloads: list[dict]) -> None:
        self.payloads = [json.dumps(p) for p in payloads]

    def generate_json(
        self,
        prompt: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/png",
    ) -> str:
        return self.payloads.pop(0)


def test_extension_immediate_save_duplicate_unclear_and_undo(tmp_path) -> None:
    db_file = str(tmp_path / "ext.db")
    init_db(db_file)
    prev_repo, prev_llm, prev_token, prev_cb = (
        state.repo,
        state.llm_client,
        state.extension_token,
        state.on_saved,
    )
    state.repo = Repository(db_file)
    state.llm_client = SequenceLLM(
        [
            # 1. Clear job -> immediate save as Applied
            {
                "type": "job",
                "company": "NaukriTestCo",
                "role": "Python Intern",
                "platform": "Naukri",
                "link": "https://naukri.com/job/555",
                "status": "Applied",
                "due_at": "",
                "confidence": 0.93,
                "summary": "Applied to NaukriTestCo",
                "is_relevant": True,
            },
            # 2. Same job again -> already_tracked (no duplicate)
            {
                "type": "job",
                "company": "NaukriTestCo",
                "role": "Python Intern",
                "platform": "Naukri",
                "link": "https://naukri.com/job/555",
                "status": "Applied",
                "due_at": "",
                "confidence": 0.93,
                "summary": "Applied to NaukriTestCo",
                "is_relevant": True,
            },
            # 3. Hackathon -> immediate save as Registered
            {
                "type": "hackathon",
                "company": "VlinderHack",
                "role": "Track 1",
                "platform": "Devfolio",
                "link": "https://devfolio.co/vlinder",
                "status": "Applied",
                "due_at": "",
                "confidence": 0.92,
                "summary": "Registered for VlinderHack",
                "is_relevant": True,
            },
            # 4. Unclear role -> asks before saving
            {
                "type": "job",
                "company": "MysteryCo",
                "role": "",
                "platform": "LinkedIn",
                "link": "https://linkedin.com/jobs/999",
                "status": "Applied",
                "due_at": "",
                "confidence": 0.85,
                "summary": "Job at MysteryCo",
                "is_relevant": True,
            },
        ]
    )
    state.extension_token = "super-secret-token"
    state.on_saved = None

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Missing token -> 401
            unauth = await client.post("/api/capture", json={"url": "https://x.com", "text": "hi"})
            assert unauth.status_code == 401

            headers = {"X-Extension-Token": "super-secret-token"}

            # 1. Clear job -> saved immediately without preview
            cap1 = (
                await client.post(
                    "/api/capture",
                    headers=headers,
                    json={
                        "url": "https://naukri.com/job/555",
                        "title": "Python Intern - NaukriTestCo",
                        "text": "Application submitted",
                    },
                )
            ).json()
            assert cap1["status"] == "saved"
            assert cap1["message"] == "Saved: NaukriTestCo - Python Intern"
            assert cap1["opportunity"]["status"] == "Applied"
            opp1_id = cap1["opportunity"]["id"]

            # 2. Duplicate click -> already_tracked, no duplicate created
            cap2 = (
                await client.post(
                    "/api/capture",
                    headers=headers,
                    json={"url": "https://naukri.com/job/555", "title": "Python Intern", "text": "same"},
                )
            ).json()
            assert cap2["status"] == "already_tracked"
            assert len(state.repo.list_opportunities()) == 1

            # 3. Hackathon -> saved immediately as Registered
            cap3 = (
                await client.post(
                    "/api/capture",
                    headers=headers,
                    json={"url": "https://devfolio.co/vlinder", "title": "VlinderHack", "text": "registered"},
                )
            ).json()
            assert cap3["status"] == "saved"
            assert cap3["opportunity"]["status"] == "Registered"

            # 4. Unclear role -> asks user before saving
            cap4 = (
                await client.post(
                    "/api/capture",
                    headers=headers,
                    json={"url": "https://linkedin.com/jobs/999", "title": "MysteryCo", "text": "apply"},
                )
            ).json()
            assert cap4["status"] == "pending_confirmation"
            assert cap4["question_id"] is not None

            # 5. Undo removes opp1
            undo = (await client.delete(f"/api/opportunities/{opp1_id}", headers=headers)).json()
            assert undo["deleted"] is True
            assert state.repo.get_opportunity(opp1_id) is None

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.llm_client, state.extension_token, state.on_saved = (
            prev_repo,
            prev_llm,
            prev_token,
            prev_cb,
        )
