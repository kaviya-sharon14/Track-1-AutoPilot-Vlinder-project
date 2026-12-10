"""Seed 30 synthetic demo records for ApplyPilot, clearly marked as demo data."""

from datetime import datetime, timedelta, timezone

from app.config import settings
from app.db.database import get_connection, init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType, RoundItem
from app.services.reminders import schedule_deadline_reminders


def build_demo_records(now: datetime | None = None) -> list[tuple[OpportunityCreate, int]]:
    """Return 30 synthetic demo opportunities with age_days offset for realistic timelines."""
    base = now or datetime.now(timezone.utc)
    iso = lambda delta: (base + delta).replace(microsecond=0).isoformat()

    specs = [
        ("Acme Corp", "Backend Intern", "job", "LinkedIn", "Round Scheduled", "Round 2", "System design call", iso(timedelta(hours=18)), 5),
        ("VlinderHack", "Track 1 Autopilot", "hackathon", "Devfolio", "Registered", "Finals", "Submit demo video", iso(timedelta(hours=30)), 4),
        ("Zeta Labs", "ML Intern", "job", "Naukri", "Shortlisted", "Round 1", "Online coding test", iso(timedelta(hours=42)), 3),
        ("NovaPay", "SDE-1", "job", "Indeed", "Round Scheduled", "Round 1", "DSA interview", iso(timedelta(days=3)), 6),
        ("BuildFest", "AI Agents Track", "hackathon", "Unstop", "Shortlisted", "Round 2", "Pitch deck", iso(timedelta(days=5)), 8),
        ("CloudNine", "DevOps Intern", "job", "LinkedIn", "Round Scheduled", "Tech Screen", "Docker/K8s Q&A", iso(timedelta(days=4)), 7),
        ("PastInterviewCo", "Python Intern", "job", "Internshala", "Round Scheduled", "Round 1", "Coding round", iso(timedelta(hours=-4)), 6),
        ("HackSprint", "Open Innovation", "hackathon", "Unstop", "Shortlisted", "Round 1", "Live pitch", iso(timedelta(hours=-10)), 9),
        ("MetricFlow", "Data Engineer", "job", "Naukri", "Applied", "", "Wait for shortlist", "", 10),
        ("KiteTech", "QA Engineer", "job", "LinkedIn", "Applied", "", "Resume review", "", 15),
        ("AeroSoft", "Systems Intern", "job", "Indeed", "Applied", "", "Follow up", "", 9),
        ("FinGrid", "Backend Developer", "job", "LinkedIn", "Applied", "", "Check portal", "", 2),
        ("ByteWave", "Frontend Intern", "job", "Internshala", "Applied", "", "", "", 1),
        ("CodeCraft", "Full Stack Intern", "job", "LinkedIn", "Applied", "", "", "", 12),
        ("DevCon Hack", "Web3 Track", "hackathon", "Devfolio", "Registered", "Round 1", "Team formation", iso(timedelta(days=7)), 2),
        ("DataPulse", "Analytics Intern", "job", "Naukri", "Applied", "", "", "", 8),
        ("SparkAI", "Prompt Engineer", "job", "LinkedIn", "Applied", "", "", "", 3),
        ("OrbitLabs", "SRE Intern", "job", "Indeed", "Applied", "", "", "", 18),
        ("QuantumLeap", "SWE Intern", "job", "LinkedIn", "Completed", "Round 2", "Awaiting final result", "", 7),
        ("BlueSky", "Product Intern", "job", "Internshala", "Completed", "HR Round", "Result expected Friday", "", 5),
        ("GenAI Jam", "Agentic Track", "hackathon", "Devfolio", "Submitted", "Finals", "Judging in progress", "", 4),
        ("ScaleUp", "Platform Intern", "job", "Naukri", "Completed", "Round 1", "Feedback pending", "", 6),
        ("VertexAI Hack", "Track 2", "hackathon", "Unstop", "Submitted", "Round 2", "Awaiting winners", "", 3),
        ("BrightMind", "AI Intern", "job", "LinkedIn", "Selected", "Final", "Offer accepted!", "", 20),
        ("GreenGrid", "Climate Hack", "hackathon", "Devfolio", "Selected", "Finals", "1st Runner Up", "", 25),
        ("Orion Systems", "Cloud Intern", "job", "Indeed", "Rejected", "Round 1", "Try again in 6 months", "", 14),
        ("PixelCraft", "UI/UX Intern", "job", "Internshala", "Rejected", "Screening", "", "", 16),
        ("CoreBank", "Java Intern", "job", "Naukri", "Rejected", "Round 2", "", "", 22),
        ("SlowCo", "Support Intern", "job", "Indeed", "No Response", "", "Archived after 30d", "", 32),
        ("LegacySoft", "QA Intern", "job", "Naukri", "No Response", "", "Archived after 30d", "", 35),
    ]

    records: list[tuple[OpportunityCreate, int]] = []
    for company, role, otype, platform, status, rnd, nxt, due_at, age_days in specs:
        slug = company.lower().replace(" ", "-")
        is_hack = otype == "hackathon"
        records.append(
            (
                OpportunityCreate(
                    type=OpportunityType(otype),
                    company=company,
                    role=role,
                    location="Bengaluru" if not is_hack else "Pan India",
                    work_mode="Online" if is_hack else "Hybrid",
                    platform=platform,
                    link=f"https://example.com/{slug}",
                    status=OpportunityStatus(status),
                    round=rnd,
                    next_step=nxt,
                    due_at=due_at,
                    registration_deadline=due_at if is_hack else "",
                    start_date=iso(timedelta(days=2)) if is_hack else "",
                    end_date=iso(timedelta(days=5)) if is_hack else "",
                    is_demo=True,
                ),
                age_days,
            )
        )
    return records


def seed_demo(db_path: str = "") -> int:
    target_db = db_path or settings.database_path
    init_db(target_db)
    repo = Repository(target_db)

    if any(o.is_demo for o in repo.list_opportunities()):
        return 0

    now = datetime.now(timezone.utc)
    records = build_demo_records(now)
    for item, age_days in records:
        opp = repo.create_opportunity(item)
        created_iso = (now - timedelta(days=age_days)).replace(microsecond=0).isoformat()
        with get_connection(target_db) as conn:
            conn.execute(
                "UPDATE opportunities SET created_at = ? WHERE id = ?",
                (created_iso, opp.id),
            )
        repo.add_update(
            opp.id,
            source="demo",
            source_message_id=f"demo-seed-{opp.id}",
            summary=f"[DEMO] Initial status: {opp.status.value}",
        )
        if opp.type == OpportunityType.HACKATHON:
            repo.replace_rounds(
                opp.id,
                [
                    RoundItem(name="Round 1: Ideation", start_at=opp.start_date, end_at=opp.due_at, submission_needed=True, status="Done"),
                    RoundItem(name="Round 2: Prototype", start_at=opp.due_at, end_at=opp.end_date, submission_needed=True, status="Current"),
                ],
            )
        if opp.due_at:
            schedule_deadline_reminders(repo, opp, rounds=repo.list_rounds(opp.id), demo_mode=settings.demo_mode)
    return len(records)


if __name__ == "__main__":
    print(f"Seeded {seed_demo()} synthetic demo records.")
