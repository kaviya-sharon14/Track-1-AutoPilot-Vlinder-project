"""Unit tests for Phase 1: SQLite schema, models, and repository."""

import pytest
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType


@pytest.fixture
def repo(tmp_path) -> Repository:
    db_file = str(tmp_path / "test_applypilot.db")
    init_db(db_file)
    return Repository(db_file)


def test_create_and_update_opportunity(repo: Repository) -> None:
    opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="Acme Corp",
            role="Backend Intern",
            platform="LinkedIn",
            link="https://linkedin.com/jobs/123",
            status=OpportunityStatus.APPLIED,
        )
    )
    assert opp.id == 1
    assert opp.company == "Acme Corp"
    assert opp.status == OpportunityStatus.APPLIED

    updated = repo.update_opportunity(
        opp.id,
        status=OpportunityStatus.SHORTLISTED,
        round="Round 1",
        due_at="2026-12-20T10:00:00+00:00",
    )
    assert updated is not None
    assert updated.status == OpportunityStatus.SHORTLISTED
    assert updated.round == "Round 1"


def test_duplicate_detection_and_company_lookup(repo: Repository) -> None:
    repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="Zeta Labs",
            role="ML Engineer",
            platform="Naukri",
            link="https://naukri.com/job/99",
        )
    )
    by_link = repo.find_duplicates("Other", "Other", "https://naukri.com/job/99")
    assert len(by_link) == 1

    by_name = repo.find_duplicates("zeta labs", "ml engineer")
    assert len(by_name) == 1

    lookup = repo.search_by_company("zeta")
    assert len(lookup) == 1
    assert lookup[0].role == "ML Engineer"


def test_idempotent_updates_and_reminders(repo: Repository) -> None:
    opp = repo.create_opportunity(
        OpportunityCreate(type=OpportunityType.HACKATHON, company="VlinderHack", role="Track 1")
    )
    u1 = repo.add_update(opp.id, "gmail", "msg-001", "Shortlisted for Round 2")
    u2 = repo.add_update(opp.id, "gmail", "msg-001", "Shortlisted for Round 2")
    assert u1 is not None
    assert u2 is None
    assert repo.has_update_message("msg-001") is True

    r1 = repo.add_reminder(opp.id, "2026-12-15T10:00:00+00:00", "deadline_48h")
    r2 = repo.add_reminder(opp.id, "2026-12-15T10:00:00+00:00", "deadline_48h")
    assert r1 is not None
    assert r2 is None

    due = repo.get_due_reminders("2026-12-16T00:00:00+00:00")
    assert len(due) == 1
    repo.mark_reminder_sent(due[0].id)
    assert repo.get_due_reminders("2026-12-16T00:00:00+00:00") == []


def test_pending_questions_audit_and_preferences(repo: Repository) -> None:
    q = repo.add_pending_question('{"company":"Acme"}', "Save this application?")
    assert len(repo.get_open_pending_questions()) == 1
    repo.answer_pending_question(q.id, "yes")
    assert repo.get_open_pending_questions() == []

    entry = repo.log_audit(
        actor="validator",
        action="save_capture",
        input_summary="Acme Backend Intern",
        decision="ask_user",
        reason="New capture requires confirmation",
        result="pending",
    )
    assert entry.id == 1
    assert len(repo.list_audit_logs()) == 1

    repo.set_preference("digest_time", "09:00")
    assert repo.get_preference("digest_time") == "09:00"
    assert repo.get_preference("missing_key", "fallback") == "fallback"
