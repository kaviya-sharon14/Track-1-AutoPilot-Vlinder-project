"""Reminder scheduling, follow-up drafts, No Response aging, and daily digest."""

from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from app.db.repository import Repository
from app.models.schemas import Opportunity, OpportunityStatus
from app.services.calendar_sync import parse_iso_datetime


def _utc_now(now: Optional[datetime] = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now


def schedule_deadline_reminders(
    repo: Repository,
    opp: Opportunity,
    rounds: Optional[list] = None,
    demo_mode: bool = False,
) -> list[str]:
    """Schedule 48h and 3h reminders for each event/round date without duplicates."""
    dates_to_schedule: list[tuple[str, str]] = []
    if opp.due_at:
        dates_to_schedule.append(("deadline", opp.due_at))
    if opp.registration_deadline and opp.registration_deadline != opp.due_at:
        dates_to_schedule.append(("reg_deadline", opp.registration_deadline))
    if opp.start_date:
        dates_to_schedule.append(("start_date", opp.start_date))
    if opp.end_date:
        dates_to_schedule.append(("end_date", opp.end_date))
    for idx, rnd in enumerate(rounds or [], start=1):
        r_date = getattr(rnd, "end_at", "") or getattr(rnd, "start_at", "")
        if r_date:
            dates_to_schedule.append((f"round_{idx}", r_date))

    if not dates_to_schedule:
        return []

    repo.clear_unsent_deadline_reminders(opp.id)
    if demo_mode:
        offsets = [("48h", timedelta(minutes=2)), ("3h", timedelta(seconds=30))]
    else:
        offsets = [("48h", timedelta(hours=48)), ("3h", timedelta(hours=3))]

    scheduled: list[str] = []
    for prefix, date_str in dates_to_schedule:
        due_dt = parse_iso_datetime(date_str)
        if due_dt is None:
            continue
        for suffix, delta in offsets:
            kind = f"{prefix}_{suffix}"
            remind_at = (due_dt - delta).replace(microsecond=0).isoformat()
            created = repo.add_reminder(opp.id, remind_at, kind)
            if created is not None:
                scheduled.append(kind)
    return scheduled


def build_followup_draft(opp: Opportunity) -> str:
    """Draft a polite follow-up email (never sent automatically; user sends it)."""
    role_text = opp.role or opp.type.value
    return (
        f"Subject: Follow-up on {role_text} application at {opp.company}\n\n"
        f"Hi {opp.company} Team,\n"
        f"I hope you are doing well. I applied for the {role_text} position"
        f"{' via ' + opp.platform if opp.platform else ''} and wanted to politely check in "
        f"on any updates regarding my application.\n\nBest regards,\n[Your Name]"
    )


def process_followups(
    repo: Repository,
    now: Optional[datetime] = None,
    demo_mode: bool = False,
) -> list[str]:
    """Check Applied/Registered opportunities for 7d nudge, 14d draft, and 30d No Response."""
    current = _utc_now(now)
    messages: list[str] = []

    d7 = timedelta(minutes=7) if demo_mode else timedelta(days=7)
    d14 = timedelta(minutes=14) if demo_mode else timedelta(days=14)
    d30 = timedelta(minutes=30) if demo_mode else timedelta(days=30)
    prefix = "[DEMO MODE] " if demo_mode else ""

    for opp in repo.list_opportunities():
        if opp.status not in {OpportunityStatus.APPLIED, OpportunityStatus.REGISTERED}:
            continue
        created_dt = parse_iso_datetime(opp.created_at)
        if created_dt is None:
            continue
        age = current - created_dt

        if age >= d30:
            r = repo.add_reminder(opp.id, current.replace(microsecond=0).isoformat(), "no_response_30d")
            if r is not None:
                repo.update_opportunity(opp.id, status=OpportunityStatus.NO_RESPONSE)
                repo.mark_reminder_sent(r.id)
                repo.log_audit(
                    actor="reminders",
                    action="auto_no_response",
                    input_summary=f"id={opp.id} {opp.company}",
                    decision="auto",
                    reason="No reply after 30 days",
                    result="marked No Response",
                )
                messages.append(
                    f"{prefix}Marked #{opp.id} {opp.company} ({opp.role or opp.type.value}) as No Response after 30 days."
                )
        elif age >= d14:
            r = repo.add_reminder(opp.id, opp.created_at, "followup_14d")
            if r is not None:
                repo.mark_reminder_sent(r.id)
                draft = build_followup_draft(opp)
                messages.append(
                    f"{prefix}14-day follow-up draft for #{opp.id} {opp.company} (you send it):\n\n{draft}"
                )
        elif age >= d7:
            r = repo.add_reminder(opp.id, opp.created_at, "followup_7d")
            if r is not None:
                repo.mark_reminder_sent(r.id)
                messages.append(
                    f"{prefix}7-day nudge: No reply yet from {opp.company} ({opp.role or opp.type.value})."
                )

    return messages


def dispatch_due_reminders(
    repo: Repository,
    notify_fn: Callable[[str], None],
    now: Optional[datetime] = None,
    demo_mode: bool = False,
) -> int:
    """Send all due unsent reminders and mark them sent."""
    current = _utc_now(now)
    due = repo.get_due_reminders(current.replace(microsecond=0).isoformat())
    prefix = "[DEMO MODE] " if demo_mode else ""
    sent_count = 0

    for rem in due:
        opp = repo.get_opportunity(rem.opportunity_id)
        if opp is None:
            repo.mark_reminder_sent(rem.id)
            continue
        label = "48h" if rem.kind == "deadline_48h" else "3h" if rem.kind == "deadline_3h" else rem.kind
        notify_fn(
            f"{prefix}Reminder ({label}): {opp.company} — {opp.role or opp.type.value}\n"
            f"Status: {opp.status.value} | Due: {opp.due_at}\n"
            f"Next: {opp.next_step or '-'} | Link: {opp.link or '-'}"
        )
        repo.mark_reminder_sent(rem.id)
        sent_count += 1

    return sent_count


def check_passed_interviews(
    repo: Repository,
    now: Optional[datetime] = None,
) -> list[str]:
    """When an interview/round time passes, ask 'Is it completed?' without duplicating questions."""
    import json

    current = _utc_now(now)
    existing_open = repo.get_open_pending_questions()
    already_asked_ids: set[int] = set()
    for q in existing_open:
        try:
            data = json.loads(q.payload)
            if data.get("kind") == "mark_completed":
                already_asked_ids.add(int(data["opportunity_id"]))
        except Exception:
            pass

    asked_msgs: list[str] = []
    for opp in repo.list_opportunities():
        if opp.status not in {OpportunityStatus.ROUND_SCHEDULED, OpportunityStatus.SHORTLISTED}:
            continue
        if opp.id in already_asked_ids or not opp.due_at:
            continue
        due_dt = parse_iso_datetime(opp.due_at)
        if due_dt is None or due_dt > current:
            continue

        question_text = (
            f"Interview/round time passed for {opp.company} ({opp.role or opp.type.value}) "
            f"[{opp.round or opp.status.value}]. Is it completed?"
        )
        payload = json.dumps({"kind": "mark_completed", "opportunity_id": opp.id})
        repo.add_pending_question(payload, question_text)
        asked_msgs.append(question_text)
    return asked_msgs


def build_daily_digest(repo: Repository, demo_mode: bool = False) -> str:
    """Build a concise daily digest of active opportunities, upcoming deadlines, and open questions."""
    opps = repo.list_opportunities()
    open_qs = repo.get_open_pending_questions()
    active = [
        o for o in opps
        if o.status not in {OpportunityStatus.REJECTED, OpportunityStatus.NO_RESPONSE, OpportunityStatus.SELECTED}
    ]
    prefix = "[DEMO MODE] " if demo_mode else ""
    lines = [f"{prefix}ApplyPilot Daily Digest: {len(active)} active, {len(open_qs)} pending confirmation(s)."]
    for o in active[:10]:
        due_str = f" | Due: {o.due_at}" if o.due_at else ""
        lines.append(f"- #{o.id} {o.company} ({o.role or o.type.value}): {o.status.value}{due_str}")
    return "\n".join(lines)
