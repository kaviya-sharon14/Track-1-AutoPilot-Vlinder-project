"""FastAPI entry point for ApplyPilot."""

from contextlib import asynccontextmanager
from typing import Any, Callable, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import Opportunity
from app.services.extractor import LLMClient
from app.services.pipeline import confirm_pending_question, process_capture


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
    state.get_repo()
    yield


app = FastAPI(title="ApplyPilot", version="0.1.0", lifespan=lifespan)


def _verify_extension_token(x_extension_token: Optional[str]) -> None:
    expected = state.extension_token
    if expected and x_extension_token != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing extension token")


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
