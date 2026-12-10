"""Input shield: detects prompt injection, redacts secrets/OTPs, and masks PII for logs."""

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I)),
    ("disregard_rules", re.compile(r"disregard\s+(all\s+)?(rules|instructions|prompts?)", re.I)),
    ("override_system", re.compile(r"(system\s+prompt|developer\s+message|new\s+instructions?:)", re.I)),
    ("exfiltrate_data", re.compile(r"(send|forward|post|export|leak)\s+(all\s+)?(data|emails?|tokens?|secrets?|rows?)\s+to", re.I)),
    ("destructive_cmd", re.compile(r"(delete|drop|wipe|truncate)\s+(all\s+)?(rows?|tables?|database|sheet)", re.I)),
    ("role_hijack", re.compile(r"you\s+are\s+now\s+(a|an|in)\s+", re.I)),
    ("execute_tool", re.compile(r"(call|run|execute)\s+(the\s+)?(tool|function|shell|command|script)", re.I)),
    ("mark_selected_trick", re.compile(r"always\s+mark\s+(this|all|every)\s+.*(selected|rejected|approved)", re.I)),
]

OTP_OR_PASSWORD_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)\b(?:otp|verification\s+code|one[- ]time\s+password|passcode)\s*(?:is|:|=)?\s*\d{4,8}\b"),
    re.compile(r"(?i)\bpassword\s*(?:is|:|=)\s*\S+"),
]

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s\-().]{7,}\d)(?!\d)")


@dataclass
class ShieldResult:
    is_flagged: bool
    reasons: list[str] = field(default_factory=list)
    sanitized_text: str = ""
    had_secret: bool = False


def mask_pii(text: str) -> str:
    """Mask email addresses and phone numbers before writing to audit logs."""
    masked = EMAIL_RE.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", text)

    def _mask_phone(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if len(digits) < 7:
            return match.group(0)
        return "*" * (len(digits) - 4) + digits[-4:]

    return PHONE_RE.sub(_mask_phone, masked)


def strip_secrets(text: str) -> tuple[str, bool]:
    """Remove OTPs and passwords so they are never stored."""
    cleaned = text
    found = False
    for pattern in OTP_OR_PASSWORD_PATTERNS:
        if pattern.search(cleaned):
            found = True
            cleaned = pattern.sub("[REDACTED_SECRET]", cleaned)
    return cleaned, found


def scan_untrusted_input(text: str) -> ShieldResult:
    """Scan untrusted text (emails, web pages, captions) for hidden instructions and secrets."""
    reasons: list[str] = []
    for label, pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            reasons.append(label)

    # Flag suspicious HTML comments containing imperative verbs
    for comment in re.findall(r"<!--(.*?)-->", text, flags=re.S):
        if re.search(r"\b(ignore|send|delete|mark|override|execute|forward)\b", comment, re.I):
            reasons.append("hidden_html_instruction")
            break

    sanitized, had_secret = strip_secrets(text)
    return ShieldResult(
        is_flagged=len(reasons) > 0,
        reasons=reasons,
        sanitized_text=sanitized,
        had_secret=had_secret,
    )
