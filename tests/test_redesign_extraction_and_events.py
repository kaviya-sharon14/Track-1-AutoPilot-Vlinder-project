"""Tests for Naukri/hackathon full-page extraction, same-event card updates, multi-date reminders, and WhatsApp capture."""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.db.database import init_db
from app.db.repository import Repository
from app.main import app, state
from app.models.schemas import OpportunityCreate, OpportunityType, RoundItem
from app.services.calendar_sync import CalendarSyncService
from app.services.extractor import LocalFallbackClient, extract_opportunity
from app.services.pipeline import process_extension_capture
from app.services.reminders import schedule_deadline_reminders


def test_naukri_separates_location_and_rejects_listing_page(tmp_path) -> None:
    db_file = str(tmp_path / "naukri.db")
    init_db(db_file)
    repo = Repository(db_file)
    llm = LocalFallbackClient()

    # 1. Generic listing page -> asks before saving
    listing = process_extension_capture(
        repo,
        text="Title: Mynaukri - Recommended Jobs\nURL: https://www.naukri.com/mnjuser/recommendedjobs\n\nRecommended Jobs",
        llm_client=llm,
    )
    assert listing.status == "pending_confirmation"
    assert len(repo.list_opportunities()) == 0

    # 2. Specific Naukri job page -> separates location and company cleanly
    job = process_extension_capture(
        repo,
        text=(
            "Title: Data Science & Analytics - Other - Hyderabad,Bengaluru,Pune - "
            "Golden Management Services - 0 to 2 years of experience\n"
            "URL: https://www.naukri.com/job-listings-123\n\n"
            "Hybrid role in Data Science."
        ),
        llm_client=llm,
    )
    assert job.status == "saved"
    assert job.opportunity is not None
    assert job.opportunity.company == "Golden Management Services"
    assert job.opportunity.role == "Data Science & Analytics"
    assert job.opportunity.location == "Hyderabad,Bengaluru,Pune"
    assert job.opportunity.work_mode == "Hybrid"
    assert job.opportunity.platform == "Naukri"


def test_hackathon_timeline_same_event_update_and_multi_date_sync(tmp_path) -> None:
    db_file = str(tmp_path / "hack.db")
    init_db(db_file)
    repo = Repository(db_file)
    llm = LocalFallbackClient()

    # Track page 1 of hackathon
    page1 = process_extension_capture(
        repo,
        text=(
            "Title: Vlinder AI Hack - Track 1 | Unstop\n"
            "URL: https://unstop.com/hackathons/vlinder-ai\n\n"
            "Online Hackathon\n"
            "Registration deadline: 20 Dec 2026, 11:59 PM\n"
            "Start date: 22 Dec 2026, 10:00 AM\n"
            "End date: 24 Dec 2026, 6:00 PM\n"
            "Round 1 Ideation PPT submission due 22 Dec 2026, 8:00 PM\n"
        ),
        llm_client=llm,
    )
    assert page1.status == "saved"
    opp = page1.opportunity
    assert opp is not None
    assert opp.type == OpportunityType.HACKATHON
    assert opp.work_mode == "Online"
    assert opp.registration_deadline.startswith("2026-12-20")
    assert opp.start_date.startswith("2026-12-22")
    assert opp.end_date.startswith("2026-12-24")
    rounds = repo.list_rounds(opp.id)
    assert len(rounds) >= 1
    assert rounds[0].submission_needed is True

    # Track another page of the same event -> updates the same card, no duplicate
    page2 = process_extension_capture(
        repo,
        text=(
            "Title: Vlinder AI Hack - Track 1 | Unstop\n"
            "URL: https://unstop.com/hackathons/vlinder-ai/rounds\n\n"
            "Online Hackathon\n"
            "Round 1 Ideation done\n"
            "Round 2 Prototype submission due 23 Dec 2026, 11:59 PM\n"
        ),
        llm_client=llm,
    )
    assert page2.status == "updated"
    assert len(repo.list_opportunities()) == 1
    assert len(repo.list_updates(opp.id)) == 2

    # Schedule reminders & calendar events for every date
    rems = schedule_deadline_reminders(repo, page2.opportunity, rounds=repo.list_rounds(opp.id))
    assert len(rems) >= 4

    class MemCal:
        def __init__(self) -> None:
            self.events: list[dict[str, Any]] = []

        def create_event(self, calendar_id: str, body: dict[str, Any]) -> str:
            self.events.append(body)
            return f"evt-{len(self.events)}"

        def update_event(self, calendar_id: str, event_id: str, body: dict[str, Any]) -> None:
            pass

    cal = MemCal()
    ids = CalendarSyncService(repo, cal, "primary").sync_all_dates(
        page2.opportunity, rounds=repo.list_rounds(opp.id)
    )
    assert len(ids) >= 3


def test_whatsapp_message_capture_endpoint(tmp_path) -> None:
    db_file = str(tmp_path / "wa.db")
    init_db(db_file)
    prev_repo, prev_llm, prev_token = state.repo, state.llm_client, state.extension_token
    state.repo = Repository(db_file)
    state.llm_client = LocalFallbackClient()
    state.extension_token = ""

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/capture/message",
                json={
                    "message": "Thank you for applying for Machine Learning Engineer at Honhr. Assignment due by 20 Dec 2026, 11:59 PM."
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "saved"
            assert data["opportunity"]["company"] == "Honhr"
            assert data["opportunity"]["role"] == "Machine Learning Engineer"
            assert data["opportunity"]["due_at"].startswith("2026-12-20")

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.llm_client, state.extension_token = prev_repo, prev_llm, prev_token
