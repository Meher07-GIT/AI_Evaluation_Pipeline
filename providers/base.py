"""Shared provider interface, response models, structured errors, and retry logic."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from config import redact_secrets


class ProviderStatus:
    SUCCESS = "success"
    INCOMPLETE = "incomplete_generation"
    QUOTA_EXCEEDED = "quota_exceeded"
    RATE_LIMITED = "rate_limited"
    AUTH_ERROR = "auth_error"
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    MODEL_UNAVAILABLE = "model_unavailable"
    INVALID_REQUEST = "invalid_request"
    ERROR = "error"


class ProviderError(Exception):
    """Structured error raised by AI providers."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        model_id: str,
        error_type: str = ProviderStatus.ERROR,
        status_code: Optional[int] = None,
        retryable: bool = False,
    ) -> None:
        safe_msg = redact_secrets(message)
        super().__init__(safe_msg)
        self.message = safe_msg
        self.provider = provider
        self.model_id = model_id
        self.error_type = error_type
        self.status_code = status_code
        self.retryable = retryable


class QuotaExceededError(ProviderError):
    """Free-tier quota exhausted — MUST halt requests to this provider immediately."""

    def __init__(self, message: str, *, provider: str, model_id: str, status_code: Optional[int] = 429) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.QUOTA_EXCEEDED,
            status_code=status_code,
            retryable=False,
        )


class RateLimitError(ProviderError):
    """Short-window rate limit (RPM/TPM) — limited retry allowed."""

    def __init__(self, message: str, *, provider: str, model_id: str, status_code: Optional[int] = 429) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.RATE_LIMITED,
            status_code=status_code,
            retryable=True,
        )


class AuthError(ProviderError):
    """Missing or invalid API key — never retry."""

    def __init__(self, message: str, *, provider: str, model_id: str, status_code: Optional[int] = 401) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.AUTH_ERROR,
            status_code=status_code,
            retryable=False,
        )


class ProviderTimeoutError(ProviderError):
    """Request timed out."""

    def __init__(self, message: str, *, provider: str, model_id: str) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.TIMEOUT,
            status_code=None,
            retryable=True,
        )


class NetworkError(ProviderError):
    """Connection error or unreachable endpoint."""

    def __init__(self, message: str, *, provider: str, model_id: str) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.NETWORK_ERROR,
            status_code=None,
            retryable=True,
        )


class ModelUnavailableError(ProviderError):
    """Requested model does not exist, is deprecated, or requires a paid tier."""

    def __init__(self, message: str, *, provider: str, model_id: str, status_code: Optional[int] = 404) -> None:
        super().__init__(
            message,
            provider=provider,
            model_id=model_id,
            error_type=ProviderStatus.MODEL_UNAVAILABLE,
            status_code=status_code,
            retryable=False,
        )


@dataclass
class GenerationParams:
    temperature: float = 0.0
    max_tokens: int = 1024
    num_ctx: int = 2048
    disable_thinking_for_simple: bool = True
    system_prompt: str = (
        "You are a concise, accurate assistant. Answer the prompt directly and follow all instructions."
    )
    timeout_seconds: int = 30
    max_retries: int = 2
    retry_base_delay: float = 1.0
    # Optional question hint used ONLY by MockProvider for realistic offline demos
    mock_hint: Optional[Dict[str, Any]] = None


@dataclass
class ProviderResponse:
    provider: str
    model_id: str
    response_text: str
    status: str = ProviderStatus.SUCCESS
    latency_ms: float = 0.0
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    retry_count: int = 0
    is_mock: bool = False
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    raw_metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == ProviderStatus.SUCCESS


@dataclass
class ConnectionTestResult:
    ok: bool
    provider: str
    model_id: str
    latency_ms: float
    message: str
    error_type: Optional[str] = None
    is_mock: bool = False
    available_models: List[str] = field(default_factory=list)


def classify_error(exc: Exception, *, provider: str, model_id: str) -> ProviderError:
    """Map raw SDK/HTTP exceptions into structured, redacted `ProviderError` subclasses."""
    if isinstance(exc, ProviderError):
        return exc

    raw_msg = redact_secrets(str(exc))
    low = raw_msg.lower()
    cls_name = type(exc).__name__.lower()

    status_code: Optional[int] = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if not isinstance(status_code, int):
        status_code = None

    # Authentication errors
    if (
        status_code in (401, 403)
        or "api key" in low and ("invalid" in low or "missing" in low or "expired" in low or "not found" in low)
        or "unauthorized" in low
        or "permission denied" in low
        or "authentication" in low
    ):
        return AuthError(
            f"Authentication failed for {provider} ({model_id}). Check your API key in API Settings or .env. Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
            status_code=status_code or 401,
        )

    # Hard quota exhaustion vs short-term rate limit
    quota_markers = (
        "quota",
        "resource_exhausted",
        "exceeded your current",
        "daily limit",
        "requests per day",
        "tokens per day",
        "billing",
        "insufficient",
        "credit balance",
        "free_tier_requests",
    )
    if any(m in low for m in quota_markers):
        return QuotaExceededError(
            f"Free-tier quota exhausted for {provider} ({model_id}). "
            f"Requests to this provider have been stopped to protect your account. Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
            status_code=status_code or 429,
        )

    if status_code == 429 or "rate limit" in low or "too many requests" in low or "429" in low:
        return RateLimitError(
            f"Rate limit reached for {provider} ({model_id}). Try increasing request delay or switching models. Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
            status_code=429,
        )

    # Model unavailable / deprecated / paid-only
    if (
        status_code == 404
        or ("model" in low and ("not found" in low or "does not exist" in low or "decommission" in low or "unavailable" in low))
        or "not supported for" in low
    ):
        return ModelUnavailableError(
            f"Model '{model_id}' is unavailable on {provider}. Verify free-tier model IDs in Model Configuration. Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
            status_code=status_code or 404,
        )

    # Timeouts
    if "timeout" in cls_name or "timed out" in low or "timeout" in low or "deadline" in low:
        return ProviderTimeoutError(
            f"Request timed out for {provider} ({model_id}). Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
        )

    # Network / DNS / connection refused
    if (
        "connection" in cls_name
        or "connection" in low
        or "dns" in low
        or "name resolution" in low
        or "unreachable" in low
        or "network" in low
        or "refused" in low
    ):
        return NetworkError(
            f"Network error contacting {provider} ({model_id}). Check your internet connection or local server. Details: {raw_msg}",
            provider=provider,
            model_id=model_id,
        )

    return ProviderError(
        f"Provider error ({provider}/{model_id}): {raw_msg}",
        provider=provider,
        model_id=model_id,
        error_type=ProviderStatus.INVALID_REQUEST if status_code == 400 else ProviderStatus.ERROR,
        status_code=status_code,
        retryable=False,
    )


