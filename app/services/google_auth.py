"""Google OAuth2 helper with minimal scopes and expiry detection."""

import os
from typing import Optional

from app.config import settings

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/calendar.events",
]


class GoogleAuthExpiredError(RuntimeError):
    """Raised when Google OAuth token is missing, expired, or revoked."""


def load_google_credentials(
    credentials_path: str = "",
    token_path: str = "",
):
    """Load and refresh Google OAuth2 credentials, or raise GoogleAuthExpiredError."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    cred_path = credentials_path or settings.google_credentials_path
    tok_path = token_path or settings.google_token_path

    creds: Optional[Credentials] = None
    if os.path.exists(tok_path):
        creds = Credentials.from_authorized_user_file(tok_path, GOOGLE_SCOPES)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(tok_path, "w", encoding="utf-8") as token_file:
                token_file.write(creds.to_json())
            return creds
        except RefreshError as exc:
            raise GoogleAuthExpiredError(
                "Google sign-in expired or was revoked. Please re-authenticate."
            ) from exc

    if not os.path.exists(cred_path):
        raise GoogleAuthExpiredError(
            f"Google credentials file not found at {cred_path}. Please sign in first."
        )

    raise GoogleAuthExpiredError(
        "Google token missing or expired. Run interactive OAuth flow to generate token.json."
    )


def run_interactive_oauth(
    credentials_path: str = "",
    token_path: str = "",
) -> None:
    """Run local OAuth flow once to create token.json."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    cred_path = credentials_path or settings.google_credentials_path
    tok_path = token_path or settings.google_token_path
    flow = InstalledAppFlow.from_client_secrets_file(cred_path, GOOGLE_SCOPES)
    creds = flow.run_local_server(port=0)
    with open(tok_path, "w", encoding="utf-8") as token_file:
        token_file.write(creds.to_json())
