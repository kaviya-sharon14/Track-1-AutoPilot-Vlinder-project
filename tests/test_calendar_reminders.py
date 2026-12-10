"""Tests for Phase 8: Calendar event updates on date change, reminders, follow-ups, and digest."""

from datetime import datetime, timedelta, timezone
from typing import Any

from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType
from app.services.calendar_sync import CalendarSyncService
from app.services.reminders import (
    build_daily_digest,
    dispatch_due_reminders,
    process_followups,
    schedule_deadline_reminders,
)


class InMemoryCalendarClient:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.counter = 0

    def create_event(self, calendar_id: str, body: dict[str, Any]) -> str:
        self.counter += 1
        eid = f"evt-{self.counter}"
        self.events[eid] = body
        return eid

    def update_event(self, calendar_id: str, event_id: str, body: dict[str, Any]) -> None:
        self.events[event_id] = body


def test_calendar_updates_same_event_when_date_changes(tmp_path) -> None:
    db_file = str(tmp_path / "cal.db")
    init_db(db_file)
    repo = Repository(db_file)

    opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="Acme",
            role="SWE",
            status=OpportunityStatus.ROUND_SCHEDULED,
            round="Round 2",
            due_at="2026-12-20T10:00:00+00:00",
        )
    )

    cal_client = InMemoryCalendarClient()
    syncer = CalendarSyncService(repo=repo, client=cal_client, calendar_id="primary")

    eid1 = syncer.sync_event(opp)
    assert eid1 == "evt-1"
    assert len(cal_client.events) == 1
    assert cal_client.events["evt-1"]["start"]["dateTime"] == "2026-12-20T10:00:00+00:00"

    # Date changes -> same event is updated, no duplicate event created
    opp_moved = repo.update_opportunity(opp.id, due_at="2026-12-22T15:30:00+00:00")
    assert opp_moved is not None
    eid2 = syncer.sync_event(opp_moved)
    assert eid2 == "evt-1"
    assert len(cal_client.events) == 1
    assert cal_client.events["evt-1"]["start"]["dateTime"] == "2026-12-22T15:30:00+00:00"


def test_deadline_reminders_followups_and_digest(tmp_path) -> None:
    db_file = str(tmp_path / "rem.db")
    init_db(db_file)
    repo = Repository(db_file)

    due = (datetime.now(timezone.utc) + timedelta(hours=40)).replace(microsecond=0).isoformat()
    opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.HACKATHON,
            company="VlinderHack",
            role="Track 1",
            status=OpportunityStatus.SHORTLISTED,
            due_at=due,
        )
    )

    scheduled = schedule_deadline_reminders(repo, opp, demo_mode=False)
    assert scheduled == ["deadline_48h", "deadline_3h"]

    # 48h reminder is already due (since due is 40h away)
    sent: list[str] = []
    count = dispatch_due_reminders(repo, sent.append)
    assert count == 1
    assert "48h" in sent[0]

    # Follow-up 7d, 14d draft, 30d No Response
    opp_old = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="SlowCo",
            role="Intern",
            status=OpportunityStatus.APPLIED,
        )
    )
    future_15d = datetime.now(timezone.utc) + timedelta(days=15)
    msgs_14 = process_followups(repo, now=future_15d)
    assert any("follow-up draft" in m.lower() for m in msgs_14)
    assert repo.get_opportunity(opp_old.id).status == OpportunityStatus.APPLIED  # draft only

    future_31d = datetime.now(timezone.utc) + timedelta(days=31)
    msgs_30 = process_followups(repo, now=future_31d)
    assert any("No Response" in m for m in msgs_30)
    assert repo.get_opportunity(opp_old.id).status == OpportunityStatus.NO_RESPONSE

    digest = build_daily_digest(repo)
    assert "VlinderHack" in digest
    assert "SlowCo" not in digest  # No Response excluded from active digest