class BaseProvider(ABC):
    """Abstract base class for all AI model providers."""

    provider_name: str = "base"
    is_mock: bool = False

    def __init__(
        self,
        model_id: str,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model_id = model_id
        self._sleep = sleep_fn

    @property
    def display_label(self) -> str:
        prefix = "[MOCK] " if self.is_mock else ""
        return f"{prefix}{self.provider_name}/{self.model_id}"

    @abstractmethod
    def _call_api(self, prompt: str, params: GenerationParams) -> ProviderResponse:
        """Perform one provider call. Raise `ProviderError` (or SDK error) on failure."""

    def list_available_models(self) -> List[str]:
        """Return available model IDs (subclasses may query live APIs)."""
        return [self.model_id]

    def generate(
        self,
        prompt: str,
        params: Optional[GenerationParams] = None,
    ) -> ProviderResponse:
        """Execute a prompt with latency tracking, error classification, and bounded retries."""
        cfg = params or GenerationParams()
        if not prompt or not prompt.strip():
            return ProviderResponse(
                provider=self.provider_name,
                model_id=self.model_id,
                response_text="",
                status=ProviderStatus.INVALID_REQUEST,
                latency_ms=0.0,
                is_mock=self.is_mock,
                error_type=ProviderStatus.INVALID_REQUEST,
                error_message="Prompt cannot be empty.",
            )

        max_attempts = 1 + max(0, min(int(cfg.max_retries), 3))
        total_retries = 0
        start = time.perf_counter()

        for attempt in range(1, max_attempts + 1):
            try:
                response = self._call_api(prompt, cfg)
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                response.latency_ms = round(response.latency_ms if response.latency_ms > 0 else elapsed_ms, 2)
                response.retry_count = max(int(response.retry_count or 0), total_retries)
                response.is_mock = self.is_mock
                return response
            except Exception as exc:
                err = classify_error(exc, provider=self.provider_name, model_id=self.model_id)
                should_retry = err.retryable and attempt < max_attempts
                if should_retry:
                    total_retries += 1
                    delay = cfg.retry_base_delay * (2 ** (attempt - 1))
                    # Cap retry sleep so UI stays responsive on low-resource laptops
                    self._sleep(min(delay, 6.0))
                    continue

                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return ProviderResponse(
                    provider=self.provider_name,
                    model_id=self.model_id,
                    response_text="",
                    status=err.error_type,
                    latency_ms=round(elapsed_ms, 2),
                    retry_count=total_retries,
                    is_mock=self.is_mock,
                    error_type=err.error_type,
                    error_message=redact_secrets(err.message),
                )

        # Unreachable safety fallback
        return ProviderResponse(
            provider=self.provider_name,
            model_id=self.model_id,
            response_text="",
            status=ProviderStatus.ERROR,
            latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
            retry_count=total_retries,
            is_mock=self.is_mock,
            error_type=ProviderStatus.ERROR,
            error_message="Unexpected retry loop termination.",
        )

    def test_connection(self, params: Optional[GenerationParams] = None) -> ConnectionTestResult:
        """Send a minimal probe prompt (0 retries) to verify API credentials and model access."""
        base = params or GenerationParams()
        probe_params = GenerationParams(
            temperature=0.0,
            max_tokens=16,
            system_prompt="Reply briefly.",
            timeout_seconds=min(base.timeout_seconds, 20),
            max_retries=0,
        )
        resp = self.generate("Reply with OK.", probe_params)
        if resp.ok:
            return ConnectionTestResult(
                ok=True,
                provider=self.provider_name,
                model_id=self.model_id,
                latency_ms=resp.latency_ms,
                message=f"Connected successfully ({resp.latency_ms:.0f} ms). Sample reply: {resp.response_text[:60]}",
                is_mock=self.is_mock,
            )
        return ConnectionTestResult(
            ok=False,
            provider=self.provider_name,
            model_id=self.model_id,
            latency_ms=resp.latency_ms,
            message=resp.error_message or "Connection test failed.",
            error_type=resp.error_type,
            is_mock=self.is_mock,
        )

