"""APScheduler background jobs for Gmail polling, Telegram polling, reminders, and digest."""

from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler

from app.bot.telegram_bot import TelegramBot
from app.config import settings
from app.db.repository import Repository
from app.services.gmail_watcher import GmailWatcher
from app.services.reminders import build_daily_digest, dispatch_due_reminders, process_followups
from app.services.whatsapp import WhatsAppNotifier


def resume_on_startup(repo: Repository, bot: Optional[TelegramBot]) -> None:
    """On restart, re-notify owner of open pending questions and dispatch due unsent reminders."""
    if bot is None or not bot.owner_chat_id:
        return
    open_qs = repo.get_open_pending_questions()
    if open_qs:
        bot.notify_owner(
            f"ApplyPilot restarted. You have {len(open_qs)} pending confirmation(s):\n"
            + open_qs[-1].question
        )
    dispatch_due_reminders(repo, bot.notify_owner, demo_mode=settings.demo_mode)


def create_scheduler(
    repo: Repository,
    bot: Optional[TelegramBot] = None,
    gmail_watcher: Optional[GmailWatcher] = None,
    whatsapp: Optional[WhatsAppNotifier] = None,
) -> BackgroundScheduler:
    """Create and configure the background APScheduler instance."""
    scheduler = BackgroundScheduler()

    if bot is not None and bot.token:
        scheduler.add_job(bot.poll_once, "interval", seconds=5, id="telegram_poll", max_instances=1)

    if gmail_watcher is not None and gmail_watcher.gmail_client is not None:
        scheduler.add_job(
            gmail_watcher.poll_and_process, "interval", minutes=5, id="gmail_poll", max_instances=1
        )

    def _reminder_tick() -> None:
        def _notify(msg: str) -> None:
            if bot:
                bot.notify_owner(msg)
            if whatsapp and whatsapp.is_configured:
                whatsapp.send_reminder(msg)

        dispatch_due_reminders(repo, _notify, demo_mode=settings.demo_mode)
        for msg in process_followups(repo, demo_mode=settings.demo_mode):
            _notify(msg)

    scheduler.add_job(_reminder_tick, "interval", minutes=1, id="reminders_tick", max_instances=1)

    digest_time = repo.get_preference("digest_time", "09:00")
    hour, minute = (int(x) for x in digest_time.split(":"))

    def _daily_digest() -> None:
        if bot is not None:
            bot.notify_owner(build_daily_digest(repo, demo_mode=settings.demo_mode))

    scheduler.add_job(
        _daily_digest, "cron", hour=hour, minute=minute, id="daily_digest", max_instances=1
    )

    return scheduler
