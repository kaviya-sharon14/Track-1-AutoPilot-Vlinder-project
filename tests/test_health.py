"""Smoke test for ApplyPilot FastAPI app startup."""

import asyncio
import httpx
from app.main import app


def test_health_endpoint() -> None:
    async def _run() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/health")

    response = asyncio.run(_run())
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "applypilot"


def test_dashboard_endpoint() -> None:
    async def _run() -> tuple[httpx.Response, httpx.Response]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            page = await client.get("/")
            api = await client.get("/api/dashboard")
            return page, api

    page, api = asyncio.run(_run())
    assert page.status_code == 200
    assert "ApplyPilot Dashboard" in page.text
    assert api.status_code == 200
    assert "opportunities" in api.json()
