import json
import re
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

import httpx

from app.core.config import Settings


class LLMError(Exception):
    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


MIN_CALL_SECONDS = 1.0
# Overloaded or rate-limited providers (e.g. Gemini's 503 "high demand") often succeed moments
# later, so these statuses are retried after a short pause while the total budget allows.
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
RETRY_DELAYS = (0.6, 1.2)

_request_observer: ContextVar[Callable[[], None] | None] = ContextVar("llm_request_observer", default=None)


@contextmanager
def observe_llm_requests(callback: Callable[[], None]) -> Iterator[None]:
    token = _request_observer.set(callback)
    try:
        yield
    finally:
        _request_observer.reset(token)


_deadline: ContextVar[float | None] = ContextVar("llm_deadline", default=None)


@contextmanager
def llm_deadline(seconds: float) -> Iterator[None]:
    """Batasi total waktu semua panggilan LLM di dalam blok ini."""
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


class LLMClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        key = settings.LLM_API_KEY
        self.api_key = key.get_secret_value() if key is not None else ""
        self.base_url = settings.LLM_BASE_URL.rstrip("/")
        self.model = settings.LLM_MODEL
        self.json_mode = settings.LLM_JSON_MODE
        self.timeout = settings.LLM_TIMEOUT_SECONDS
        self.connect_timeout = settings.LLM_CONNECT_TIMEOUT_SECONDS
        self.client = httpx.Client(transport=transport)

    def _timeout(self) -> httpx.Timeout:
        limit = self.timeout
        deadline = _deadline.get()
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining < MIN_CALL_SECONDS:
                raise LLMError("timeout", "Batas waktu total layanan LLM habis.")
            limit = min(limit, remaining)
        return httpx.Timeout(limit, connect=min(self.connect_timeout, limit))

    def complete_json(self, system: str, user: str, max_tokens: int = 900) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = self._post(payload)
        for delay in RETRY_DELAYS:
            if response.status_code not in RETRYABLE_STATUS or not self._has_time_for(delay):
                break
            time.sleep(delay)
            response = self._post(payload)
        if response.status_code >= 400:
            raise LLMError("http", f"Layanan LLM mengembalikan HTTP {response.status_code}.")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMError("parse", "Format respons LLM tidak dikenali.") from error
        return self._parse_json(content)

    def _post(self, payload: dict[str, Any]) -> httpx.Response:
        try:
            timeout = self._timeout()
            observer = _request_observer.get()
            if observer is not None:
                observer()
            return self.client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=timeout,
            )
        except httpx.TimeoutException as error:
            raise LLMError("timeout", "Layanan LLM tidak merespons tepat waktu.") from error
        except httpx.HTTPError as error:
            raise LLMError("network", f"Tidak dapat menghubungi layanan LLM: {type(error).__name__}") from error

    def _has_time_for(self, delay: float) -> bool:
        deadline = _deadline.get()
        return deadline is None or deadline - time.monotonic() - delay >= MIN_CALL_SECONDS

    def _parse_json(self, content: str) -> dict[str, Any]:
        if not isinstance(content, str):
            raise LLMError("parse", "Konten respons LLM bukan teks.")
        text = content.strip()
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            raise LLMError("parse", "Respons LLM bukan JSON.")
        try:
            data = json.loads(text[start : end + 1])
        except ValueError as error:
            raise LLMError("parse", "Respons LLM bukan JSON yang valid.") from error
        if not isinstance(data, dict):
            raise LLMError("parse", "Respons LLM bukan objek JSON.")
        return data
