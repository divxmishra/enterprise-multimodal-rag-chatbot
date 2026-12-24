"""Minimal Gemini REST client (no SDK, to keep the 512 MB Render instance lean).

The API key is sent only in the x-goog-api-key header and is never logged.
Free-tier note: Google may use free-tier inputs to improve its products; the UI warns users not
to upload real confidential data.
"""
import asyncio
import base64
import contextvars
import logging
import math
import time
from typing import Protocol

import httpx

from backend.config import settings

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# True while serving a user request (chat, search): calls fail fast instead of waiting minutes on
# retries, so the HTTP request finishes well before Render's proxy gives up.
interactive = contextvars.ContextVar("gemini_interactive", default=False)
INTERACTIVE_TIMEOUT = 45.0
BACKGROUND_TIMEOUT = 180.0


class AIError(Exception):
    """A Gemini call failed. `retryable` tells the job queue whether to try again later."""

    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class AINotConfigured(AIError):
    def __init__(self) -> None:
        super().__init__("The Gemini API key is not configured", retryable=False)


class AIClient(Protocol):
    embedding_model: str

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        media: tuple[bytes, str] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> str: ...

    async def embed(self, texts: list[str], task_type: str) -> list[list[float]]: ...


def normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else vector


class GeminiClient:
    def __init__(self, api_key: str) -> None:
        self._key = api_key
        self.last_error: str | None = None
        self._preferred: str | None = None
        self._preferred_until = 0.0
        self.chat_model = settings.GEMINI_CHAT_MODEL
        self.embedding_model = f"{settings.GEMINI_EMBEDDING_MODEL}@{settings.EMBEDDING_DIMENSIONS}"
        self._http = httpx.AsyncClient(
            base_url=settings.GEMINI_API_BASE,
            timeout=httpx.Timeout(BACKGROUND_TIMEOUT, connect=15.0),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        )

    async def _post(self, path: str, body: dict) -> dict:
        fast = interactive.get()
        # In a user request, one try per model: the fallback model is a better bet than waiting.
        attempts = 1 if fast else 4
        timeout = httpx.Timeout(INTERACTIVE_TIMEOUT if fast else BACKGROUND_TIMEOUT, connect=10.0)
        delay = 1.0 if fast else 2.0
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                resp = await self._http.post(path, json=body, timeout=timeout)
            except httpx.HTTPError as exc:
                self.last_error = f"Could not reach Gemini ({type(exc).__name__})"
                if last:
                    raise AIError(self.last_error, retryable=True) from exc
                await asyncio.sleep(delay)
                delay *= 2
                continue
            if resp.status_code == 200:
                self.last_error = None
                return resp.json()
            message = _error_message(resp)
            self.last_error = f"Gemini error {resp.status_code}: {message}"
            retry_after = resp.headers.get("retry-after")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
            # Inside a user request, do not sit out a long quota wait.
            if resp.status_code in RETRYABLE_STATUS and not last and not (fast and wait > 5):
                await asyncio.sleep(min(wait, 30.0))
                delay *= 2
                continue
            logger.warning("Gemini %s returned %s: %s", path.split(":")[-1], resp.status_code, message)
            raise AIError(self.last_error, retryable=resp.status_code in RETRYABLE_STATUS)
        raise AIError("Gemini did not respond", retryable=True)

    def _model_order(self) -> list[str]:
        models = [settings.GEMINI_CHAT_MODEL] + [
            m.strip() for m in settings.GEMINI_FALLBACK_MODELS.split(",") if m.strip()
        ]
        models = list(dict.fromkeys(models))
        # Prefer the model that last worked for a while, so a busy primary is not hit on every call.
        if self._preferred and time.monotonic() < self._preferred_until and self._preferred in models:
            models.remove(self._preferred)
            models.insert(0, self._preferred)
        return models

    async def _generate_with_fallback(self, body: dict) -> dict:
        """Try the chat model, then the fallbacks, when a model is overloaded, rate limited or missing."""
        errors = []
        for model in self._model_order():
            try:
                data = await self._post(f"/models/{model}:generateContent", body)
            except AIError as exc:
                errors.append(f"{model}: {exc}")
                if exc.retryable or "error 404" in str(exc):
                    continue
                raise
            self.chat_model = model
            self._preferred = model
            self._preferred_until = time.monotonic() + 600
            return data
        retryable = not all("error 404" in e for e in errors)
        raise AIError("; ".join(errors)[:500], retryable=retryable)

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        media: tuple[bytes, str] | None = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        json_mode: bool = False,
    ) -> str:
        parts: list[dict] = []
        if media is not None:
            data, mime = media
            if len(data) > settings.GEMINI_INLINE_MAX_MB * 1024 * 1024:
                raise AIError(
                    f"The file is larger than {settings.GEMINI_INLINE_MAX_MB} MB, the limit for OCR/transcription"
                )
            parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}})
        parts.append({"text": prompt})
        body: dict = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        data = await self._generate_with_fallback(body)
        candidates = data.get("candidates") or []
        if not candidates:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no answer")
            raise AIError(f"Gemini returned no answer ({reason})")
        text = "".join(p.get("text", "") for p in (candidates[0].get("content") or {}).get("parts", []))
        if not text.strip():
            raise AIError(f"Gemini returned an empty answer ({candidates[0].get('finishReason', 'unknown')})")
        return text

    async def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        model = f"models/{settings.GEMINI_EMBEDDING_MODEL}"
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 100):
            batch = texts[start:start + 100]
            body = {
                "requests": [
                    {
                        "model": model,
                        "content": {"parts": [{"text": t}]},
                        "taskType": task_type,
                        "outputDimensionality": settings.EMBEDDING_DIMENSIONS,
                    }
                    for t in batch
                ]
            }
            data = await self._post(f"/{model}:batchEmbedContents", body)
            got = [e.get("values", []) for e in data.get("embeddings", [])]
            if len(got) != len(batch) or any(len(v) != settings.EMBEDDING_DIMENSIONS for v in got):
                raise AIError("Gemini returned embeddings with an unexpected shape")
            # Below 3072 dimensions Gemini vectors are not normalised; cosine search needs them to be.
            vectors.extend(normalize(v) for v in got)
        return vectors


def _error_message(resp: httpx.Response) -> str:
    try:
        return str(resp.json().get("error", {}).get("message", ""))[:200] or resp.reason_phrase
    except ValueError:
        return resp.reason_phrase


_client: AIClient | None = None
_override = False


def get_ai() -> AIClient | None:
    """The configured client, or None when no API key is set."""
    global _client
    if _client is None and not _override and settings.GEMINI_API_KEY:
        _client = GeminiClient(settings.GEMINI_API_KEY)
    return _client


def require_ai() -> AIClient:
    client = get_ai()
    if client is None:
        raise AINotConfigured()
    return client


def set_ai(client: AIClient | None) -> None:
    """Test hook: replace the client (None = behave as if no key is configured)."""
    global _client, _override
    _client = client
    _override = True
