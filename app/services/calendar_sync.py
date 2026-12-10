"""Google Calendar sync service: creates events and updates the same event when a date changes."""

from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Protocol

from app.config import settings
from app.db.repository import Repository
from app.models.schemas import Opportunity
from app.services.retry import retry_with_backoff


def parse_iso_datetime(value: str) -> Optional[datetime]:
    raw = value.strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


class CalendarClientProtocol(Protocol):
    def create_event(self, calendar_id: str, body: dict[str, Any]) -> str:
        ...

    def update_event(self, calendar_id: str, event_id: str, body: dict[str, Any]) -> None:
        ...


class GoogleCalendarClient:
    """Thin wrapper over Google Calendar API v3."""

    def __init__(self, creds: Any) -> None:
        from googleapiclient.discovery import build

        self._service = build("calendar", "v3", credentials=creds, cache_discovery=False)

    def create_event(self, calendar_id: str, body: dict[str, Any]) -> str:
        created = (
            self._service.events()
            .insert(calendarId=calendar_id, body=body)
            .execute()
        )
        return str(created["id"])

    def update_event(self, calendar_id: str, event_id: str, body: dict[str, Any]) -> None:
        (
            self._service.events()
            .patch(calendarId=calendar_id, eventId=event_id, body=body)
            .execute()
        )


def build_event_body(opp: Opportunity, start_dt: datetime) -> dict[str, Any]:
    end_dt = start_dt + timedelta(hours=1)
    title_parts = [p for p in [opp.company, opp.role, opp.round or opp.status.value] if p]
    return {
        "summary": " | ".join(title_parts),
        "description": (
            f"Type: {opp.type.value}\n"
            f"Status: {opp.status.value}\n"
            f"Next step: {opp.next_step or '-'}\n"
            f"Link: {opp.link or '-'}"
        ),
        "start": {"dateTime": start_dt.isoformat()},
        "end": {"dateTime": end_dt.isoformat()},
    }


class CalendarSyncService:
    """Creates or updates a single Google Calendar event per opportunity."""

    def __init__(
        self,
        repo: Repository,
        client: CalendarClientProtocol,
        calendar_id: str = "",
    ) -> None:
        self.repo = repo
        self.client = client
        self.calendar_id = calendar_id or settings.google_calendar_id

    def sync_event(self, opp: Opportunity) -> Optional[str]:
        start_dt = parse_iso_datetime(opp.due_at)
        if start_dt is None:
            return None

        body = build_event_body(opp, start_dt)

        if opp.calendar_event_id:
            retry_with_backoff(
                lambda: self.client.update_event(self.calendar_id, opp.calendar_event_id, body)
            )
            self.repo.log_audit(
                actor="calendar_sync",
                action="update_event",
                input_summary=f"id={opp.id} event={opp.calendar_event_id}",
                decision="auto",
                reason="Updated existing calendar event for changed/synced date",
                result="updated",
            )
            return opp.calendar_event_id

        event_id = retry_with_backoff(
            lambda: self.client.create_event(self.calendar_id, body)
        )
        self.repo.update_opportunity(opp.id, calendar_event_id=event_id)
        self.repo.log_audit(
            actor="calendar_sync",
            action="create_event",
            input_summary=f"id={opp.id} {opp.company}",
            decision="auto",
            reason="Created calendar event for opportunity deadline",
            result=f"created event_id={event_id}",
        )
        return event_id

    def sync_all_dates(self, opp: Opportunity, rounds: Optional[list] = None) -> list[str]:
        """Create/update calendar events for primary due_at plus distinct event/round dates."""
        created_ids: list[str] = []
        primary_id = self.sync_event(opp)
        if primary_id:
            created_ids.append(primary_id)

        extra_dates: list[tuple[str, str]] = []
        if opp.registration_deadline and opp.registration_deadline != opp.due_at:
            extra_dates.append(("Registration deadline", opp.registration_deadline))
        if opp.start_date and opp.start_date != opp.due_at:
            extra_dates.append(("Start date", opp.start_date))
        if opp.end_date and opp.end_date != opp.due_at:
            extra_dates.append(("End date", opp.end_date))
        for rnd in rounds or []:
            r_date = getattr(rnd, "start_at", "") or getattr(rnd, "end_at", "")
            if r_date and r_date != opp.due_at:
                extra_dates.append((getattr(rnd, "name", "Round"), r_date))

        for label, date_str in extra_dates:
            dt = parse_iso_datetime(date_str)
            if dt is None:
                continue
            key = f"cal_evt:{opp.id}:{label}:{dt.date().isoformat()}"
            if self.repo.get_preference(key):
                continue
            body = {
                "summary": f"{opp.company} | {label}",
                "description": f"{opp.role or opp.type.value}\nLink: {opp.link or '-'}",
                "start": {"dateTime": dt.isoformat()},
                "end": {"dateTime": (dt + timedelta(hours=1)).isoformat()},
            }
            eid = retry_with_backoff(lambda b=body: self.client.create_event(self.calendar_id, b))
            self.repo.set_preference(key, eid)
            created_ids.append(eid)
        return created_ids
