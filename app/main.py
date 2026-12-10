"""FastAPI entry point for ApplyPilot."""

from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.config import settings
from app.dashboard import DASHBOARD_HTML
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import Opportunity
from app.scheduler.jobs import create_scheduler, resume_on_startup
from app.services.calendar_sync import CalendarSyncService, GoogleCalendarClient
from app.services.extractor import LLMClient
from app.services.gmail_watcher import GmailWatcher, GoogleGmailClient
from app.services.google_auth import GoogleAuthExpiredError, load_google_credentials
from app.services.pipeline import confirm_pending_question, process_capture
from app.services.reminders import dispatch_due_reminders, schedule_deadline_reminders
from app.services.sheets_sync import GoogleSheetsClient, SheetsSyncService


class CaptureRequest(BaseModel):
    url: str = ""
    title: str = ""
    text: str = ""


class ConfirmRequest(BaseModel):
    question_id: int
    answer: str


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
        schedule_deadline_reminders(repo, opp, demo_mode=settings.demo_mode)
        if sheets_sync:
            sheets_sync.sync_opportunity(opp)
        if calendar_sync and opp.due_at:
            calendar_sync.sync_event(opp)

    state.on_saved = _on_saved_or_updated
    if bot:
        bot.on_saved = _on_saved_or_updated
        if gmail_watcher:
            gmail_watcher.on_updated = _on_saved_or_updated
            bot.on_check_now = lambda: str(gmail_watcher.poll_and_process())

    scheduler = create_scheduler(repo, bot=bot, gmail_watcher=gmail_watcher)
    if bot or gmail_watcher:
        scheduler.start()
        resume_on_startup(repo, bot)
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


app = FastAPI(title="ApplyPilot", version="0.1.0", lifespan=lifespan)


def _verify_extension_token(x_extension_token: Optional[str]) -> None:
    expected = state.extension_token
    if expected and x_extension_token != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing extension token")


@app.get("/", response_class=HTMLResponse)
def dashboard_page() -> str:
    """Serve the ApplyPilot web dashboard."""
    return DASHBOARD_HTML


@app.get("/api/dashboard")
def api_dashboard() -> dict[str, Any]:
    """Return opportunities, pending questions, reminders, and audit logs for the dashboard."""
    repo = state.get_repo()
    opps = repo.list_opportunities()
    opp_map = {o.id: o for o in opps}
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
        "opportunities": [o.model_dump(mode="json") for o in opps],
        "pending_questions": [q.model_dump(mode="json") for q in repo.get_open_pending_questions()],
        "reminders": reminders,
        "audit_logs": [a.model_dump(mode="json") for a in repo.list_audit_logs(limit=25)],
    }


@app.post("/api/reminders/check")
def api_check_reminders() -> dict[str, Any]:
    """Dispatch any due reminders now and return the alert messages."""
    repo = state.get_repo()
    alerts: list[str] = []
    count = dispatch_due_reminders(repo, alerts.append, demo_mode=settings.demo_mode)
    return {"dispatched": count, "alerts": alerts}


@app.post("/api/demo/seed")
def api_demo_seed() -> dict[str, int]:
    """Seed synthetic demo opportunities if the database is empty."""
    from demo.seed_demo import seed_demo

    repo = state.get_repo()
    count = seed_demo(repo.db_path)
    return {"seeded": count}


@app.get("/health")
def health() -> dict[str, str]:
    """Return service health status."""
    return {
        "status": "ok",
        "service": "applypilot",
        "demo_mode": str(settings.demo_mode).lower(),
    }


@app.post("/api/capture")
def api_capture(
    body: CaptureRequest,
    x_extension_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Receive page text/URL from Chrome extension and return preview + question_id."""
    _verify_extension_token(x_extension_token)
    combined = f"Title: {body.title}\nURL: {body.url}\n\n{body.text}".strip()
    outcome = process_capture(
        state.get_repo(),
        text=combined,
        source="extension",
        llm_client=state.llm_client,
    )
    return {
        "status": outcome.status,
        "message": outcome.message,
        "question_id": outcome.question_id,
    }


@app.post("/api/confirm")
def api_confirm(
    body: ConfirmRequest,
    x_extension_token: Optional[str] = Header(default=None),
) -> dict[str, Any]:
    """Confirm or cancel a pending capture from the Chrome extension."""
    _verify_extension_token(x_extension_token)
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
) -> list[dict[str, Any]]:
    """List tracked opportunities."""
    _verify_extension_token(x_extension_token)
    return [o.model_dump(mode="json") for o in state.get_repo().list_opportunities()]


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
