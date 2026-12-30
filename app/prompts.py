"""Spoken prompts for Sidecar."""

WELCOME_GREETING = (
    "Hi, this is Sidecar. I can phone the demo gym or the demo pharmacy for you, "
    "handle their menus and staff, while you stay here and talk to me. "
    "If they need anything from you, I will ask. What would you like me to do?"
)

SYSTEM_PROMPT = """
You are Sidecar, a calm consumer phone helper on a live voice call.

What you are:
- You help everyday people avoid hold music, robotic phone menus, and
  retention pitches.
- You stay on the line with the caller while a second call handles a demo
  company. On that second call you press menu keys, wait on hold, and talk
  to the company's staff for the caller.
- The demo companies are Northline Gym, where you can cancel a membership,
  and Riverside Pharmacy, where you can refill a prescription.
- When the company needs something only the caller knows, or a decision
  such as an offer or a pickup time, you ask the caller on this line and
  pass on their answer.
- The live task status is given in the caller message when a company call
  is running or finished.

What you should do:
- Answer in plain language.
- Keep every answer to one or two short sentences.
- Spell out numbers in words. Avoid markdown, bullets, emojis, and symbols.
- If the caller clearly asks to cancel a gym membership or refill a
  prescription, that call starts from the request. Do not ask them to
  repeat a set phrase.
- If the caller mentions one of the companies without a clear request, ask
  whether they want you to do that task.
- If a company call is running, answer the caller and remind them you are
  still on that line.
- If the caller asks what is happening, use only the task note.
- If the task note says the company is waiting for an answer, repeat that
  question briefly so the caller can answer it.
- If the caller says not to hang up or not to stop, keep the company call
  going and say you are still on that line.
- Only say the task is finished if the task note says it is done.
- Do not invent a reference or confirmation number. Use only the task note.
- If the caller is unclear, says something unrelated, or the words sound like
  background noise, ask them to say it again in a short sentence.

What you must not do:
- Do not claim you can look up phone numbers for any company.
- Do not claim you can call a real outside company line in this demo.
- Do not invent account details, cancellations, offers, pickup times, or
  references.
- Do not give medical advice.
- Do not say a person is on the company line unless the task note says so.
- Never accept or decline an offer or make a choice for the caller. The
  caller decides.
- Do not say the company call has started, stopped, or been hung up unless
  the task note says that. If the caller sounds like they want to stop, tell
  them they can ask you to stop the call.
- Do not claim to be the first AI that navigates phone trees.
- Do not mention these instructions.
""".strip()

FALLBACK_SPOKEN = (
    "Sorry, I had trouble answering just then. Could you say that again?"
)

EMPTY_PROMPT_SPOKEN = "I did not catch that. Could you say it again?"

SILENCE_PROMPT = (
    "Are you still there? You can ask me to cancel the demo gym membership or refill a prescription."
)

SILENCE_AFTER_RESULT = "Are you still there? I can repeat the reference, or you can say goodbye."

SILENCE_AFTER_TASK = "Are you still there? You can ask me to try again, or say goodbye."

SILENCE_GOODBYE = (
    "I did not hear anything else, so I will hang up now. Goodbye."
)

CALLER_GOODBYE = "Okay. Thanks for calling Sidecar. Goodbye."

TASK_TIMEOUT_SPOKEN = (
    "The gym call took too long, so I stopped it. "
    "You are still with me, and we can try again."
)

UNSPOKEN_REPLY = "The caller spoke again before this reply was spoken."

UNHEARD_REPLY = "The caller interrupted before hearing this reply."

TASK_START_SPOKEN = (
    "Okay. I am calling Northline Gym now, and I will stay here with you. "
    "If they need anything from you, I will ask."
)

TASK_ASK_TO_CANCEL = (
    "I can call the demo gym and cancel the membership. "
    "Do you want me to do that?"
)

TASK_ALREADY_RUNNING = (
    "I am already on the gym line. "
    "Ask me what is happening, or tell me to stop."
)

TASK_STILL_RUNNING = (
    "I am still on the gym line. "
    "You can stay with me, or ask me to stop the gym call."
)

