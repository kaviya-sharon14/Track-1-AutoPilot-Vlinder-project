"""Unit tests for Phase 5: Google Sheets sync, escaping, retries, and no duplicate rows."""

from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType
from app.services.sheets_sync import SHEET_HEADERS, SheetsSyncService, escape_sheet_value


class InMemorySheetsClient:
    def __init__(self) -> None:
        self.rows: list[list[str]] = []

    def get_rows(self, spreadsheet_id: str, range_name: str) -> list[list[str]]:
        if range_name.endswith("!A1:K1"):
            return [self.rows[0]] if self.rows else []
        return list(self.rows)

    def update_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        if range_name.endswith("!A1:K1"):
            if not self.rows:
                self.rows.append(values[0])
            else:
                self.rows[0] = values[0]
            return
        # e.g. Sheet1!A2:K2
        row_part = range_name.split("!")[1].split(":")[0]
        row_idx = int("".join(ch for ch in row_part if ch.isdigit())) - 1
        self.rows[row_idx] = values[0]

    def append_row(self, spreadsheet_id: str, range_name: str, values: list[list[str]]) -> None:
        self.rows.append(values[0])


def test_escape_sheet_values() -> None:
    assert escape_sheet_value("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert escape_sheet_value("+cmd") == "'+cmd"
    assert escape_sheet_value("-1+1") == "'-1+1"
    assert escape_sheet_value("@evil") == "'@evil"
    assert escape_sheet_value("Acme Corp") == "Acme Corp"


def test_sheets_sync_no_duplicate_rows_on_repeated_runs(tmp_path) -> None:
    db_file = str(tmp_path / "sheets.db")
    init_db(db_file)
    repo = Repository(db_file)

    opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.JOB,
            company="=EvilFormulaCorp",
            role="SWE",
            platform="LinkedIn",
            status=OpportunityStatus.APPLIED,
        )
    )

    client = InMemorySheetsClient()
    syncer = SheetsSyncService(repo=repo, client=client, spreadsheet_id="sheet-123")

    # First sync -> header + 1 row
    res1 = syncer.sync_all()
    assert res1 == {"updated": 0, "appended": 1}
    assert len(client.rows) == 2
    assert client.rows[0] == SHEET_HEADERS
    assert client.rows[1][2] == "'=EvilFormulaCorp"

    # Update status and sync again -> still only 1 data row (no duplicates)
    repo.update_opportunity(opp.id, status=OpportunityStatus.SHORTLISTED)
    res2 = syncer.sync_all()
    assert res2 == {"updated": 1, "appended": 0}
    assert len(client.rows) == 2
    assert client.rows[1][5] == "Shortlisted"
