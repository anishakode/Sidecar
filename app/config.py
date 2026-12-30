"""Environment configuration for Sidecar."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import quote

from dotenv import load_dotenv

load_dotenv()


def _clean_host(raw: str | None) -> str:
    if not raw:
        return ""
    host = raw.strip()
    for prefix in ("https://", "http://", "wss://", "ws://"):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    return host.rstrip("/")


def _clean_number(raw: str | None) -> str:
    return (raw or "").strip()


@dataclass(frozen=True)
class Settings:
    google_api_key: str
    public_host: str
    port: int
    gemini_model: str
    gemini_fallback_model: str
    tts_provider: str
    tts_voice: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_from_number: str
    mock_ivr_number: str
    validate_signatures: bool
    agent_model: str = "gemini-3.1-flash-lite"
    agent_use_gemini: bool = True
    rep_tts_voice: str = "en-US-Journey-F"
    shuffle_menus: bool = True
    sms_receipts: bool = True
    sms_from: str = "Sidecar"
    mock_pharmacy_number: str = ""
    dashboard_token: str = ""
    caller_time_limit: int = 0
    max_active_calls: int = 0
    max_daily_calls: int = 0

    @property
    def call_limits_on(self) -> bool:
        return bool(self.caller_time_limit or self.max_active_calls or self.max_daily_calls)

    def company_number(self, goal_id: str) -> str:
        return self.mock_pharmacy_number if goal_id == "pharmacy" else self.mock_ivr_number

    @property
    def rep_ws_url(self) -> str:
        return f"wss://{self.public_host}/ws/rep"

    @property
    def ws_url(self) -> str:
        return f"wss://{self.public_host}/ws"

    @property
    def task_ws_url(self) -> str:
        return f"wss://{self.public_host}/ws/task"

    @property
    def https_base(self) -> str:
        return f"https://{self.public_host}"

    @property
    def task_calling_configured(self) -> bool:
        return bool(
            self.public_host
            and self.twilio_account_sid
            and self.twilio_auth_token
            and self.twilio_from_number
            and self.mock_ivr_number
        )

    def task_twiml_url(self, user_call_sid: str) -> str:
        return (
            f"{self.https_base}/twiml/task"
            f"?userCallSid={quote(user_call_sid)}"
        )

    @property
    def call_status_url(self) -> str:
        return f"{self.https_base}/call-status"

    def require_runtime(self) -> None:
        missing = []
        if not self.google_api_key:
            missing.append("GOOGLE_API_KEY")
        if not self.public_host:
            missing.append("PUBLIC_HOST")
        if self.validate_signatures and not self.twilio_auth_token:
            missing.append("TWILIO_AUTH_TOKEN")
        if missing:
            raise RuntimeError(
                "Missing required env vars: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill them in."
            )


def load_settings() -> Settings:
    return Settings(
        google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
        public_host=_clean_host(os.getenv("PUBLIC_HOST") or os.getenv("NGROK_URL") or _fly_host()),
        port=int(os.getenv("PORT", "8080")),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite",
        gemini_fallback_model=os.getenv(
            "GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite"
        ).strip()
        or "gemini-3.1-flash-lite",
        tts_provider=os.getenv("TTS_PROVIDER", "Google").strip() or "Google",
        tts_voice=os.getenv("TTS_VOICE", "en-US-Journey-D").strip() or "en-US-Journey-D",
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID", "").strip(),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", "").strip(),
        twilio_from_number=_clean_number(os.getenv("TWILIO_FROM_NUMBER")),
        mock_ivr_number=_clean_number(os.getenv("MOCK_IVR_NUMBER")),
        validate_signatures=_env_flag("TWILIO_VALIDATE_SIGNATURES", True),
        agent_model=(
            os.getenv("AGENT_MODEL", "").strip()
            or os.getenv("GEMINI_FALLBACK_MODEL", "").strip()
            or "gemini-3.1-flash-lite"
        ),
        agent_use_gemini=_env_flag("AGENT_USE_GEMINI", True),
        rep_tts_voice=os.getenv("REP_TTS_VOICE", "en-US-Journey-F").strip() or "en-US-Journey-F",
        shuffle_menus=_env_flag("GYM_SHUFFLE_MENUS", True),
        sms_receipts=_env_flag("SMS_RECEIPTS", True),
        sms_from=os.getenv("SMS_FROM", "Sidecar").strip() or "Sidecar",
        mock_pharmacy_number=_clean_number(os.getenv("MOCK_PHARMACY_NUMBER")),
        dashboard_token=os.getenv("DASHBOARD_TOKEN", "").strip(),
        caller_time_limit=_env_limit("CALLER_TIME_LIMIT_SECONDS"),
        max_active_calls=_env_limit("MAX_ACTIVE_CALLS"),
        max_daily_calls=_env_limit("MAX_DAILY_CALLS"),
    )


def _fly_host() -> str:
    name = os.getenv("FLY_APP_NAME", "").strip()
    return f"{name}.fly.dev" if name else ""


def _env_limit(name: str) -> int:
    """A positive whole number, or 0 when the limit is off."""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return 0
    value = int(raw)
    if value < 0:
        raise ValueError(f"{name} cannot be negative")
    return value


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}