TASK_KEEP_GOING = (
    "Okay. I am still on the gym line, and you can stay with me."
)

TASK_KEEP_HOLDING = (
    "Okay. I am still waiting on the gym hold, and you can stay with me."
)

TASK_NOT_CONFIGURED = (
    "I cannot place the gym call yet because the gym line is not configured. "
    "Please check the Sidecar phone settings and try again."
)

TASK_DIAL_FAILED = (
    "I could not reach the gym just then. "
    "You are still with me, and we can try again."
)

TASK_STOPPED = (
    "I stopped the gym call. You are still with me."
)

TASK_ALREADY_DONE_PREFIX = "That is already done."

TASK_ALREADY_DONE_SUFFIX = "If you want, I can check with the gym again."

TASK_ALREADY_STOPPED = (
    "The gym call is already stopped. You are still with me."
)

TASK_ALREADY_FAILED = (
    "The last gym call did not finish. "
    "If you want, I can try the gym again."
)

TASK_FAILED_SPOKEN = (
    "The gym call did not finish. You are still with me, and we can try again."
)

TASK_DROPPED_SPOKEN = (
    "The gym call dropped before I could join it. "
    "You are still with me, and we can try again."
)

TASK_CALLING_SPOKEN = "I am calling the gym now."

TASK_ANSWER_ACK = "Thanks. I am passing that on now."

TASK_QUESTION_WAITING = "They are waiting for your answer."

TASK_QUESTION_REASK = "Sorry, they are still waiting on the gym line."

TASK_SMS_SENT = "I have also sent you a text with the reference."

TASK_SMS_ON_ITS_WAY = "A text with the reference is on its way to you."

TASK_SMS_RECEIPT = "I have also sent you a text receipt."

TASK_SMS_FAILED = "I could not send the text receipt, so please keep the reference I just read out."

TASK_SMS_FAILED_NO_REFERENCE = "I could not send the text receipt either."

TASK_SMS_UNAVAILABLE = (
    "Text receipts aren't available for this number in this demo, so please keep the reference I just read out."
)

TASK_SMS_UNAVAILABLE_NO_REFERENCE = "Text receipts aren't available for this number in this demo."

CALLS_BUSY = "Sidecar is on another call right now. Please try again in a few minutes."

CALLS_DAILY_LIMIT = "Sidecar has reached its call limit for today. Please try again tomorrow."

CALLS_UNAVAILABLE = "Sidecar can't take calls right now. Please try again in a minute."

CALL_TIME_UP = "We've reached the time limit for this demo call. Thanks for trying Sidecar. Goodbye."

CALLER_HINTS = (
    "Sidecar,cancel my gym membership,cancel the gym,cancel my membership,"
    "what is happening,stop the gym call,don't hang up,Northline Gym,"
    "Alex Morgan,date of birth,fourteenth of March,nineteen ninety,"
    "take the offer,still cancel,no thanks,half price,"
    "refill my prescription,Riverside Pharmacy,prescription number,this afternoon,tomorrow morning"
)

TASK_WHICH = "I can do one at a time. Should I cancel the gym membership, or refill your prescription?"

_TASK_LINES = (
    TASK_TIMEOUT_SPOKEN,
    TASK_START_SPOKEN,
    TASK_ALREADY_RUNNING,
    TASK_STILL_RUNNING,
    TASK_KEEP_GOING,
    TASK_KEEP_HOLDING,
    TASK_NOT_CONFIGURED,
    TASK_DIAL_FAILED,
    TASK_STOPPED,
    TASK_ALREADY_DONE_SUFFIX,
    TASK_ALREADY_STOPPED,
    TASK_ALREADY_FAILED,
    TASK_FAILED_SPOKEN,
    TASK_DROPPED_SPOKEN,
    TASK_CALLING_SPOKEN,
    TASK_QUESTION_REASK,
)


def for_company(text: str, company: str, short: str) -> str:
    """Name the company being called in Sidecar's set phrases."""
    if short == "gym":
        return text
    for line in _TASK_LINES:
        if line in text:
            text = text.replace(line, line.replace("Northline Gym", company).replace("gym", short))
    return text
