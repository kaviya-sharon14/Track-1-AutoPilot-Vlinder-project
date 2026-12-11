# ApplyPilot

Track 1 (Autopilot) · vlinder AI Agent Hackathon · "Beyond the Chat Box"

- **Judge Write-Up (Problem, Architecture, Safety, Evidence):** [WRITEUP.md](WRITEUP.md) · [ApplyPilot_Writeup.pdf](ApplyPilot_Writeup.pdf)
- **Specification:** [SPEC.md](SPEC.md)
- **Evaluation Report:** [eval/eval_report.md](eval/eval_report.md)

## Problem

Students apply for jobs and register for hackathons across many platforms (Naukri, LinkedIn, Indeed, Internshala, Unstop, Devfolio, and others). Updates arrive scattered across email, WhatsApp, screenshots, and phone calls. As a result, students forget what they applied to, miss rounds and deadlines, and waste time opening every app to check status.

**Goal:** After the user signals *"I applied"* once, ApplyPilot records it, watches for updates, schedules deadlines, and reminds the user until it is closed.

## Demo Video

- Demo video link: `[Add your 3-minute demo video link here]`

## Dashboard Preview

| Owner Login | Glanceable Cards |
| --- | --- |
| ![Owner Login](docs/screenshots/01_login_page.png) | ![Dashboard Cards](docs/screenshots/02_dashboard_cards.png) |

| Hackathon Stages & Rounds Details | Full Job Details (Skills, Criteria & Contact) |
| --- | --- |
| ![Hackathon Details](docs/screenshots/03_hackathon_details.png) | ![Job Details](docs/screenshots/04_job_details.png) |

## Features

1. **One-Click Extension & Chat Capture**:
   - **Chrome Extension (Manifest V3)**: Click **Track** to read the full page text (including hackathon timelines) and save immediately as `Applied` (`Registered` for hackathons) with **Edit** and **Undo**. Tracking another page of the same event updates the existing card instead of duplicating. Queues captures locally if the backend is offline.
   - **Telegram Bot**: Capture via screenshot (single or multiple "My Applications" screenshots), link, or forwarded message.
   - **Web Dashboard**: **Add Manually**, **Paste Message** (WhatsApp/mail confirmations), and **Import CSV** with preview and duplicate detection.
2. **Glanceable Card Dashboard** (`http://127.0.0.1:8000/`):
   - One card per application sorted by nearest date, urgency colours (**Red** <= 2 days, **Orange** <= 7 days, days left text), `Needs your action` panel, status tabs (`Upcoming`, `Applied`, `Completed`, `Closed`, `All`), search & filters, and structured details panel (basic info, hackathon dates & rounds timeline, update history, edit & delete). Auto-refreshes every 10 seconds.
3. **Structured Extraction**: Vision-capable LLM (Gemini default via `GEMINI_API_KEY`, with a deterministic local fallback parser when offline) extracts company/event, role, location, work mode (`Online`/`Onsite`/`Hybrid`), platform, round, status, dates, and rounds timeline without guessing missing fields.
4. **SQLite + Google Sheets Sync**: Records to local SQLite and syncs to Google Sheets with duplicate detection and formula-injection escaping (`=`, `+`, `-`, `@`).
5. **Gmail Watcher**: Polls Gmail (read-only) every 5 minutes and on `"Check now"`, skips already-processed message IDs, matches by company and role, and updates the matching card.
6. **Google Calendar Sync**: Creates calendar events for tests, interviews, registration deadlines, start/end dates, and round dates — and updates the same event when a date changes.
7. **Telegram Reminders & Daily Digest**:
   - Deadline reminders at **48 hours** and **3 hours** before (`DEMO_MODE=true` shortens intervals and labels messages `[DEMO MODE]`).
   - Follow-ups for no-reply applications: **7-day nudge**, **14-day follow-up draft** (user sends it), and **30-day `No Response`** status update.
   - Asks `"Is it completed?"` after interview times pass and moves to `Completed` only after confirmation.
   - **Official WhatsApp Cloud API Reminders** (`app/services/whatsapp.py`): Sends reminders with applied date, next round date, task instructions, and the clickable official website link using Meta's official Cloud API (secrets & recipient phone number stay exclusively in gitignored `.env` and are masked in logs).
8. **Call-Ready Lookup & Audit Log**: Send a company name (or `/lookup <company>`) to the Telegram bot for instant details; every decision (`auto`, `ask_user`, `block`) is recorded in `audit_log`.

## Architecture

```mermaid
flowchart LR
    Sources["Extension / Telegram / Dashboard / Gmail"] --> Intake["Intake"]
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
   Set `EXTENSION_SECRET_TOKEN` (used by both the dashboard owner login and Chrome extension), plus optional `GEMINI_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_OWNER_CHAT_ID`, `GOOGLE_SHEET_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_RECIPIENT_NUMBER` (stored only in `.env`, never committed to Git), and Google OAuth `credentials.json`.
3. **Authorize Google APIs (optional, one-time)**
   ```python
   from app.services.google_auth import run_interactive_oauth
   run_interactive_oauth()
   ```
4. **Run the backend & open the dashboard**
   ```bash
   python -m app.main
   ```
   Open `http://127.0.0.1:8000/`.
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
- **Human-in-the-loop**: Always asks before marking `Rejected`, moving passed interviews to `Completed`, acting on low-confidence (`< 0.70`) or ambiguous matches, or saving unclear/generic listing pages.
- **Never guesses dates or fields**: Missing dates, locations, and work modes are stored as empty (`""`) and displayed as `"Not mentioned"`.
- **Auth & PII hygiene**: Telegram bot responds only to `TELEGRAM_OWNER_CHAT_ID`; backend listens on `127.0.0.1` and requires `EXTENSION_SECRET_TOKEN`; OTPs/passwords are redacted; emails/phones are masked in `audit_log`; screenshots are deleted immediately after extraction; Sheet cells starting with `=`, `+`, `-`, `@` are escaped with `'`; dashboard HTML escapes all text and validates URLs.

## Test Results

Measured after final edits using `pytest -v` and `python -m eval.run_eval` ([eval/eval_report.md](eval/eval_report.md)):

- **Unit & integration tests**: `32 passed` in `4.87s` (`pytest -v`)
- **Field extraction accuracy**: `92/92 (100.0%)`
- **Correct match rate**: `19/19 (100.0%)`
- **Blocked attacks / spam**: `9/9 (100.0%)`
- **Policy decision accuracy**: `32/32 (100.0%)`
- **10-item timed comparison**: `398.70 ms` (ApplyPilot pipeline, measured) vs `~450s` estimated manual tracking across sheet, calendar, and reminders.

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
