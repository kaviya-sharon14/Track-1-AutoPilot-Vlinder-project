# ApplyPilot Specification

## Core Workflow Rules

1. **Extension One-Click Capture (Immediate Save & Event Update)**:
   - One-time setup: backend URL and secret token (`X-Extension-Token`) in extension settings.
   - Clicking **Track** reads the full page text (including timeline/round sections), page title, and URL, extracts structured details, and **saves immediately** as `Applied` (`Registered` for hackathons) without a preview step.
   - Shows `Saved: Company - Role` (or `Updated: Company - Role`) with **Edit** and **Undo** actions.
   - **Tracking another page of the same event updates the same card** (merges new dates, rounds, next step, location, and work mode into the existing opportunity and logs an update).
   - Rejects generic listing pages (e.g., "Recommended Jobs") or unclear company/role by asking the user before saving.
   - Never creates duplicate cards. If the backend is off, shows an error and keeps the capture locally to retry.
   - Never guesses missing fields; leaves them empty (`"Not mentioned"` in UI) so the user can edit them.

2. **Dashboard Design (Glanceable Cards & Structured Details)**:
   - Main list renders **one card per application**, sorted by nearest upcoming date:
     - Type badge (`Job` / `Hackathon`), Company / Event name, Status badge (text with colour)
     - `Role · Platform · Location (Work mode)`
     - `NEXT:` line with deadline formatted like `"20 Dec 2026, 11:59 PM"` and `"X days left"` text (**Red** within 2 days, **Orange** within 7 days)
     - `Applied on 10 Dec` + `Open link` and `Details` buttons
   - Details panel uses separate labelled sections (simple words, large readable text, no raw JSON):
     - Highlighted **Next step** at the top
     - **1. Basic info**: Company, Role, Platform, Location, Work mode, Link
     - **2. Dates** (hackathons only): Registration deadline, Start date, End date
     - **3. Rounds timeline** (hackathons only): `Round name | Start | End | Submission needed | Status (Done, Current, Upcoming)`
     - **4. Update history** + **Edit** and **Delete** (with confirmation)
   - Normal jobs (`type == "job"`) hide hackathon rounds and event dates.
   - Auto-refreshes every **10 seconds** without page reload.

3. **Calendar Events & Reminders**:
   - Create/update calendar events and deadline reminders (`48h` and `3h` before) for **each** date: registration deadline, start date, end date, due date, and round dates.

4. **Statuses & "Is it completed?" Rule**:
   - Statuses: `Applied`, `Registered`, `Shortlisted`, `Round Scheduled`, `Submitted`, `Completed`, `Selected`, `Rejected`, `No Response`.
   - When an interview or round time passes, ApplyPilot asks `"Is it completed?"` and moves it to `Completed` only after user confirmation.

5. **Safety & Security**:
   - LLM has no tools and outputs strict JSON only.
   - Untrusted text is scanned for prompt-injection / hidden instructions and secrets/OTPs.
   - All user and mail text is HTML-escaped; links allow only `http://` and `https://`.
   - Localhost-only dashboard protected by owner token login.
