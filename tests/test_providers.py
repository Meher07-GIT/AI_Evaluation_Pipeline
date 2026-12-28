"""Unit & error-path tests for supported providers (Gemini free tier + offline Mock)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from providers.base import (
    AuthError,
    GenerationParams,
    ModelUnavailableError,
    NetworkError,
    ProviderStatus,
    ProviderTimeoutError,
    QuotaExceededError,
    RateLimitError,
    classify_error,
)
from providers.factory import SUPPORTED_PROVIDERS, create_provider, is_provider_configured
from providers.gemini_provider import GeminiProvider, _is_likely_free_text_model
from providers.mock_provider import MockProvider


def test_supported_providers_universal_and_internal_mock():
    assert set(SUPPORTED_PROVIDERS) == {"gemini", "ollama", "groq", "openai", "anthropic", "deepseek", "mock"}


@pytest.mark.parametrize("unsupported", ["paid_api", "unknown_vendor", "azure_paid"])
def test_factory_rejects_unsupported_providers(unsupported: str):
    with pytest.raises(ValueError, match="Unsupported provider"):
        create_provider(unsupported, "some-model")
    ok, msg = is_provider_configured(unsupported)
    assert ok is False
    assert "Unsupported provider" in msg


def test_mock_provider_deterministic_and_tagged():
    p = MockProvider("mock-strict-v1", sleep_fn=lambda _: None)
    params = GenerationParams(
        mock_hint={"expected_answer": "42", "evaluation_method": "numeric_tolerance"}
    )
    r1 = p.generate("What is 6 * 7?", params)
    r2 = p.generate("What is 6 * 7?", params)
    assert r1.ok and r2.ok
    assert r1.is_mock is True
    assert r1.response_text == r2.response_text
    assert r1.latency_ms > 0
    assert r1.total_tokens == r1.input_tokens + r1.output_tokens


def test_mock_empty_prompt_rejected():
    p = MockProvider("mock-balanced-v1")
    r = p.generate("   ")
    assert not r.ok
    assert r.status == ProviderStatus.INVALID_REQUEST


def test_mock_connection_test():
    p = MockProvider("mock-fast-v1")
    res = p.test_connection()
    assert res.ok and res.is_mock is True
    assert "Connected" in res.message


def test_quota_exceeded_never_retries():
    sleeps = []
    p = MockProvider(
        "mock-balanced-v1",
        simulate_error=ProviderStatus.QUOTA_EXCEEDED,
        sleep_fn=lambda s: sleeps.append(s),
    )
    resp = p.generate("Hello", GenerationParams(max_retries=3))
    assert not resp.ok
    assert resp.status == ProviderStatus.QUOTA_EXCEEDED
    assert resp.retry_count == 0
    assert sleeps == []


def test_auth_error_never_retries():
    sleeps = []
    p = MockProvider(
        "mock-balanced-v1",
        simulate_error=ProviderStatus.AUTH_ERROR,
        sleep_fn=lambda s: sleeps.append(s),
    )
    resp = p.generate("Hello", GenerationParams(max_retries=3))
    assert not resp.ok
    assert resp.status == ProviderStatus.AUTH_ERROR
    assert resp.retry_count == 0
    assert sleeps == []


def test_rate_limit_retries_bounded():
    sleeps = []
    p = MockProvider(
        "mock-balanced-v1",
        simulate_error=ProviderStatus.RATE_LIMITED,
        sleep_fn=lambda s: sleeps.append(s),
    )
    resp = p.generate("Hello", GenerationParams(max_retries=2, retry_base_delay=0.1))
    assert not resp.ok
    assert resp.status == ProviderStatus.RATE_LIMITED
    assert resp.retry_count == 2
    assert len(sleeps) == 2


def test_timeout_and_network_errors():
    p_to = MockProvider("mock-fast-v1", simulate_error=ProviderStatus.TIMEOUT, sleep_fn=lambda _: None)
    r_to = p_to.generate("Ping", GenerationParams(max_retries=1))
    assert r_to.status == ProviderStatus.TIMEOUT
    assert r_to.retry_count == 1

    p_net = MockProvider("mock-fast-v1", simulate_error=ProviderStatus.NETWORK_ERROR, sleep_fn=lambda _: None)
    r_net = p_net.generate("Ping", GenerationParams(max_retries=0))
    assert r_net.status == ProviderStatus.NETWORK_ERROR


def test_model_unavailable_no_retry():
    p = MockProvider("mock-fast-v1", simulate_error=ProviderStatus.MODEL_UNAVAILABLE, sleep_fn=lambda _: None)
    r = p.generate("Ping", GenerationParams(max_retries=2))
    assert r.status == ProviderStatus.MODEL_UNAVAILABLE
    assert r.retry_count == 0


def test_missing_gemini_api_key_returns_auth_error():
    gem = GeminiProvider(model_id="gemini-flash-latest", api_key="")
    r_gem = gem.generate("Test")
    assert r_gem.status == ProviderStatus.AUTH_ERROR
    assert "GEMINI_API_KEY" in (r_gem.error_message or "")


def test_gemini_free_model_filter_excludes_paid_and_non_text():
    assert _is_likely_free_text_model("gemini-3.8-flash") is True
    assert _is_likely_free_text_model("gemini-3.5-flash-lite") is True
    assert _is_likely_free_text_model("gemini-4-hydrogen") is True
    assert _is_likely_free_text_model("gemini-4-neon") is False
    assert _is_likely_free_text_model("gemini-4-carbon") is False
    assert _is_likely_free_text_model("gemini-4-argon") is False
    assert _is_likely_free_text_model("gemini-3-pro-preview") is False
    assert _is_likely_free_text_model("gemini-embedding-001") is False
    assert _is_likely_free_text_model("gemini-2.0-flash") is False


def test_gemini_dynamic_discovery_filters_models():
    gem = GeminiProvider(model_id="gemini-flash-latest", api_key="fake-key-for-mock-test")
    mock_client = MagicMock()
    m1 = MagicMock(name="m1"); m1.name = "models/gemini-3.8-flash"
    m2 = MagicMock(name="m2"); m2.name = "models/gemini-4-neon"
    m3 = MagicMock(name="m3"); m3.name = "models/gemini-3.5-flash-lite"
    m4 = MagicMock(name="m4"); m4.name = "models/text-embedding-004"
    mock_client.models.list.return_value = [m1, m2, m3, m4]
    with patch.object(gem, "_build_client", return_value=mock_client):
        found = gem.list_available_models(include_catalog_fallback=False)
    assert found == ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


def test_gemini_mocked_generate_tracks_tokens_and_latency():
    gem = GeminiProvider(model_id="gemini-3.5-flash-lite", api_key="fake-key-for-mock-test")
    mock_client = MagicMock()
    fake_usage = MagicMock(prompt_token_count=12, candidates_token_count=8, total_token_count=20)
    fake_result = MagicMock(text="OK", usage_metadata=fake_usage)
    mock_client.models.generate_content.return_value = fake_result
    with patch.object(gem, "_build_client", return_value=mock_client):
        resp = gem.generate("Reply with OK.", GenerationParams(max_retries=0))
    assert resp.ok is True
    assert resp.is_mock is False
    assert resp.response_text == "OK"
    assert resp.input_tokens == 12
    assert resp.output_tokens == 8
    assert resp.total_tokens == 20
    assert resp.latency_ms >= 0


@pytest.mark.parametrize(
    "msg,expected_cls",
    [
        ("429 RESOURCE_EXHAUSTED: You exceeded your current quota", QuotaExceededError),
        ("429 Too Many Requests: Rate limit reached", RateLimitError),
        ("401 Unauthorized: Invalid API key AIzaSyFakeKey1234567890abcdefghij", AuthError),
        ("404 model not found: gemini-deprecated", ModelUnavailableError),
        ("Request timed out after 30s", ProviderTimeoutError),
        ("HTTPSConnectionPool failed: name resolution error", NetworkError),
    ],
)
def test_classify_error_mapping(msg: str, expected_cls: type):
    err = classify_error(RuntimeError(msg), provider="gemini", model_id="test")
    assert isinstance(err, expected_cls)
    assert "AIzaSyFakeKey1234567890abcdefghij" not in str(err)
