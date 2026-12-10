"""Tests for web dashboard API: auth, summary/needs_action, Completed workflow, edit/delete, and CSV import."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from app.db.database import init_db
from app.db.repository import Repository
from app.main import app, state
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType


def test_dashboard_auth_needs_action_and_completed_status_movement(tmp_path) -> None:
    db_file = str(tmp_path / "dash.db")
    init_db(db_file)
    repo = Repository(db_file)

    now = datetime.now(timezone.utc)
    past_due = (now - timedelta(hours=3)).replace(microsecond=0).isoformat()
    soon_due = (now + timedelta(hours=24)).replace(microsecond=0).isoformat()

    # 1. Past-due interview -> should trigger "Is it completed?" pending question
    past_opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="PastInterviewCo",
            role="Backend Intern",
            platform="LinkedIn",
            status=OpportunityStatus.ROUND_SCHEDULED,
            round="Round 1",
            due_at=past_due,
        )
    )
    # 2. Upcoming deadline within 48h
    repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.HACKATHON,
            company="SoonHack",
            role="AI Track",
            platform="Unstop",
            status=OpportunityStatus.SHORTLISTED,
            due_at=soon_due,
        )
    )
    # 3. Selected & Rejected for summary counts
    repo.create_opportunity(
        OpportunityCreate(type=OpportunityType.JOB, company="WinCo", status=OpportunityStatus.SELECTED)
    )
    repo.create_opportunity(
        OpportunityCreate(type=OpportunityType.JOB, company="NoCo", status=OpportunityStatus.REJECTED)
    )

    prev_repo, prev_token = state.repo, state.extension_token
    state.repo = repo
    state.extension_token = "owner-secret-123"

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Missing token -> 401
            unauth = await client.get("/api/dashboard")
            assert unauth.status_code == 401

            # Login endpoint
            bad_login = await client.post("/api/auth/login", json={"token": "wrong"})
            assert bad_login.status_code == 401
            ok_login = await client.post("/api/auth/login", json={"token": "owner-secret-123"})
            assert ok_login.status_code == 200

            headers = {"X-Owner-Token": "owner-secret-123"}
            dash = (await client.get("/api/dashboard", headers=headers)).json()

            assert dash["summary"]["total_applied"] == 4
            assert dash["summary"]["upcoming"] == 2
            assert dash["summary"]["selected"] == 1
            assert dash["summary"]["rejected"] == 1

            # Deadlines within 48h & "Is it completed?" question
            assert len(dash["needs_action"]["deadlines_48h"]) == 1
            assert dash["needs_action"]["deadlines_48h"][0]["company"] == "SoonHack"
            pending = dash["needs_action"]["pending_confirmations"]
            assert len(pending) == 1
            assert "Is it completed?" in pending[0]["question"]

            # Status stays Round Scheduled until user confirms
            assert repo.get_opportunity(past_opp.id).status == OpportunityStatus.ROUND_SCHEDULED

            # Confirm "Is it completed?" -> moves to Completed
            conf = await client.post(
                "/api/confirm",
                headers=headers,
                json={"question_id": pending[0]["id"], "answer": "yes"},
            )
            assert conf.status_code == 200
            assert conf.json()["opportunity"]["status"] == "Completed"

            # Verify detail timeline + edit + delete
            detail = (await client.get(f"/api/opportunities/{past_opp.id}", headers=headers)).json()
            assert detail["opportunity"]["status"] == "Completed"
            assert len(detail["updates"]) == 1

            edited = (
                await client.patch(
                    f"/api/opportunities/{past_opp.id}",
                    headers=headers,
                    json={"next_step": "Waiting HR feedback"},
                )
            ).json()
            assert edited["opportunity"]["next_step"] == "Waiting HR feedback"

            deleted = (await client.delete(f"/api/opportunities/{past_opp.id}", headers=headers)).json()
            assert deleted["deleted"] is True
            assert repo.get_opportunity(past_opp.id) is None

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.extension_token = prev_repo, prev_token


def test_dashboard_manual_add_and_csv_import_with_duplicates(tmp_path) -> None:
    db_file = str(tmp_path / "csv.db")
    init_db(db_file)
    repo = Repository(db_file)

    prev_repo, prev_token = state.repo, state.extension_token
    state.repo = repo
    state.extension_token = ""

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # Manual preview & create
            prev1 = (
                await client.post(
                    "/api/opportunities/manual/preview",
                    json={"company": "AlphaCo", "role": "SWE", "platform": "LinkedIn"},
                )
            ).json()
            assert prev1["duplicate_count"] == 0

            created = (
                await client.post(
                    "/api/opportunities/manual",
                    json={"company": "AlphaCo", "role": "SWE", "platform": "LinkedIn"},
                )
            ).json()
            assert created["opportunity"]["company"] == "AlphaCo"

            # CSV preview detects AlphaCo/SWE as duplicate, BetaCo as new
            csv_text = (
                "company,role,type,platform,status,due_at,link,next_step\n"
                "AlphaCo,SWE,job,LinkedIn,Applied,,https://linkedin.com/1,\n"
                "BetaCo,ML Intern,job,Naukri,Shortlisted,2026-12-28T10:00:00+05:30,https://naukri.com/2,Prep\n"
            )
            csv_prev = (await client.post("/api/csv/preview", json={"csv_text": csv_text})).json()
            assert len(csv_prev["rows"]) == 2
            assert csv_prev["duplicate_count"] == 1
            assert csv_prev["rows"][0]["is_duplicate"] is True
            assert csv_prev["rows"][1]["is_duplicate"] is False

            # CSV import skips duplicate and imports BetaCo + schedules reminders
            imp = (
                await client.post(
                    "/api/csv/import",
                    json={"rows": csv_prev["rows"], "skip_duplicates": True},
                )
            ).json()
            assert imp == {"imported": 1, "skipped": 1}
            assert len(repo.list_opportunities()) == 2
            assert len(repo.list_reminders()) == 2

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.extension_token = prev_repo, prev_token


def test_demo_seed_30_records_and_clear_preserves_real_rows(tmp_path) -> None:
    db_file = str(tmp_path / "demo_test.db")
    init_db(db_file)
    repo = Repository(db_file)
    repo.create_opportunity(
        OpportunityCreate(type=OpportunityType.JOB, company="RealUserCo", role="SWE")
    )

    prev_repo, prev_token = state.repo, state.extension_token
    state.repo = repo
    state.extension_token = ""

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            seeded = (await client.post("/api/demo/seed")).json()
            assert seeded["seeded"] == 30
            assert len(repo.list_opportunities()) == 31

            cleared = (await client.delete("/api/demo/clear")).json()
            assert cleared["removed"] == 30
            remaining = repo.list_opportunities()
            assert len(remaining) == 1
            assert remaining[0].company == "RealUserCo"

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.extension_token = prev_repo, prev_token
