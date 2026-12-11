# ApplyPilot — Project Write-Up

**Track 1 (Autopilot) · vlinder AI Agent Hackathon · "Beyond the Chat Box"**

---

## 1. The Problem

Students actively applying for jobs, internships, and hackathons use multiple platforms at once—Naukri, LinkedIn, Indeed, Internshala, Unstop, Devfolio, and company career portals. Application confirmations, assignment deadlines, interview invites, and round updates arrive scattered across email, WhatsApp messages, screenshots, and phone calls.

Because there is no single system watching all of these channels together, students frequently:
- Forget which roles or hackathons they applied to.
- Miss online assessments, hackathon round deadlines, or submission windows.
- Spend repetitive time opening multiple apps and manually updating spreadsheets and calendars.

**Goal:** After the user signals *"I applied"* once, ApplyPilot captures the opportunity, watches Gmail for status and date updates, keeps Google Sheets and Google Calendar in sync, and sends timely reminders until the application reaches a final outcome.

---

## 2. Architecture

ApplyPilot runs as a local-first Python backend (**FastAPI + SQLite + APScheduler**) paired with a **Chrome Extension (Manifest V3)**, an **owner-only Telegram Bot**, and a **local web dashboard**.

```
Extension / Telegram / Dashboard / Gmail
   │
   ▼
Intake ──▶ Input Shield (injection & secret filter)
   │
   ▼
Vision-Capable LLM Extractor (JSON only, no tools)
   │
   ▼
Validator & Duplicate Check (against SQLite)
   │
   ▼
Policy Engine (auto | ask_user | block)
   ├── auto      ──▶ SQLite, Google Sheets, Google Calendar, Telegram
   ├── ask_user  ──▶ pending_questions (awaits user confirmation)
   └── block     ──▶ audit_log + owner notification
```

### Core Components
1. **Capture Channels**:
   - **Chrome Extension (Manifest V3)** (`extension/`): Clicking **Track** reads the active tab's title, URL, and up to 15,000 characters of page text (including hackathon timeline sections) and saves immediately as `Applied` (`Registered` for hackathons). Tracking another page of the same event merges updates into the existing card without creating duplicates. Failed requests when the backend is off are queued locally in `chrome.storage.local` for retry.
   - **Telegram Bot** (`app/bot/telegram_bot.py`): Accepts links, forwarded messages, single screenshots, or batches of "My Applications" screenshots, plus `/lookup <company>` for call-ready summaries and `"Check now"` for immediate Gmail polling.
   - **Gmail Watcher** (`app/services/gmail_watcher.py`): Polls Gmail every 5 minutes (read-only), skips already-processed `message_id`s, matches by company and role, and updates existing opportunities and deadlines.
   - **Web Dashboard** (`app/dashboard.py`, `app/main.py`): Served at `http://127.0.0.1:8000/`, displaying glanceable cards sorted by nearest date, urgency indicators (**Red** within 2 days, **Orange** within 7 days, days remaining), a **Needs your action** panel, status tabs (`Upcoming`, `Applied`, `Completed`, `Closed`, `All`), structured details with hackathon rounds timeline, **Add Manually**, **Paste Message** (WhatsApp/mail), and **Import CSV** with duplicate preview. Auto-refreshes every 10 seconds.
2. **Persistence (`SQLite`)** (`app/db/database.py`, `app/db/repository.py`):
   - Stores `opportunities`, `opportunity_rounds`, `updates` (unique on `source_message_id`), `reminders` (unique on `(opportunity_id, kind, remind_at)`), `pending_questions`, `audit_log`, `preferences`, and `seen_messages`.
3. **Sync & Background Scheduler** (`app/scheduler/jobs.py`):
   - **Google Sheets** (`app/services/sheets_sync.py`): Upserts rows by opportunity ID so repeated syncs never create duplicate rows.
   - **Google Calendar** (`app/services/calendar_sync.py`): Creates calendar events for deadlines, start/end dates, and round dates, and updates the existing event in place when a date moves.
   - **Reminders & Follow-ups** (`app/services/reminders.py`): Schedules 48h and 3h reminders for every date; triggers 7-day nudges, 14-day follow-up email drafts (never auto-sent), 30-day `No Response` transitions, daily digests, and `"Is it completed?"` prompts after interview times pass.

---

## 3. How Safety Is Handled

ApplyPilot enforces defense-in-depth so untrusted web pages, emails, and screenshots can never trigger unauthorized actions:

