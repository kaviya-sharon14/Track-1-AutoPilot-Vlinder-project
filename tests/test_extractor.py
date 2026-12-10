"""Unit tests for Phase 2: text & screenshot extraction, schema validation, retry, and cleanup."""

import json
import os
from typing import Optional

from app.models.schemas import OpportunityStatus, OpportunityType
from app.services.extractor import extract_from_screenshot_file, extract_opportunity


class FakeLLMClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls = 0

    def generate_json(
        self,
        prompt: str,
        image_bytes: Optional[bytes] = None,
        mime_type: str = "image/png",
    ) -> str:
        self.calls += 1
        return self.responses.pop(0)


def test_extract_valid_json() -> None:
    payload = json.dumps(
        {
            "type": "hackathon",
            "company": "Vlinder AI",
            "role": "Track 1 Autopilot",
            "platform": "Unstop",
            "link": "https://unstop.com/vlinder",
            "status": "Shortlisted",
            "round": "Round 1",
            "next_step": "Submit prototype",
            "due_at": "",
            "confidence": 0.94,
            "summary": "Shortlisted for Round 1",
            "is_relevant": True,
        }
    )
    client = FakeLLMClient([payload])
    result = extract_opportunity("You are shortlisted for Round 1 at Vlinder AI!", client=client)
    assert result.needs_user_question is False
    assert result.attempts == 1
    assert result.opportunity is not None
    assert result.opportunity.type == OpportunityType.HACKATHON
    assert result.opportunity.status == OpportunityStatus.SHORTLISTED
    assert result.opportunity.due_at == ""


def test_invalid_output_retries_once_then_succeeds() -> None:
    valid = json.dumps(
        {
            "type": "job",
            "company": "Acme",
            "role": "SWE Intern",
            "platform": "LinkedIn",
            "link": "",
            "status": "Applied",
            "round": "",
            "next_step": "",
            "due_at": "",
            "confidence": 0.88,
            "summary": "Applied to Acme",
            "is_relevant": True,
        }
    )
    client = FakeLLMClient(["not valid json {{{", valid])
    result = extract_opportunity("Applied to Acme SWE Intern", client=client)
    assert client.calls == 2
    assert result.needs_user_question is False
    assert result.attempts == 2
    assert result.opportunity is not None
    assert result.opportunity.company == "Acme"


def test_invalid_output_twice_becomes_user_question() -> None:
    client = FakeLLMClient(["bad json", "still bad json"])
    result = extract_opportunity("Some ambiguous text", client=client)
    assert client.calls == 2
    assert result.opportunity is None
    assert result.needs_user_question is True
    assert "Invalid model output" in result.error


def test_screenshot_deleted_after_extraction(tmp_path) -> None:
    img = tmp_path / "shot.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\nfakepng")
    valid = json.dumps(
        {
            "type": "job",
            "company": "BetaTech",
            "role": "Data Analyst",
            "platform": "Naukri",
            "link": "",
            "status": "Applied",
            "round": "",
            "next_step": "",
            "due_at": "",
            "confidence": 0.91,
            "summary": "Applied via Naukri",
            "is_relevant": True,
        }
    )
    client = FakeLLMClient([valid])
    result = extract_from_screenshot_file(str(img), caption="Applied!", client=client)
    assert result.opportunity is not None
    assert result.opportunity.company == "BetaTech"
    assert not os.path.exists(img)
