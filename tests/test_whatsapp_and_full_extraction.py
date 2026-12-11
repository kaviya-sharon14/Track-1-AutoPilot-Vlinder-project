"""Tests for full-page job/hackathon extraction, round progression, and WhatsApp Cloud API."""

import asyncio
import json

import httpx

from app.db.database import init_db
from app.db.repository import Repository
from app.main import app, state
from app.models.schemas import OpportunityCreate, OpportunityStatus, OpportunityType, RoundItem
from app.services.extractor import LocalFallbackClient
from app.services.pipeline import process_extension_capture
from app.services.whatsapp import WhatsAppNotifier, format_whatsapp_reminder


def test_full_job_page_extraction_and_no_date_guessing(tmp_path) -> None:
    db_file = str(tmp_path / "full_job.db")
    init_db(db_file)
    repo = Repository(db_file)
    llm = LocalFallbackClient()

    page_text = (
        "Title: Machine Learning Engineer - Bengaluru - Honhr | Naukri\n"
        "URL: https://www.naukri.com/job-listings-honhr-ml\n\n"
        "Applied on 10 Dec 2026\n"
        "Key Skills: Python, Machine Learning, FastAPI, SQL\n"
        "Eligibility Criteria: B.Tech / B.E with 0 to 2 years of experience, CGPA >= 7.0\n"
        "CTC: 8 LPA | Full-time Onsite\n"
        "HR Contact: recruiter@honhr.test\n"
        "Round 1: Online Assessment\n"
        "Round 2: Technical Interview\n"
    )
    res = process_extension_capture(repo, text=page_text, llm_client=llm)
    assert res.status == "saved"
    opp = res.opportunity
    assert opp is not None
    assert opp.company == "Honhr"
    assert opp.role == "Machine Learning Engineer"
    assert opp.location == "Bengaluru"
    assert opp.work_mode == "Onsite"
    assert "Python" in opp.skills
    assert "0 to 2 years of experience" in opp.eligibility
    assert "recruiter@honhr.test" in opp.hr_contact
    assert "CTC: 8 LPA" in opp.description
    # "Applied on 10 Dec 2026" must NOT be guessed as an interview due_at!
    assert opp.due_at == ""
    rounds = repo.list_rounds(opp.id)
    assert len(rounds) == 2
    assert rounds[0].description == "Online Assessment"


def test_round_mark_done_and_whatsapp_cloud_api_masking(tmp_path) -> None:
    db_file = str(tmp_path / "wa_full.db")
    init_db(db_file)
    repo = Repository(db_file)

    opp = repo.create_opportunity(
        OpportunityCreate(
            type=OpportunityType.HACKATHON,
            company="AutoPilot Hack",
            role="AI Track",
            work_mode="Online",
            platform="Unstop",
            link="https://unstop.com/hack/autopilot",
            status=OpportunityStatus.REGISTERED,
            round="Round 1: Idea Deck",
            next_step="Submit 5-slide PPT on portal",
            due_at="2026-12-12T18:00:00+05:30",
        )
    )
    rounds = repo.replace_rounds(
        opp.id,
        [
            RoundItem(
                name="Round 1: Idea Deck",
                start_at="2026-12-12T10:00:00+05:30",
                end_at="2026-12-12T18:00:00+05:30",
                description="Submit 5-slide PPT on portal",
                submission_needed=True,
                status="Current",
            ),
            RoundItem(
                name="Round 2: Prototype Demo",
                start_at="2026-12-15T10:00:00+05:30",
                end_at="2026-12-15T20:00:00+05:30",
                description="Upload GitHub repo and 3-min video",
                submission_needed=True,
                status="Upcoming",
            ),
        ],
    )

    # 1. WhatsApp message formatting includes applied date, round, task, and official link
    msg = format_whatsapp_reminder(opp)
    assert "AutoPilot Hack" in msg
    assert "https://unstop.com/hack/autopilot" in msg
    assert "Submit 5-slide PPT on portal" in msg

    # 2. WhatsApp Cloud API call with mock transport masks recipient phone number in audit_log
    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"messages": [{"id": "wamid.123"}]})

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    wa = WhatsAppNotifier(
        repo=repo,
        access_token="wa-secret-token",
        phone_number_id="100200300",
        recipient_number="+91 9876543210",
        template_name="applypilot_reminder",
        use_template=True,
        http_client=mock_client,
    )
    assert wa.send_reminder(msg, opp=opp) is True
    assert len(captured_requests) == 1
    assert captured_requests[0]["type"] == "template"
    assert captured_requests[0]["to"] == "919876543210"

    logs = repo.list_audit_logs()
    assert "9876543210" not in logs[0].input_summary
    assert "3210" not in logs[0].input_summary
    assert "[REDACTED]" in logs[0].input_summary
    assert "9876543210" not in repr(wa)
    assert "wa-secret-token" not in repr(wa)

    # 3. API: mark Round 1 Done -> advances Round 2 to Current, plus WhatsApp preview endpoint
    prev_repo, prev_token = state.repo, state.extension_token
    state.repo = repo
    state.extension_token = ""

    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            done_res = (
                await client.post(f"/api/opportunities/{opp.id}/rounds/{rounds[0].id}/done")
            ).json()
            assert done_res["rounds"][0]["status"] == "Done"
            assert done_res["rounds"][1]["status"] == "Current"
            assert done_res["opportunity"]["round"] == "Round 2: Prototype Demo"

            wa_prev = (await client.post(f"/api/whatsapp/remind/{opp.id}")).json()
            assert "https://unstop.com/hack/autopilot" in wa_prev["preview"]
            assert "9876543210" not in json.dumps(wa_prev)

    try:
        asyncio.run(_run())
    finally:
        state.repo, state.extension_token = prev_repo, prev_token


def test_whatsapp_reads_number_from_env_safely(monkeypatch) -> None:
    import importlib
    import app.config as cfg

    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "env-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "12345")
    monkeypatch.setenv("WHATSAPP_RECIPIENT_NUMBER", "+15550109999")
    importlib.reload(cfg)
    try:
        assert cfg.settings.whatsapp_recipient_number == "+15550109999"
        notifier = WhatsAppNotifier(
            access_token=cfg.settings.whatsapp_access_token,
            phone_number_id=cfg.settings.whatsapp_phone_number_id,
            recipient_number=cfg.settings.whatsapp_recipient_number,
        )
        assert notifier.is_configured is True
        assert "15550109999" not in repr(notifier)
    finally:
        monkeypatch.delenv("WHATSAPP_ACCESS_TOKEN", raising=False)
        monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)
        monkeypatch.delenv("WHATSAPP_RECIPIENT_NUMBER", raising=False)
        importlib.reload(cfg)
