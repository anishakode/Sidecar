"""One-shot Gemini JSON decisions for Sidecar's company-call brain."""

from __future__ import annotations

import logging
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from google import genai
from google.genai import types

logger = logging.getLogger("sidecar.agent_llm")


class GeminiDecider:
    """Call Gemini for one JSON decision.

    If the main model has not answered within `hedge_after` seconds, the backup
    model is asked in parallel and the first usable answer wins. A failed main
    model also falls through to the backup.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_model: str = "",
        *,
        timeout_ms: int = 10000,
        min_interval: float = 0.0,
        hedge_after: float = 3.0,
    ) -> None:
        self._min_interval = min_interval
        self._hedge_after = hedge_after
        self._last_call = 0.0
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self._models = [model] + ([fallback_model] if fallback_model and fallback_model != model else [])
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="agent-llm")
        self.last_model = ""
        self.last_latency_ms = 0

    def _ask(self, model: str, system: str, prompt: str) -> str | None:
        started = time.perf_counter()
        try:
            response = self._client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
        except Exception as exc:
            logger.warning("agent decision failed model=%s error=%s", model, exc)
            return None
        latency = int((time.perf_counter() - started) * 1000)
        text = (response.text or "").strip() or None
        if text:
            self.last_model = model
            self.last_latency_ms = latency
            logger.info("agent decision model=%s latency_ms=%s", model, latency)
        return text

    def __call__(self, system: str, prompt: str) -> str | None:
        if self._min_interval:
            pause = self._last_call + self._min_interval - time.monotonic()
            if pause > 0:
                time.sleep(pause)
            self._last_call = time.monotonic()
        pending: set[Future[str | None]] = {self._pool.submit(self._ask, self._models[0], system, prompt)}
        backups = list(self._models[1:])
        deadline = self._hedge_after if backups else None
        while pending:
            done, pending = wait(pending, timeout=deadline, return_when=FIRST_COMPLETED)
            for future in done:
                result = future.result()
                if result:
                    return result
            if backups and (not done or not pending):
                if not done:
                    logger.info("agent decision slow; asking %s in parallel", backups[0])
                pending.add(self._pool.submit(self._ask, backups.pop(0), system, prompt))
                deadline = None
        return None
