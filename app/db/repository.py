"""Data access layer for ApplyPilot SQLite storage."""

from datetime import datetime, timezone
from typing import Optional
from app.db.database import get_connection
from app.models.schemas import (
    AuditLogEntry,
    Opportunity,
    OpportunityCreate,
    OpportunityRound,
    OpportunityStatus,
    PendingQuestion,
    Reminder,
    RoundItem,
    UpdateRecord,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Repository:
    """Encapsulates all SQLite read/write operations."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    # --- Opportunities ---

    def create_opportunity(self, data: OpportunityCreate) -> Opportunity:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO opportunities (
                    type, company, role, location, work_mode, platform, link, status,
                    round, next_step, due_at, registration_deadline, start_date, end_date,
                    skills, eligibility, hr_contact, description,
                    calendar_event_id, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.type.value,
                    data.company.strip(),
                    data.role.strip(),
                    data.location.strip(),
                    data.work_mode.strip(),
                    data.platform.strip(),
                    data.link.strip(),
                    data.status.value,
                    data.round.strip(),
                    data.next_step.strip(),
                    data.due_at.strip(),
                    data.registration_deadline.strip(),
                    data.start_date.strip(),
                    data.end_date.strip(),
                    data.skills.strip(),
                    data.eligibility.strip(),
                    data.hr_contact.strip(),
                    data.description.strip(),
                    data.calendar_event_id.strip(),
                    1 if data.is_demo else 0,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM opportunities WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Opportunity(**dict(row))

    def get_opportunity(self, opp_id: int) -> Optional[Opportunity]:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM opportunities WHERE id = ?", (opp_id,)
            ).fetchone()
            return Opportunity(**dict(row)) if row else None

    def list_opportunities(self) -> list[Opportunity]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM opportunities ORDER BY updated_at DESC, id DESC"
            ).fetchall()
            return [Opportunity(**dict(r)) for r in rows]

    def update_opportunity(self, opp_id: int, **fields: str) -> Optional[Opportunity]:
        allowed = {
            "type", "company", "role", "location", "work_mode", "platform", "link",
            "status", "round", "next_step", "due_at",
            "registration_deadline", "start_date", "end_date",
            "skills", "eligibility", "hr_contact", "description", "calendar_event_id",
        }
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_opportunity(opp_id)
        if "status" in updates and isinstance(updates["status"], OpportunityStatus):
            updates["status"] = updates["status"].value
        updates["updated_at"] = utc_now_iso()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [opp_id]
        with get_connection(self.db_path) as conn:
            conn.execute(f"UPDATE opportunities SET {set_clause} WHERE id = ?", values)
            row = conn.execute(
                "SELECT * FROM opportunities WHERE id = ?", (opp_id,)
            ).fetchone()
            return Opportunity(**dict(row)) if row else None

    def delete_opportunity(self, opp_id: int) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM opportunities WHERE id = ?", (opp_id,))
            return cur.rowcount > 0

    def clear_demo_opportunities(self) -> int:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM opportunities WHERE is_demo = 1")
            return cur.rowcount

    def list_updates(self, opportunity_id: int) -> list[UpdateRecord]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM updates WHERE opportunity_id = ? ORDER BY created_at DESC, id DESC",
                (opportunity_id,),
            ).fetchall()
            return [UpdateRecord(**dict(r)) for r in rows]

    def replace_rounds(self, opportunity_id: int, rounds: list[RoundItem]) -> list[OpportunityRound]:
        """Replace rounds timeline for an opportunity when non-empty rounds are provided."""
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM opportunity_rounds WHERE opportunity_id = ?", (opportunity_id,))
            for r in rounds:
                conn.execute(
                    """
                    INSERT INTO opportunity_rounds (
                        opportunity_id, name, start_at, end_at, description, submission_needed, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        opportunity_id,
                        r.name.strip(),
                        r.start_at.strip(),
                        r.end_at.strip(),
                        r.description.strip(),
                        1 if r.submission_needed else 0,
                        r.status,
                        now,
                    ),
                )
            rows = conn.execute(
                "SELECT * FROM opportunity_rounds WHERE opportunity_id = ? ORDER BY id ASC",
                (opportunity_id,),
            ).fetchall()
            return [
                OpportunityRound(
                    id=row["id"],
                    opportunity_id=row["opportunity_id"],
                    name=row["name"],
                    start_at=row["start_at"],
                    end_at=row["end_at"],
                    description=row["description"],
                    submission_needed=bool(row["submission_needed"]),
                    status=row["status"],
                )
                for row in rows
            ]

    def list_rounds(self, opportunity_id: int) -> list[OpportunityRound]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM opportunity_rounds WHERE opportunity_id = ? ORDER BY id ASC",
                (opportunity_id,),
            ).fetchall()
            return [
                OpportunityRound(
                    id=row["id"],
                    opportunity_id=row["opportunity_id"],
                    name=row["name"],
                    start_at=row["start_at"],
                    end_at=row["end_at"],
                    description=row["description"],
                    submission_needed=bool(row["submission_needed"]),
                    status=row["status"],
                )
                for row in rows
            ]

    def list_all_rounds(self) -> list[OpportunityRound]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM opportunity_rounds ORDER BY opportunity_id ASC, id ASC"
            ).fetchall()
            return [
                OpportunityRound(
                    id=row["id"],
                    opportunity_id=row["opportunity_id"],
                    name=row["name"],
                    start_at=row["start_at"],
                    end_at=row["end_at"],
                    description=row["description"],
                    submission_needed=bool(row["submission_needed"]),
                    status=row["status"],
                )
                for row in rows
            ]

    def find_duplicates(
        self, company: str, role: str = "", link: str = ""
    ) -> list[Opportunity]:
        """Find potential duplicate opportunities by link or (company, role)."""
        company_clean = company.strip().lower()
        role_clean = role.strip().lower()
        link_clean = link.strip().lower()
        with get_connection(self.db_path) as conn:
            if link_clean:
                rows = conn.execute(
                    "SELECT * FROM opportunities WHERE LOWER(link) = ?", (link_clean,)
                ).fetchall()
                if rows:
                    return [Opportunity(**dict(r)) for r in rows]
            if role_clean:
                rows = conn.execute(
                    "SELECT * FROM opportunities WHERE LOWER(company) = ? AND LOWER(role) = ?",
                    (company_clean, role_clean),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM opportunities WHERE LOWER(company) = ?",
                    (company_clean,),
                ).fetchall()
            return [Opportunity(**dict(r)) for r in rows]

    def search_by_company(self, query: str) -> list[Opportunity]:
        """Case-insensitive partial match for call-ready lookup."""
        q = f"%{query.strip().lower()}%"
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM opportunities WHERE LOWER(company) LIKE ? ORDER BY updated_at DESC",
                (q,),
            ).fetchall()
            return [Opportunity(**dict(r)) for r in rows]

    # --- Updates ---

    def has_update_message(self, source_message_id: str) -> bool:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM updates WHERE source_message_id = ?
                UNION
                SELECT 1 FROM seen_messages WHERE source_message_id = ?
                """,
                (source_message_id, source_message_id),
            ).fetchone()
            return row is not None

    def mark_message_seen(self, source_message_id: str, outcome: str) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO seen_messages (source_message_id, outcome, seen_at) VALUES (?, ?, ?)",
                (source_message_id, outcome, utc_now_iso()),
            )

    def add_update(
        self, opportunity_id: int, source: str, source_message_id: str, summary: str
    ) -> Optional[UpdateRecord]:
        """Insert an update idempotently; returns None if source_message_id already exists."""
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            existing = conn.execute(
                "SELECT 1 FROM updates WHERE source_message_id = ?",
                (source_message_id,),
            ).fetchone()
            if existing:
                return None
            cur = conn.execute(
                """
                INSERT INTO updates (opportunity_id, source, source_message_id, summary, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (opportunity_id, source, source_message_id, summary, now),
            )
            row = conn.execute(
                "SELECT * FROM updates WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return UpdateRecord(**dict(row))

    # --- Reminders ---

    def add_reminder(
        self, opportunity_id: int, remind_at: str, kind: str
    ) -> Optional[Reminder]:
        """Insert a reminder idempotently (unique on opportunity_id, kind, remind_at)."""
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO reminders (opportunity_id, remind_at, kind, sent_at)
                VALUES (?, ?, ?, NULL)
                """,
                (opportunity_id, remind_at, kind),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM reminders WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return Reminder(**dict(row))

    def get_due_reminders(self, now_iso: Optional[str] = None) -> list[Reminder]:
        cutoff = now_iso or utc_now_iso()
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM reminders WHERE sent_at IS NULL AND remind_at <= ? ORDER BY remind_at ASC",
                (cutoff,),
            ).fetchall()
            return [Reminder(**dict(r)) for r in rows]

    def list_reminders(self, limit: int = 50) -> list[Reminder]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM reminders ORDER BY remind_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
            return [Reminder(**dict(r)) for r in rows]

    def mark_reminder_sent(self, reminder_id: int) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE reminders SET sent_at = ? WHERE id = ?",
                (utc_now_iso(), reminder_id),
            )

    def clear_unsent_deadline_reminders(self, opportunity_id: int) -> None:
        """Remove unsent deadline/event reminders when dates change."""
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                DELETE FROM reminders
                WHERE opportunity_id = ?
                  AND sent_at IS NULL
                  AND (kind LIKE 'deadline_%' OR kind LIKE 'reg_deadline_%'
                       OR kind LIKE 'start_date_%' OR kind LIKE 'end_date_%'
                       OR kind LIKE 'round_%')
                """,
                (opportunity_id,),
            )

    # --- Pending Questions ---

    def add_pending_question(self, payload: str, question: str) -> PendingQuestion:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO pending_questions (payload, question, answer, created_at) VALUES (?, ?, NULL, ?)",
                (payload, question, now),
            )
            row = conn.execute(
                "SELECT * FROM pending_questions WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return PendingQuestion(**dict(row))

    def get_open_pending_questions(self) -> list[PendingQuestion]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM pending_questions WHERE answer IS NULL ORDER BY id ASC"
            ).fetchall()
            return [PendingQuestion(**dict(r)) for r in rows]

    def answer_pending_question(self, question_id: int, answer: str) -> Optional[PendingQuestion]:
        with get_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE pending_questions SET answer = ? WHERE id = ?",
                (answer, question_id),
            )
            row = conn.execute(
                "SELECT * FROM pending_questions WHERE id = ?", (question_id,)
            ).fetchone()
            return PendingQuestion(**dict(row)) if row else None

    # --- Audit Log ---

    def log_audit(
        self,
        actor: str,
        action: str,
        input_summary: str,
        decision: str,
        reason: str,
        result: str,
    ) -> AuditLogEntry:
        now = utc_now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_log (timestamp, actor, action, input_summary, decision, reason, result)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (now, actor, action, input_summary, decision, reason, result),
            )
            row = conn.execute(
                "SELECT * FROM audit_log WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return AuditLogEntry(**dict(row))

    def list_audit_logs(self, limit: int = 50) -> list[AuditLogEntry]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [AuditLogEntry(**dict(r)) for r in rows]

    # --- Preferences ---

    def set_preference(self, key: str, value: str) -> None:
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def get_preference(self, key: str, default: str = "") -> str:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT value FROM preferences WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row else default
