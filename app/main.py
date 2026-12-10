"""FastAPI entry point for ApplyPilot."""

from fastapi import FastAPI
from app.config import settings

app = FastAPI(title="ApplyPilot", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    """Return service health status."""
    return {
        "status": "ok",
        "service": "applypilot",
        "demo_mode": str(settings.demo_mode).lower(),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
