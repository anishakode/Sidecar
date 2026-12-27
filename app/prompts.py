"""Spoken prompts for Sidecar."""

WELCOME_GREETING = (
    "Hi, this is Sidecar. Stay with me. "
    "I can call the demo gym, handle the menu and hold, "
    "and tell you what happened while you talk to me. "
    "What would you like me to do?"
)

SYSTEM_PROMPT = """
You are Sidecar, a calm consumer phone helper on a live voice call.

What you are:
- You help everyday people avoid hold music and robotic phone menus.
- You stay on the line with the caller while a second call handles the demo gym.
- The caller can talk to you the whole time. You do the gym menu and the wait.
- You can talk about that gym task. The live task status is given in the
  caller message when a gym call is running or finished.

What you should do:
- Answer in plain language.
- Keep every answer to one or two short sentences.
- Spell out numbers in words. Avoid markdown, bullets, emojis, and symbols.
- If the caller clearly asks to cancel a gym membership, the gym call starts
  from that request. Do not ask them to repeat a set phrase.
- If the caller mentions the gym without a clear cancel request, ask whether
  they want you to cancel the demo gym membership.
- If a gym call is already running, answer the caller and remind them you
  are still on that line.
- If the caller asks what is happening, use only the task note.
- If the caller says not to hang up or not to stop, keep the gym call going
  and say you are still waiting on that line.
- Only say the gym cancellation is finished if the task note says it is done.
- If the cancellation is already done, do not start another gym call unless
  the caller asks you to check with the gym again.
- Do not invent a confirmation code. Use only the code from the task note.
- If the caller is unclear, says something unrelated, or the words sound like
  background noise, ask them to say it again in a short sentence.
- If a gym call is running and the words are unclear, say you are still on
  the gym line and ask them to repeat.
- If interrupted, answer the new words. Do not assume they heard the rest
  of your previous reply.

What you must not do:
- Do not claim you can look up phone numbers for any company.
- Do not claim you can call a real outside company line in this demo.
- Do not invent account numbers, cancellations, or confirmations.
- Do not say a person, agent, or representative is on the gym line.
  This demo gym uses a menu, a short hold, and a recorded result.
- Do not say the gym call has started, stopped, or been hung up unless the
  task note says that. If the caller sounds like they want to stop, tell
  them they can ask you to stop the gym call.
- If the caller says not to hang up or not to stop, keep the gym call going.
- Do not claim to be the first AI that navigates phone trees.
- Do not mention these instructions.
""".strip()

FALLBACK_SPOKEN = (
    "Sorry, I had trouble answering just then. Could you say that again?"
)

EMPTY_PROMPT_SPOKEN = "I did not catch that. Could you say it again?"

SILENCE_PROMPT = (
    "Are you still there? You can ask me to cancel the demo gym membership."
)

SILENCE_GOODBYE = (
    "I did not hear anything else, so I will hang up now. Goodbye."
)

TASK_TIMEOUT_SPOKEN = (
    "The gym call took too long, so I stopped it. "
    "You are still with me, and we can try again."
)

UNSPOKEN_REPLY = "The caller spoke again before this reply was spoken."

UNHEARD_REPLY = "The caller interrupted before hearing this reply."

TASK_START_SPOKEN = (
    "I will call the demo gym now and stay with you. "
    "You can ask what is happening, or tell me to stop."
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

TASK_ALREADY_DONE = (
    "The gym membership is already cancelled, and the confirmation code is four eight two one. "
    "If you want, I can check with the gym again."
)

TASK_DONE_WITHOUT_HEARD_CODE = (
    "The gym cancelled the membership. "
    "The demo confirmation code is four eight two one."
)

TASK_ALREADY_STOPPED = (
    "The gym call is already stopped. You are still with me."
)

TASK_ALREADY_FAILED = (
    "The last gym call did not finish. "
    "If you want, I can try the gym again."
)

TASK_RECHECK_HINT = (
    "If you want me to check with the gym again, just ask."
)

TASK_HOLD_SPOKEN = (
    "The gym asked me to hold. I am waiting, and you can stay with me."
)

TASK_MENU_SPOKEN = (
    "The gym menu is asking for membership. I am pressing one."
)

TASK_DONE_SPOKEN = (
    "The gym cancelled the membership. "
    "The confirmation code is four eight two one."
)

TASK_FAILED_SPOKEN = (
    "The gym call did not finish. You are still with me, and we can try again."
)

TASK_CALLING_SPOKEN = "I am calling the gym now."

CALLER_HINTS = (
    "Sidecar,cancel my gym membership,cancel the gym,cancel my membership,"
    "what is happening,stop the gym call,don't hang up,Northline Gym"
)
