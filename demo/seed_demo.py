"""Seed synthetic demo data for a clean ApplyPilot walkthrough."""

from app.config import settings
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType


def seed_demo(db_path: str = "") -> int:
    target_db = db_path or settings.database_path
    init_db(target_db)
    repo = Repository(target_db)

    if repo.list_opportunities():
        print("Database already has opportunities; skipping seed.")
        return 0

    samples = [
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="Acme Corp",
            role="Backend Intern",
            platform="LinkedIn",
            link="https://linkedin.com/jobs/demo-1",
            status=OpportunityStatus.APPLIED,
            next_step="Wait for Round 1 invite",
        ),
        OpportunityCreate(
            type=OpportunityType.HACKATHON,
            company="VlinderHack",
            role="Track 1 Autopilot",
            platform="Devfolio",
            link="https://devfolio.co/demo-vlinder",
            status=OpportunityStatus.REGISTERED,
            round="Round 1",
            next_step="Submit prototype",
            due_at="2026-12-20T18:00:00+05:30",
        ),
    ]
    for item in samples:
        repo.create_opportunity(item)
    print(f"Seeded {len(samples)} synthetic demo opportunities into {target_db}.")
    return len(samples)


if __name__ == "__main__":
    seed_demo()
