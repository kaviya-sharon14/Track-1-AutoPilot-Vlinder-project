"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8000"))
    demo_mode: bool = os.getenv("DEMO_MODE", "false").lower() == "true"

    database_path: str = os.getenv("DATABASE_PATH", "data/applypilot.db")

    llm_provider: str = os.getenv("LLM_PROVIDER", "gemini")
    llm_model: str = os.getenv("LLM_MODEL", "gemini-2.5-flash")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")

    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_owner_chat_id: str = os.getenv("TELEGRAM_OWNER_CHAT_ID", "")

    extension_secret_token: str = os.getenv("EXTENSION_SECRET_TOKEN", "")

    google_credentials_path: str = os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json")
    google_token_path: str = os.getenv("GOOGLE_TOKEN_PATH", "token.json")
    google_sheet_id: str = os.getenv("GOOGLE_SHEET_ID", "")
    google_calendar_id: str = os.getenv("GOOGLE_CALENDAR_ID", "primary")

    whatsapp_access_token: str = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
    whatsapp_phone_number_id: str = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
    whatsapp_recipient_number: str = os.getenv("WHATSAPP_RECIPIENT_NUMBER", "")
    whatsapp_template_name: str = os.getenv("WHATSAPP_TEMPLATE_NAME", "applypilot_reminder")
    whatsapp_use_template: bool = os.getenv("WHATSAPP_USE_TEMPLATE", "true").lower() == "true"


settings = Settings()
