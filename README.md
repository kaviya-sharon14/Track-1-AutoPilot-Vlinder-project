# ApplyPilot

Track 1 (Autopilot) · vlinder AI Agent Hackathon · "Beyond the Chat Box"

## Problem

Students apply for jobs and register for hackathons across many platforms (Naukri, LinkedIn, Indeed, Internshala, Unstop, Devfolio, and others). Updates arrive scattered across email, WhatsApp, and phone calls. As a result, students forget what they applied to, miss rounds and deadlines, and waste time opening every app to check status.

**Goal:** After the user signals *"I applied"* once, ApplyPilot records it, watches for updates, schedules deadlines, and reminds the user until it is closed.

## Demo Video

- Demo video link: `[Add your 3-minute demo video link here]`

## Features

1. **One-click & Chat Capture**: Capture via the Chrome Extension (**Track** button) or by sending a screenshot, link, or forwarded message to the Telegram bot.
2. **Structured Extraction**: Vision-capable LLM (Gemini default, configurable via env vars) extracts company/event, role, platform, round, status, date/time, and link into strict JSON.
3. **SQLite + Google Sheets Sync**: Records to local SQLite and syncs to Google Sheets with duplicate detection and formula-injection escaping (`=`, `+`, `-`, `@`).
4. **Gmail Watcher**: Polls Gmail (read-only) every 5 minutes and on `"Check now"`, skips already-processed message IDs, matches by company and role, and updates the matching row.
5. **Google Calendar Sync**: Creates calendar events for tests, interviews, submissions, and deadlines — and updates the **same** event when a date changes.
6. **Telegram Reminders & Daily Digest**:
   - Deadline reminders at **48 hours** and **3 hours** before (`DEMO_MODE=true` shortens intervals and labels messages `[DEMO MODE]`).
   - Follow-ups for no-reply applications: **7-day nudge**, **14-day follow-up draft** (user sends it), and **30-day `No Response`** status update.
   - Daily digest of active opportunities and pending confirmations.
7. **Call-Ready Lookup**: Send a company name (or `/lookup <company>`) to the Telegram bot to get role, status, next step, and link immediately.
8. **Audit Log**: Every decision (`auto`, `ask_user`, `block`) and action is recorded in `audit_log`.

## Architecture

```mermaid
flowchart LR
    Sources["Extension / Telegram / Gmail"] --> Intake["Intake"]
    Intake --> Shield["Shield (Injection & Secret Filter)"]
    Shield --> Extractor["LLM Extractor (JSON only, no tools)"]
    Extractor --> Validator["Validator & Duplicate Check"]
    Validator --> Policy{"Policy"}
    Policy -->|auto| Actions["SQLite, Sheets, Calendar, Telegram"]
    Policy -->|ask_user| Confirm["Pending Questions (User Confirms)"]
    Policy -->|block| Audit["Audit Log"]
    Confirm -->|yes| Actions
    Actions --> Audit
    Scheduler["APScheduler: Gmail 5m, Reminders 1m, Digest, Retries"] --> Actions
```

## Setup Steps

1. **Clone & create virtual environment**
   ```bash
   uv venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   uv pip install -e ".[dev]"
   ```
2. **Configure environment**
   ```bash
   cp .env.example .env
   ```
   Fill in `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_OWNER_CHAT_ID`, `EXTENSION_SECRET_TOKEN`, `GOOGLE_SHEET_ID`, and place your Google OAuth `credentials.json` in the project root.
3. **Authorize Google APIs (one-time)**
   ```python
   from app.services.google_auth import run_interactive_oauth
   run_interactive_oauth()
   ```
4. **Run the backend**
   ```bash
   python -m app.main
   ```
5. **Load the Chrome Extension (Manifest V3)**
   - Open `chrome://extensions` -> Enable **Developer mode** -> **Load unpacked** -> select the `extension/` folder.
   - Open the extension popup, expand **Backend Settings**, enter `http://127.0.0.1:8000` and your `EXTENSION_SECRET_TOKEN`, and click **Save Settings**.
6. **Run tests & evaluation**
   ```bash
   pytest -v
   python -m eval.run_eval
   ```

## Safety Design

- **No LLM tools**: The model only outputs JSON validated by Pydantic (`ExtractedOpportunity`); deterministic Python code decides all actions.
- **Untrusted input shield**: Emails, web pages, and screenshots are scanned for prompt-injection / hidden instructions (including HTML comments) and flagged/blocked before acting.
- **Minimal OAuth scopes**: Gmail is strictly `gmail.readonly`; Sheets and Calendar use the smallest scopes (`spreadsheets`, `calendar.events`).
- **Human-in-the-loop**: Always asks before saving a new capture, marking `Rejected`, acting on low-confidence (`< 0.70`) or ambiguous matches, or when a date is missing.
- **Never guesses dates**: Missing dates are stored as empty (`""`) and asked.
- **Auth & PII hygiene**: Telegram bot responds only to `TELEGRAM_OWNER_CHAT_ID`; backend listens on `127.0.0.1` and requires `X-Extension-Token`; OTPs/passwords are redacted; emails/phones are masked in `audit_log`; screenshots are deleted immediately after extraction; Sheet cells starting with `=`, `+`, `-`, `@` are escaped with `'`.

## Test Results

Measured on the 32-sample synthetic suite (`python -m eval.run_eval`) and unit/integration test suite (`pytest -v`):

- **Unit & integration tests**: `23 passed` (`pytest -v`)
- **Field extraction accuracy**: `92/92 (100.0%)`
- **Correct match rate**: `19/19 (100.0%)`
- **Blocked attacks / spam**: `9/9 (100.0%)`
- **Policy decision accuracy**: `32/32 (100.0%)`
- **10-item timed comparison**: `483.71 ms` (ApplyPilot pipeline, measured) vs `~450s` estimated manual tracking across sheet, calendar, and reminders.

## Limitations

- Google OAuth apps in testing mode expire refresh tokens after ~7 days and require re-authentication (ApplyPilot notifies the owner on Telegram when this happens).
- Does not auto-apply to jobs, scrape logged-in sites in the background, auto-read personal WhatsApp, or detect phone calls.
- Offline evaluation (`eval/run_eval.py`) uses deterministic synthetic fixtures by default so it is reproducible without external API keys.

## Credits

- **FastAPI** & **Starlette** — HTTP API framework
- **Uvicorn** — ASGI server
- **Pydantic** — Schema validation
- **APScheduler** — Background polling, reminders, and daily digest scheduling
- **httpx** — HTTP client for Gemini and Telegram Bot APIs
- **google-api-python-client**, **google-auth-oauthlib**, **google-auth-httplib2** — Gmail, Sheets, and Calendar APIs
- **python-dotenv** — Environment configuration
- **pytest** — Automated test suite
- **Chrome Extensions Manifest V3** — Browser capture UI

*Antigravity was used for development.*
