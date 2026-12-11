"""FastAPI entry point for ApplyPilot."""

import csv
import io
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.config import settings
from app.dashboard import DASHBOARD_HTML
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import Opportunity, OpportunityCreate, OpportunityStatus, OpportunityType
from app.scheduler.jobs import create_scheduler, resume_on_startup
from app.services.calendar_sync import CalendarSyncService, GoogleCalendarClient, parse_iso_datetime
from app.services.extractor import LLMClient
from app.services.gmail_watcher import GmailWatcher, GoogleGmailClient
from app.services.google_auth import GoogleAuthExpiredError, load_google_credentials
from app.services.pipeline import confirm_pending_question, process_capture, process_extension_capture
from app.services.reminders import (
    check_passed_interviews,
    dispatch_due_reminders,
    schedule_deadline_reminders,
)
from app.services.sheets_sync import GoogleSheetsClient, SheetsSyncService
from app.services.whatsapp import WhatsAppNotifier, format_whatsapp_reminder


class CaptureRequest(BaseModel):
    url: str = ""
    title: str = ""
    text: str = ""


class ConfirmRequest(BaseModel):
    question_id: int
    answer: str


class LoginRequest(BaseModel):
    token: str = ""


class ManualOpportunityRequest(BaseModel):
    type: OpportunityType = OpportunityType.JOB
    company: str
    role: str = ""
    location: str = ""
    work_mode: str = ""
    platform: str = ""
    link: str = ""
    status: OpportunityStatus = OpportunityStatus.APPLIED
    round: str = ""
    next_step: str = ""
    due_at: str = ""
    registration_deadline: str = ""
    start_date: str = ""
    end_date: str = ""
    skills: str = ""
    eligibility: str = ""
    hr_contact: str = ""
    description: str = ""


class OpportunityPatchRequest(BaseModel):
    type: Optional[OpportunityType] = None
    company: Optional[str] = None
    role: Optional[str] = None
    location: Optional[str] = None
    work_mode: Optional[str] = None
    platform: Optional[str] = None
    link: Optional[str] = None
    status: Optional[OpportunityStatus] = None
    round: Optional[str] = None
    next_step: Optional[str] = None
    due_at: Optional[str] = None
    registration_deadline: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    skills: Optional[str] = None
    eligibility: Optional[str] = None
    hr_contact: Optional[str] = None
    description: Optional[str] = None


class CsvPreviewRequest(BaseModel):
    csv_text: str


class CsvImportRequest(BaseModel):
    rows: list[dict[str, Any]]
    skip_duplicates: bool = True


class AppState:
    """Holds runtime dependencies so tests can override them cleanly."""

    def __init__(self) -> None:
        self.repo: Optional[Repository] = None
        self.llm_client: Optional[LLMClient] = None
        self.extension_token: str = settings.extension_secret_token
        self.on_saved: Optional[Callable[[Opportunity], None]] = None

    def get_repo(self) -> Repository:
        if self.repo is None:
            init_db(settings.database_path)
            self.repo = Repository(settings.database_path)
        return self.repo


state = AppState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(settings.database_path)
    repo = state.get_repo()

    from app.bot.telegram_bot import TelegramBot

    bot = TelegramBot(repo=repo) if settings.telegram_bot_token else None
    sheets_sync: Optional[SheetsSyncService] = None
    calendar_sync: Optional[CalendarSyncService] = None
    gmail_watcher: Optional[GmailWatcher] = None

    try:
        creds = load_google_credentials()
        if settings.google_sheet_id:
            sheets_sync = SheetsSyncService(repo, GoogleSheetsClient(creds))
        calendar_sync = CalendarSyncService(repo, GoogleCalendarClient(creds))
        gmail_watcher = GmailWatcher(
            repo=repo,
            gmail_client=GoogleGmailClient(creds),
            on_notify=bot.notify_owner if bot else None,
        )
    except GoogleAuthExpiredError as exc:
        if bot:
            bot.notify_owner(f"Google sign-in needed: {exc}")

    def _on_saved_or_updated(opp: Opportunity) -> None:
        rounds = repo.list_rounds(opp.id)
        schedule_deadline_reminders(repo, opp, rounds=rounds, demo_mode=settings.demo_mode)
        if sheets_sync:
            sheets_sync.sync_opportunity(opp)
        if calendar_sync:
            calendar_sync.sync_all_dates(opp, rounds=rounds)

    state.on_saved = _on_saved_or_updated
    if bot:
        bot.on_saved = _on_saved_or_updated
        if gmail_watcher:
            gmail_watcher.on_updated = _on_saved_or_updated
            bot.on_check_now = lambda: str(gmail_watcher.poll_and_process())

    scheduler = create_scheduler(
        repo,
        bot=bot,
        gmail_watcher=gmail_watcher,
        whatsapp=WhatsAppNotifier(repo=repo),
    )
    if bot or gmail_watcher:
        scheduler.start()
        resume_on_startup(repo, bot)
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


