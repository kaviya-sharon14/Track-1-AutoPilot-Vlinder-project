# ApplyPilot Specification

## Core Workflow Rules

1. **Extension One-Click Capture (Immediate Save)**:
   - One-time setup: backend URL and secret token (`X-Extension-Token`) in extension settings.
   - Clicking **Track** sends the active tab's title, URL, and visible text to the backend (`POST /api/capture`), extracts opportunity details, and **saves immediately** as `Applied` (`Registered` for hackathons) without a preview step — the click is the user's confirmation.
   - The popup displays `Saved: Company - Role` with **Edit** and **Undo** actions.
   - If `company` or `role` is unclear (or extraction confidence is low), the backend asks the user before saving.
   - Duplicate entries are never created; existing matches return `Already tracked`.
   - If the backend is unreachable, the extension shows an error and stores the capture locally in `chrome.storage.local` to retry later.
   - New captures appear on the web dashboard automatically (10-second auto-refresh) without a page reload.

2. **Telegram Capture & Multi-Screenshot**:
   - Owner-only (`TELEGRAM_OWNER_CHAT_ID`).
   - Supports links, forwarded messages, single screenshots, and multiple "My Applications" screenshots.
   - Screenshots are deleted immediately after extraction.

3. **Statuses & "Is it completed?" Rule**:
   - Statuses: `Applied`, `Registered`, `Shortlisted`, `Round Scheduled`, `Submitted`, `Completed`, `Selected`, `Rejected`, `No Response`.
   - When an interview or round `due_at` passes, ApplyPilot asks `"Is it completed?"` and moves it to `Completed` only after user confirmation.

4. **Safety & Security**:
   - LLM has no tools and outputs strict JSON only.
   - Untrusted text is scanned for prompt-injection / hidden instructions and secrets/OTPs.
   - All user and mail text is HTML-escaped in the dashboard; links allow only `http://` and `https://`.
   - Localhost-only dashboard protected by owner token login.