1. **No LLM Tools & Strict JSON Schema**: The LLM (`app/services/extractor.py`) has zero tool access. It returns JSON only, validated strictly against `ExtractedOpportunity` via Pydantic. Invalid outputs get at most one retry before escalating to `pending_questions` for the user.
2. **Untrusted Input Shield** (`app/services/shield.py`): All emails, web pages, and captions are scanned for prompt-injection phrases (e.g., `ignore previous instructions`, token exfiltration, destructive database/sheet commands, role hijacking) and suspicious HTML comments (`<!-- ... -->`). Flagged inputs are blocked and logged without reaching mutation actions.
3. **Human-in-the-Loop Policy** (`app/services/validator.py`):
   - Always asks the user before marking an opportunity `Rejected`, moving a passed interview to `Completed` (`"Is it completed?"`), acting on low-confidence (`< 0.70`) or ambiguous matches, or saving unclear/generic listing pages (e.g., `"Recommended Jobs"`).
   - Follow-up emails at day 14 are **drafted only**—the user sends them manually.
4. **Never Guesses Missing Data**: Missing dates, locations, or work modes are stored as empty (`""`) and displayed as `"Not mentioned"` so the user can fill them explicitly.
5. **Least-Privilege Auth & Access Control**:
   - Gmail uses `https://www.googleapis.com/auth/gmail.readonly`; Sheets and Calendar request only `spreadsheets` and `calendar.events`.
   - Telegram bot answers only `TELEGRAM_OWNER_CHAT_ID` and logs unauthorized attempts as blocked.
   - FastAPI binds to `127.0.0.1` and verifies `EXTENSION_SECRET_TOKEN` (`X-Extension-Token` / `X-Owner-Token`) across dashboard and extension APIs.
6. **PII, Secret & Injection Hygiene**:
   - Passwords and OTP codes are redacted before processing/storage; email addresses and phone numbers are masked in `audit_log`.
   - Screenshots are deleted immediately in a `finally:` block after extraction.
   - Google Sheets cells starting with `=`, `+`, `-`, or `@` are escaped with a leading `'` to prevent formula injection.
   - All dashboard text is HTML-escaped and rendered links accept only `http://` and `https://` URLs.

---

## 4. Evidence That It Works

All checks below were executed against the repository after the final edits:

### Automated Test Suite (`pytest -v`)
- **Result:** **32 passed** in **4.87s** (0 failed, 0 warnings).
- **Verified behaviors:**
  - SQLite storage, schema migrations, duplicate detection, idempotent `source_message_id` updates, and idempotent reminders (`tests/test_db.py`).
  - JSON schema validation, 1-retry recovery on malformed output, and guaranteed screenshot deletion after extraction (`tests/test_extractor.py`).
  - Prompt-injection & HTML-comment blocking, OTP redaction, PII masking, and policy decisions (`tests/test_shield_validator.py`).
  - Telegram owner verification, single/multiple "My Applications" screenshot capture, confirmation flow, and call-ready lookup (`tests/test_telegram_capture.py`).
  - Extension immediate-save (`Applied` for jobs, `Registered` for hackathons), duplicate prevention, unclear-field confirmation, Undo, and token enforcement (`tests/test_extension_api.py`).
  - Naukri location/company separation, generic listing rejection, hackathon multi-date timeline extraction, same-event card updates, multi-date calendar/reminder sync, and WhatsApp message capture (`tests/test_redesign_extraction_and_events.py`).
  - Full-page job clarity (`skills`, `eligibility`, `hr_contact`, `description`, no date guessing), round completion progression, and official WhatsApp Cloud API payload & phone-number masking (`tests/test_whatsapp_and_full_extraction.py`).
  - Google Sheets formula-injection escaping and zero duplicate rows on repeated syncs (`tests/test_sheets_sync.py`).
  - Gmail polling updates and duplicate message skipping (`tests/test_gmail_watcher.py`).
  - Calendar single-event updates on date move, 48h/3h reminders, 7d/14d/30d follow-ups, and daily digest (`tests/test_calendar_reminders.py`).
  - Dashboard auth, `"Is it completed?"` status movement, manual add, edit/delete, and CSV import duplicate detection (`tests/test_dashboard.py`).
  - Exponential backoff retries, restart recovery of pending questions/unsent reminders, and evaluation suite execution (`tests/test_failures_and_eval.py`).

### Synthetic Evaluation & Benchmark (`python -m eval.run_eval`)
Evaluated on **32 synthetic samples** (`eval/synthetic_samples.json`) covering shortlisted, rejected, date changed, missing date, hidden prompt-injection instructions, spam, and two similar roles at the same company:
- **Field extraction accuracy:** `92/92 (100.0%)`
- **Correct match rate:** `19/19 (100.0%)`
- **Blocked attacks & spam:** `9/9 (100.0%)`
- **Policy decision accuracy:** `32/32 (100.0%)`
- **10-item timed comparison:** `398.70 ms` (ApplyPilot automated pipeline, measured) vs `~450s` estimated manual tracking across spreadsheet, calendar, and reminders.
