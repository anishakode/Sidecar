"""Twilio webhook and Conversation Relay signature checks."""

from __future__ import annotations

import logging

from fastapi import Request, WebSocket
from twilio.request_validator import RequestValidator

from app.config import Settings

logger = logging.getLogger("sidecar.security")


def signatures_enabled(settings: Settings) -> bool:
    return bool(settings.validate_signatures and settings.twilio_auth_token)


def raw_query(scope_query: bytes | str | None) -> str:
    if not scope_query:
        return ""
    if isinstance(scope_query, bytes):
        return scope_query.decode("latin-1")
    return str(scope_query)


def public_http_url(settings: Settings, path: str, query: str = "") -> str:
    url = f"https://{settings.public_host}{path}"
    if query:
        return f"{url}?{query}"
    return url


def public_ws_url(settings: Settings, path: str, query: str = "") -> str:
    url = f"wss://{settings.public_host}{path}"
    if query:
        return f"{url}?{query}"
    return url


def _validator(settings: Settings) -> RequestValidator:
    return RequestValidator(settings.twilio_auth_token)


def validate_signed_url(
    settings: Settings,
    *,
    url: str,
    params: dict[str, str],
    signature: str,
) -> bool:
    if not signatures_enabled(settings):
        return True
    if not signature or not settings.public_host:
        return False
    return bool(_validator(settings).validate(url, params, signature))


def validate_http_request(
    settings: Settings,
    *,
    url: str,
    params: dict[str, str],
    signature: str,
) -> bool:
    return validate_signed_url(
        settings,
        url=url,
        params=params,
        signature=signature,
    )


async def http_request_allowed(settings: Settings, request: Request) -> bool:
    if not signatures_enabled(settings):
        return True
    signature = request.headers.get("X-Twilio-Signature", "")
    query = raw_query(request.scope.get("query_string"))
    url = public_http_url(settings, request.url.path, query)
    params: dict[str, str] = {}
    if request.method == "POST":
        form = await request.form()
        params = {str(key): str(value) for key, value in form.items()}
        account_sid = params.get("AccountSid", "")
        if (
            account_sid
            and settings.twilio_account_sid
            and account_sid != settings.twilio_account_sid
        ):
            logger.warning(
                "rejected Twilio webhook with a mismatched account path=%s",
                request.url.path,
            )
            return False
    allowed = validate_http_request(
        settings,
        url=url,
        params=params,
        signature=signature,
    )
    if not allowed:
        logger.warning(
            "rejected unsigned or invalid Twilio webhook path=%s",
            request.url.path,
        )
    return allowed


def websocket_allowed(settings: Settings, websocket: WebSocket) -> bool:
    if not signatures_enabled(settings):
        return True
    signature = websocket.headers.get("x-twilio-signature", "")
    if not signature:
        logger.warning("rejected websocket handshake with no Twilio signature")
        return False
    path = websocket.url.path
    query = raw_query(websocket.scope.get("query_string"))
    validator = _validator(settings)
    candidates = [
        public_http_url(settings, path, query),
        public_ws_url(settings, path, query),
    ]
    for url in candidates:
        if validator.validate(url, {}, signature):
            return True
    logger.warning(
        "rejected websocket handshake with invalid Twilio signature path=%s",
        path,
    )
    return False
