"""Conversation Relay TwiML for the caller leg and the gym task leg."""

from __future__ import annotations

import xml.sax.saxutils as xml_escape

TASK_HINTS = (
    "Northline Gym,press 1,press one,membership,billing,hold,cancelled,confirmation code"
)


def _attr(value: str) -> str:
    return xml_escape.escape(value, {"'": "&apos;", '"': "&quot;"})


def caller_relay_twiml(
    *,
    ws_url: str,
    greeting: str,
    provider: str,
    voice: str,
    hints: str,
) -> str:
    """Caller Conversation Relay: wait for a finished turn and reduce false barge-in."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{_attr(ws_url)}" welcomeGreeting="{_attr(greeting)}" welcomeGreetingInterruptible="speech" ttsProvider="{_attr(provider)}" voice="{_attr(voice)}" hints="{_attr(hints)}" turnDetection="true" interruptible="speech" interruptSensitivity="medium" ignoreBackchannel="true" echoPromptFiltering="true" applicationReconnect="true" events="speaker-events" />
  </Connect>
</Response>
"""


def task_relay_twiml(
    *,
    ws_url: str,
    provider: str,
    voice: str,
    user_call_sid: str,
) -> str:
    """Gym-leg Conversation Relay: hear the mock gym and send menu digits."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{_attr(ws_url)}" ttsProvider="{_attr(provider)}" voice="{_attr(voice)}" hints="{_attr(TASK_HINTS)}" interruptible="none" applicationReconnect="true">
      <Parameter name="userCallSid" value="{_attr(user_call_sid)}" />
    </ConversationRelay>
  </Connect>
</Response>
"""
