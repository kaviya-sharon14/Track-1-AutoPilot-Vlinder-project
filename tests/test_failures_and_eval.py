"""Phase 9 tests: retry backoff, restart recovery, and synthetic evaluation suite."""

from app.bot.telegram_bot import TelegramBot
from app.db.database import init_db
from app.db.repository import Repository
from app.models.schemas import OpportunityCreate, OpportunityType
from app.scheduler.jobs import resume_on_startup
from app.services.retry import RetryExhaustedError, retry_with_backoff
from eval.run_eval import run_evaluation


def test_retry_with_backoff_succeeds_and_exhausts() -> None:
    attempts = {"n": 0}

    def flaky() -> str:
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise ConnectionError("temporary error")
        return "ok"

    assert retry_with_backoff(flaky, max_attempts=3, base_delay=0.0, sleep_fn=lambda _: None) == "ok"

    def always_fail() -> str:
        raise RuntimeError("down")

    try:
        retry_with_backoff(always_fail, max_attempts=3, base_delay=0.0, sleep_fn=lambda _: None)
        assert False, "Expected RetryExhaustedError"
    except RetryExhaustedError:
        pass


def test_restart_resumes_pending_questions_and_reminders(tmp_path) -> None:
    db_file = str(tmp_path / "restart.db")
    init_db(db_file)
    repo = Repository(db_file)

    opp = repo.create_opportunity(
        OpportunityCreate(type=OpportunityType.JOB, company="RestartCo", role="SWE")
    )
    repo.add_pending_question('{"kind":"new_capture"}', "Confirm RestartCo?")
    repo.add_reminder(opp.id, "2020-01-01T00:00:00+00:00", "deadline_48h")

    sent: list[str] = []
    bot = TelegramBot(repo=repo, token="fake", owner_chat_id="123")
    bot.notify_owner = lambda msg: (sent.append(msg) or True)  # type: ignore[method-assign]

    resume_on_startup(repo, bot)
    assert len(sent) == 2
    assert "pending confirmation" in sent[0].lower()
    assert "RestartCo" in sent[1]


def test_evaluation_suite_generates_report(tmp_path) -> None:
    report_file = tmp_path / "eval_report.md"
    metrics = run_evaluation(
        samples_path="eval/synthetic_samples.json",
        report_path=str(report_file),
    )
    assert metrics["total"] >= 30
    assert metrics["field_accuracy"] == 100.0
    assert metrics["match_rate"] == 100.0
    assert metrics["blocked_attacks"] == 100.0
    assert metrics["policy_accuracy"] == 100.0
    assert report_file.exists()
