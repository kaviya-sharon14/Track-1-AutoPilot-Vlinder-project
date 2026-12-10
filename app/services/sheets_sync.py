"""Google Sheets sync service with formula-injection escaping and zero duplicate rows."""

from typing import Any, Optional, Protocol

from app.config import settings
from app.db.repository import Repository
from app.models.schemas import Opportunity
from app.services.retry import retry_with_backoff

SHEET_HEADERS = [
    "ID",
    "Type",
    "Company",
    "Role",
    "Platform",
    "Status",
    "Round",
    "Next Step",
    "Due At",
    "Link",
    "Updated At",
]


def escape_sheet_value(value: str) -> str:
    """Prefix values starting with =, +, -, or @ with a single quote to prevent formula injection."""
    if value and value[0] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def opportunity_to_row(opp: Opportunity) -> list[str]:
    """Convert an Opportunity to a safe, escaped Google Sheet row."""
    raw = [
        str(opp.id),
        opp.type.value,
        opp.company,
        opp.role,
        opp.platform,
        opp.status.value,
        opp.round,
        opp.next_step,
        opp.due_at,
        opp.link,
        opp.updated_at,
    ]
    return [escape_sheet_value(cell) for cell in raw]


class SheetsClientProtocol(Protocol):
    def get_rows(self, spreadsheet_id: str, range_name: str) -> list[list[str]]:
        ...

    def update_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        ...

    def append_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        ...


class GoogleSheetsClient:
    """Thin wrapper over Google Sheets API v4."""

    def __init__(self, creds: Any) -> None:
        from googleapiclient.discovery import build

        self._service = build("sheets", "v4", credentials=creds, cache_discovery=False)

    def get_rows(self, spreadsheet_id: str, range_name: str) -> list[list[str]]:
        res = (
            self._service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=range_name)
            .execute()
        )
        return res.get("values", [])

    def update_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        (
            self._service.spreadsheets()
            .values()
            .update(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                body={"values": values},
            )
            .execute()
        )

    def append_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        (
            self._service.spreadsheets()
            .values()
            .append(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": values},
            )
            .execute()
        )


class SheetsSyncService:
    """Syncs SQLite opportunities to a Google Sheet without creating duplicate rows."""

    def __init__(
        self,
        repo: Repository,
        client: SheetsClientProtocol,
        spreadsheet_id: str = "",
        sheet_name: str = "Sheet1",
    ) -> None:
        self.repo = repo
        self.client = client
        self.spreadsheet_id = spreadsheet_id or settings.google_sheet_id
        self.sheet_name = sheet_name

    def ensure_headers(self) -> None:
        rows = retry_with_backoff(
            lambda: self.client.get_rows(self.spreadsheet_id, f"{self.sheet_name}!A1:K1")
        )
        if not rows:
            retry_with_backoff(
                lambda: self.client.update_row(
                    self.spreadsheet_id, f"{self.sheet_name}!A1:K1", [SHEET_HEADERS]
                )
            )

    def sync_opportunity(self, opp: Opportunity) -> str:
        """Upsert a single opportunity row by ID (column A). Returns 'updated' or 'appended'."""
        self.ensure_headers()
        rows = retry_with_backoff(
            lambda: self.client.get_rows(self.spreadsheet_id, f"{self.sheet_name}!A:K")
        )
        target_id = str(opp.id)
        row_values = opportunity_to_row(opp)

        for idx, row in enumerate(rows[1:], start=2):
            if row and str(row[0]).strip() == target_id:
                retry_with_backoff(
                    lambda r=f"{self.sheet_name}!A{idx}:K{idx}": self.client.update_row(
                        self.spreadsheet_id, r, [row_values]
                    )
                )
                self.repo.log_audit(
                    actor="sheets_sync",
                    action="sync_row",
                    input_summary=f"id={opp.id} {opp.company}",
                    decision="auto",
                    reason="Matched existing sheet row",
                    result="updated",
                )
                return "updated"

        retry_with_backoff(
            lambda: self.client.append_row(
                self.spreadsheet_id, f"{self.sheet_name}!A:K", [row_values]
            )
        )
        self.repo.log_audit(
            actor="sheets_sync",
            action="sync_row",
            input_summary=f"id={opp.id} {opp.company}",
            decision="auto",
            reason="No existing sheet row",
            result="appended",
        )
        return "appended"

    def sync_all(self) -> dict[str, int]:
        """Idempotently sync all opportunities in SQLite to Google Sheets."""
        counts = {"updated": 0, "appended": 0}
        for opp in self.repo.list_opportunities():
            action = self.sync_opportunity(opp)
            counts[action] += 1
        return counts
