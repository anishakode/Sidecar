"""Conversation Relay TwiML for the caller leg, the company task leg, and Sam."""

from __future__ import annotations

import xml.sax.saxutils as xml_escape

TASK_HINTS = (
    "Northline Gym,press,membership and billing,cancel your membership,class booking,"
    "keep your place,queue,star,member services,date of birth,offer,half price,"
    "cancelled,reference,anything else"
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
    hints: str = TASK_HINTS,
) -> str:
    """Company-leg Conversation Relay: hear the company, press keys, and talk to its staff."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="{_attr(ws_url)}" ttsProvider="{_attr(provider)}" voice="{_attr(voice)}" hints="{_attr(hints or TASK_HINTS)}" interruptible="none" reportInputDuringAgentSpeech="speech" partialPrompts="true" applicationReconnect="true">
      <Parameter name="userCallSid" value="{_attr(user_call_sid)}" />
    </ConversationRelay>
  </Connect>
</Response>
"""


def rep_relay_connect(
    *,
    ws_url: str,
    greeting: str,
    provider: str,
    voice: str,
    hints: str,
) -> str:
    """The <Connect> block that puts Sam, the scripted representative, on the gym line."""
    return (
        "  <Connect>\n"
        f'    <ConversationRelay url="{_attr(ws_url)}" welcomeGreeting="{_attr(greeting)}" '
        f'welcomeGreetingInterruptible="none" ttsProvider="{_attr(provider)}" voice="{_attr(voice)}" '
        f'hints="{_attr(hints)}" interruptible="none" reportInputDuringAgentSpeech="speech" partialPrompts="true" />\n'
        "  </Connect>"
    )
