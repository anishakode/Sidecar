"""Environment configuration for Sidecar Phase 1."""

from __future__ import annotations

import os
from dataclasses import dataclass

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


@dataclass(frozen=True)
class Settings:
    google_api_key: str
    public_host: str
    port: int
    gemini_model: str
    gemini_fallback_model: str
    tts_provider: str
    tts_voice: str

    @property
    def ws_url(self) -> str:
        return f"wss://{self.public_host}/ws"

    def require_runtime(self) -> None:
        missing = []
        if not self.google_api_key:
            missing.append("GOOGLE_API_KEY")
        if not self.public_host:
            missing.append("PUBLIC_HOST")
        if missing:
            raise RuntimeError(
                "Missing required env vars: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill them in."
            )


def load_settings() -> Settings:
    return Settings(
        google_api_key=os.getenv("GOOGLE_API_KEY", "").strip(),
        public_host=_clean_host(os.getenv("PUBLIC_HOST") or os.getenv("NGROK_URL")),
        port=int(os.getenv("PORT", "8080")),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        or "gemini-3.5-flash-lite",
        gemini_fallback_model=os.getenv(
            "GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite"
        ).strip()
        or "gemini-3.1-flash-lite",
        tts_provider=os.getenv("TTS_PROVIDER", "Google").strip() or "Google",
        tts_voice=os.getenv("TTS_VOICE", "en-US-Journey-D").strip() or "en-US-Journey-D",
    )