app = FastAPI(title="ApplyPilot", version="0.1.0", lifespan=lifespan)


def _verify_owner_token(
    x_extension_token: Optional[str] = None,
    x_owner_token: Optional[str] = None,
) -> None:
    expected = state.extension_token
    if not expected:
        return
    provided = x_owner_token or x_extension_token
    if provided != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing owner token")


@app.get("/", response_class=HTMLResponse)
def dashboard_page() -> str:
    """Serve the ApplyPilot web dashboard."""
    return DASHBOARD_HTML


@app.get("/api/auth/status")
def api_auth_status() -> dict[str, bool]:
    return {"token_required": bool(state.extension_token)}


@app.post("/api/auth/login")
def api_auth_login(body: LoginRequest) -> dict[str, bool]:
    if state.extension_token and body.token != state.extension_token:
        raise HTTPException(status_code=401, detail="Invalid owner token")
    return {"ok": True}


@app.get("/api/dashboard")
def api_dashboard(
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Return summary, needs_action, opportunities, reminders, and audit logs."""
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    now = datetime.now(timezone.utc)
    check_passed_interviews(repo, now=now)

    opps = repo.list_opportunities()
    opp_map = {o.id: o for o in opps}
    pending = repo.get_open_pending_questions()

    deadlines_48h: list[dict[str, Any]] = []
    followups_due: list[dict[str, Any]] = []
    upcoming_count = 0
    awaiting_count = 0
    selected_count = 0
    rejected_count = 0

    for o in opps:
        if o.status == OpportunityStatus.SELECTED:
            selected_count += 1
        elif o.status == OpportunityStatus.REJECTED:
            rejected_count += 1
        elif o.status in {OpportunityStatus.COMPLETED, OpportunityStatus.SUBMITTED}:
            awaiting_count += 1
        elif o.status in {
            OpportunityStatus.ROUND_SCHEDULED,
            OpportunityStatus.SHORTLISTED,
            OpportunityStatus.REGISTERED,
        }:
            upcoming_count += 1

        if o.due_at and o.status not in {
            OpportunityStatus.SELECTED,
            OpportunityStatus.REJECTED,
            OpportunityStatus.NO_RESPONSE,
            OpportunityStatus.COMPLETED,
        }:
            dt = parse_iso_datetime(o.due_at)
            if dt and now <= dt <= now + timedelta(hours=48):
                deadlines_48h.append(o.model_dump(mode="json"))

        if o.status in {OpportunityStatus.APPLIED, OpportunityStatus.REGISTERED}:
            created_dt = parse_iso_datetime(o.created_at)
            if created_dt and (now - created_dt) >= timedelta(days=7):
                followups_due.append(o.model_dump(mode="json"))

    reminders = []
    for r in repo.list_reminders(limit=50):
        o = opp_map.get(r.opportunity_id)
        reminders.append(
            {
                **r.model_dump(mode="json"),
                "company": o.company if o else f"#{r.opportunity_id}",
                "role": o.role if o else "",
            }
        )

    return {
        "demo_mode": settings.demo_mode,
        "summary": {
            "total_applied": len(opps),
            "upcoming": upcoming_count,
            "awaiting_result": awaiting_count,
            "selected": selected_count,
            "rejected": rejected_count,
        },
        "needs_action": {
            "deadlines_48h": deadlines_48h,
            "pending_confirmations": [q.model_dump(mode="json") for q in pending],
            "followups_due": followups_due,
        },
        "opportunities": [o.model_dump(mode="json") for o in opps],
        "pending_questions": [q.model_dump(mode="json") for q in pending],
        "reminders": reminders,
        "audit_logs": [a.model_dump(mode="json") for a in repo.list_audit_logs(limit=25)],
    }


@app.post("/api/reminders/check")
def api_check_reminders(
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    alerts: list[str] = []
    wa = WhatsAppNotifier(repo=repo)

    def _collect_and_send(msg: str) -> None:
        alerts.append(msg)
        if wa.is_configured:
            wa.send_reminder(msg)

    count = dispatch_due_reminders(repo, _collect_and_send, demo_mode=settings.demo_mode)
    return {"dispatched": count, "alerts": alerts, "whatsapp_enabled": wa.is_configured}


@app.post("/api/whatsapp/remind/{opp_id}")
def api_send_whatsapp_reminder(
    opp_id: int,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Send or preview a WhatsApp reminder for a specific opportunity (official link included)."""
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    opp = repo.get_opportunity(opp_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    msg = format_whatsapp_reminder(opp)
    wa = WhatsAppNotifier(repo=repo)
    sent = wa.send_reminder(msg, opp=opp) if wa.is_configured else False
    return {
        "sent": sent,
        "whatsapp_configured": wa.is_configured,
        "preview": msg,
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "applypilot",
        "demo_mode": str(settings.demo_mode).lower(),
    }


@app.post("/api/capture")
def api_capture(
    body: CaptureRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    combined = f"Title: {body.title}\nURL: {body.url}\n\n{body.text}".strip()

    def _on_saved(opp: Opportunity) -> None:
        if state.on_saved:
            state.on_saved(opp)
        else:
            schedule_deadline_reminders(repo, opp, rounds=repo.list_rounds(opp.id), demo_mode=settings.demo_mode)

    outcome = process_extension_capture(
        repo,
        text=combined,
        llm_client=state.llm_client,
        on_saved=_on_saved,
    )
    return {
        "status": outcome.status,
        "message": outcome.message,
        "question_id": outcome.question_id,
        "opportunity": outcome.opportunity.model_dump(mode="json") if outcome.opportunity else None,
    }


class MessageCaptureRequest(BaseModel):
    message: str


@app.post("/api/capture/message")
def api_capture_message(
    body: MessageCaptureRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Capture a pasted WhatsApp, SMS, or email message directly from the dashboard."""
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()

    def _on_saved(opp: Opportunity) -> None:
        if state.on_saved:
            state.on_saved(opp)
        else:
            schedule_deadline_reminders(repo, opp, rounds=repo.list_rounds(opp.id), demo_mode=settings.demo_mode)

    outcome = process_extension_capture(
        repo,
        text=body.message,
        llm_client=state.llm_client,
        on_saved=_on_saved,
    )
    return {
        "status": outcome.status,
        "message": outcome.message,
        "question_id": outcome.question_id,
        "opportunity": outcome.opportunity.model_dump(mode="json") if outcome.opportunity else None,
    }


@app.post("/api/confirm")
def api_confirm(
    body: ConfirmRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    outcome = confirm_pending_question(
        state.get_repo(),
        question_id=body.question_id,
        answer=body.answer,
        on_saved=state.on_saved,
    )
    return {
        "status": outcome.status,
        "message": outcome.message,
        "opportunity": outcome.opportunity.model_dump(mode="json") if outcome.opportunity else None,
    }


@app.get("/api/opportunities")
def api_opportunities(
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> list[dict[str, Any]]:
    _verify_owner_token(x_extension_token, x_owner_token)
    return [o.model_dump(mode="json") for o in state.get_repo().list_opportunities()]


@app.post("/api/opportunities/manual/preview")
def api_manual_preview(
    body: ManualOpportunityRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    dups = state.get_repo().find_duplicates(body.company, body.role, body.link)
    return {
        "item": body.model_dump(mode="json"),
        "duplicate_count": len(dups),
        "duplicates": [d.model_dump(mode="json") for d in dups],
    }


@app.post("/api/opportunities/manual")
def api_manual_create(
    body: ManualOpportunityRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    opp = repo.create_opportunity(
        OpportunityCreate(
            type=body.type,
            company=body.company,
            role=body.role,
            location=body.location,
            work_mode=body.work_mode,
            platform=body.platform,
            link=body.link,
            status=body.status,
            round=body.round,
            next_step=body.next_step,
            due_at=body.due_at,
            registration_deadline=body.registration_deadline,
            start_date=body.start_date,
            end_date=body.end_date,
            skills=body.skills,
            eligibility=body.eligibility,
            hr_contact=body.hr_contact,
            description=body.description,
        )
    )
    repo.add_update(
        opp.id,
        source="manual",
        source_message_id=f"manual-{opp.id}",
        summary=f"Manually added ({opp.status.value})",
    )
    repo.log_audit(
        actor="dashboard",
        action="manual_add",
        input_summary=f"{opp.company} - {opp.role}",
        decision="save",
        reason="User added manually via dashboard",
        result=f"saved #{opp.id}",
    )
    if state.on_saved:
        state.on_saved(opp)
    else:
        schedule_deadline_reminders(repo, opp, rounds=repo.list_rounds(opp.id), demo_mode=settings.demo_mode)
    return {"opportunity": opp.model_dump(mode="json")}


@app.get("/api/opportunities/{opp_id}")
def api_opportunity_detail(
    opp_id: int,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    opp = repo.get_opportunity(opp_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    updates = repo.list_updates(opp_id)
    rounds = repo.list_rounds(opp_id)
    return {
        "opportunity": opp.model_dump(mode="json"),
        "updates": [u.model_dump(mode="json") for u in updates],
        "rounds": [r.model_dump(mode="json") for r in rounds],
    }


@app.post("/api/opportunities/{opp_id}/rounds/{round_id}/done")
def api_mark_round_done(
    opp_id: int,
    round_id: int,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Mark a stage/round as Done and advance the next Upcoming stage to Current."""
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    opp = repo.get_opportunity(opp_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    rounds = repo.list_rounds(opp_id)
    if not rounds:
        raise HTTPException(status_code=404, detail="No rounds found")

    from app.models.schemas import RoundItem

    updated_items: list[RoundItem] = []
    found = False
    promoted_next: Optional[RoundItem] = None
    for idx, r in enumerate(rounds):
        status_val = r.status
        if r.id == round_id:
            status_val = "Done"
            found = True
        elif found and promoted_next is None and status_val == "Upcoming":
            status_val = "Current"
        item = RoundItem(
            name=r.name,
            start_at=r.start_at,
            end_at=r.end_at,
            description=r.description,
            submission_needed=r.submission_needed,
            status=status_val,  # type: ignore[arg-type]
        )
        if status_val == "Current" and promoted_next is None:
            promoted_next = item
        updated_items.append(item)

    if not found:
        raise HTTPException(status_code=404, detail="Round not found")

    new_rounds = repo.replace_rounds(opp_id, updated_items)
    if promoted_next:
        opp = repo.update_opportunity(
            opp_id,
            round=promoted_next.name,
            next_step=promoted_next.description or promoted_next.name,
            due_at=promoted_next.end_at or promoted_next.start_at or opp.due_at,
        ) or opp
    else:
        opp = repo.update_opportunity(opp_id, status=OpportunityStatus.COMPLETED) or opp

    repo.add_update(
        opp_id,
        source="dashboard",
        source_message_id=f"round-done-{opp_id}-{round_id}-{opp.updated_at}",
        summary=f"Completed round #{round_id}; next: {opp.round or opp.status.value}",
    )
    return {
        "opportunity": opp.model_dump(mode="json"),
        "rounds": [r.model_dump(mode="json") for r in new_rounds],
    }


@app.patch("/api/opportunities/{opp_id}")
def api_opportunity_update(
    opp_id: int,
    body: OpportunityPatchRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if "type" in fields and isinstance(fields["type"], OpportunityType):
        fields["type"] = fields["type"].value
    opp = repo.update_opportunity(opp_id, **fields)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    repo.add_update(
        opp.id,
        source="dashboard",
        source_message_id=f"edit-{opp.id}-{opp.updated_at}",
        summary=f"Edited via dashboard (status: {opp.status.value})",
    )
    repo.log_audit(
        actor="dashboard",
        action="edit_opportunity",
        input_summary=f"#{opp.id} {opp.company}",
        decision="save",
        reason="User edited opportunity",
        result=opp.status.value,
    )
    if state.on_saved:
        state.on_saved(opp)
    else:
        schedule_deadline_reminders(repo, opp, rounds=repo.list_rounds(opp.id), demo_mode=settings.demo_mode)
    return {"opportunity": opp.model_dump(mode="json")}


@app.delete("/api/opportunities/{opp_id}")
def api_opportunity_delete(
    opp_id: int,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, bool]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    opp = repo.get_opportunity(opp_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    deleted = repo.delete_opportunity(opp_id)
    repo.log_audit(
        actor="dashboard",
        action="delete_opportunity",
        input_summary=f"#{opp_id} {opp.company}",
        decision="save",
        reason="User confirmed delete",
        result="deleted" if deleted else "not_found",
    )
    return {"deleted": deleted}


@app.post("/api/csv/preview")
def api_csv_preview(
    body: CsvPreviewRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    reader = csv.DictReader(io.StringIO(body.csv_text.strip()))
    preview_rows: list[dict[str, Any]] = []
    dup_count = 0
    valid_statuses = {s.value for s in OpportunityStatus}

    for raw in reader:
        norm = {str(k or "").strip().lower(): str(v or "").strip() for k, v in raw.items()}
        company = norm.get("company", "")
        if not company:
            continue
        role = norm.get("role", "")
        link = norm.get("link", "")
        otype = norm.get("type", "job").lower()
        if otype not in {"job", "hackathon"}:
            otype = "job"
        status = norm.get("status", "Applied")
        if status not in valid_statuses:
            status = "Applied"
        dups = repo.find_duplicates(company, role, link)
        is_dup = len(dups) > 0
        if is_dup:
            dup_count += 1
        preview_rows.append(
            {
                "type": otype,
                "company": company,
                "role": role,
                "location": norm.get("location", ""),
                "platform": norm.get("platform", ""),
                "status": status,
                "round": norm.get("round", ""),
                "next_step": norm.get("next_step", ""),
                "due_at": norm.get("due_at", ""),
                "link": link,
                "is_duplicate": is_dup,
            }
        )
    return {"rows": preview_rows, "duplicate_count": dup_count}


@app.post("/api/csv/import")
def api_csv_import(
    body: CsvImportRequest,
    x_extension_token: Optional[str] = Header(default=None),
    x_owner_token: Optional[str] = Header(default=None),
) -> dict[str, int]:
    _verify_owner_token(x_extension_token, x_owner_token)
    repo = state.get_repo()
    imported = 0
    skipped = 0
    for row in body.rows:
        company = str(row.get("company", "")).strip()
        role = str(row.get("role", "")).strip()
        link = str(row.get("link", "")).strip()
        if not company:
            skipped += 1
            continue
        if body.skip_duplicates and repo.find_duplicates(company, role, link):
            skipped += 1
            continue
        opp = repo.create_opportunity(
            OpportunityCreate(
                type=OpportunityType(row.get("type", "job")),
                company=company,
                role=role,
                location=str(row.get("location", "")),
                platform=str(row.get("platform", "")),
                link=link,
                status=OpportunityStatus(row.get("status", "Applied")),
                round=str(row.get("round", "")),
                next_step=str(row.get("next_step", "")),
                due_at=str(row.get("due_at", "")),
            )
        )
        repo.add_update(
            opp.id,
            source="csv",
            source_message_id=f"csv-{opp.id}",
            summary=f"Imported from CSV ({opp.status.value})",
        )
        schedule_deadline_reminders(repo, opp, demo_mode=settings.demo_mode)
        imported += 1
    repo.log_audit(
        actor="dashboard",
        action="csv_import",
        input_summary=f"imported={imported}, skipped={skipped}",
        decision="save",
        reason="User confirmed CSV import",
        result="imported",
    )
    return {"imported": imported, "skipped": skipped}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
