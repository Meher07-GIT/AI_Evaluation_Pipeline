"""Sequential evaluation runner with resume support, quota halt, and live progress."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from config import EVAL_METHOD_VERSION, get_ollama_base_url, redact_secrets
from evaluation.scorer import normalize_weights, score_response
from evaluation.verifier import EvidencePassage, verify_response
from providers.base import GenerationParams, ProviderStatus
from providers.factory import create_provider
from providers.ollama_provider import inspect_ollama_server, unload_ollama_model


@dataclass
class ModelSelection:
    provider: str
    model_id: str
    display_name: str
    is_mock: bool = False
    simulate_error: Optional[str] = None


@dataclass
class RunProgress:
    run_id: int
    total_tasks: int
    completed_tasks: int = 0
    succeeded_tasks: int = 0
    failed_tasks: int = 0
    skipped_tasks: int = 0
    current_model: str = ""
    current_question_id: str = ""
    status: str = "running"
    last_message: str = ""
    quota_paused_providers: List[str] = field(default_factory=list)
    last_response_preview: str = ""
    last_latency_ms: float = 0.0
    last_score: Optional[float] = None

    @property
    def fraction(self) -> float:
        if self.total_tasks <= 0:
            return 1.0
        return min(1.0, self.completed_tasks / self.total_tasks)


class EvaluationRunner:
    """Executes evaluations sequentially to protect RAM and free-tier API quotas."""

    def __init__(
        self,
        repository: Any,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
        provider_factory: Callable[..., Any] = create_provider,
    ) -> None:
        self.repo = repository
        self._sleep = sleep_fn
        self._provider_factory = provider_factory

    def execute(
        self,
        *,
        run_name: str,
        dataset_id: int,
        questions: Sequence[Dict[str, Any]],
        models: Sequence[ModelSelection],
        params: Optional[GenerationParams] = None,
        weights: Optional[Mapping[str, float]] = None,
        delay_seconds: float = 0.5,
        session_overrides: Optional[Mapping[str, str]] = None,
        resume_run_id: Optional[int] = None,
        on_progress: Optional[Callable[[RunProgress], None]] = None,
        should_stop: Optional[Callable[[], bool]] = None,
    ) -> RunProgress:
        """Run or resume an evaluation across selected models and questions."""
        if not models:
            raise ValueError("Select at least one model to evaluate.")
        if not questions:
            raise ValueError("Dataset contains no questions to evaluate.")

        gen_params = params or GenerationParams()
        norm_weights = normalize_weights(weights)
        any_mock = any(m.is_mock or m.provider.lower() == "mock" for m in models)
        total_tasks = len(models) * len(questions)

        # Upsert model records first
        model_pk_map: Dict[Tuple[str, str], int] = {}
        for sel in models:
            pk = self.repo.upsert_model(
                provider=sel.provider,
                model_id=sel.model_id,
                display_name=sel.display_name,
                is_mock=sel.is_mock or sel.provider.lower() == "mock",
                is_free_tier=True,
            )
            model_pk_map[(sel.provider, sel.model_id)] = pk

        from datasets.manager import compute_dataset_hash

        dataset_hash = compute_dataset_hash(questions)

        if resume_run_id is not None:
            run_id = int(resume_run_id)
            self.repo.update_run_status(run_id, status="running", finished_at=None)
        else:
            config_snapshot = {
                "temperature": gen_params.temperature,
                "max_tokens": gen_params.max_tokens,
                "system_prompt": gen_params.system_prompt,
                "timeout_seconds": gen_params.timeout_seconds,
                "max_retries": gen_params.max_retries,
                "delay_seconds": delay_seconds,
            }
            model_ids_snapshot = [
                {
                    "provider": m.provider,
                    "model_id": m.model_id,
                    "display_name": m.display_name,
                    "is_mock": m.is_mock or m.provider.lower() == "mock",
                }
                for m in models
            ]
            run_id = self.repo.create_run(
                run_name=run_name,
                dataset_id=dataset_id,
                dataset_hash=dataset_hash,
                is_mock=any_mock,
                eval_version=EVAL_METHOD_VERSION,
                config=config_snapshot,
                weights=norm_weights,
                model_ids=model_ids_snapshot,
                total_tasks=total_tasks,
            )

        completed_keys = self.repo.get_completed_keys(run_id)
        progress = RunProgress(run_id=run_id, total_tasks=total_tasks)
        paused_providers: set[str] = set()
        cancelled = False

        # Snapshot pre-loaded Ollama models so we ONLY unload models loaded by *this* run
        ollama_url = get_ollama_base_url(session_overrides=session_overrides)
        preloaded_ollama: set[str] = set()
        if any(m.provider.lower() == "ollama" for m in models):
            try:
                preloaded_ollama = set(inspect_ollama_server(ollama_url, timeout=2.0).loaded_model_names)
            except Exception:
                preloaded_ollama = set()

        for sel in models:
            provider_key = sel.provider.lower()
            model_pk = model_pk_map[(sel.provider, sel.model_id)]
            provider = self._provider_factory(
                sel.provider,
                sel.model_id,
                session_overrides=session_overrides,
                simulate_error=sel.simulate_error,
            )

            for q_idx, question in enumerate(questions):
                if should_stop and should_stop():
                    cancelled = True
                    progress.status = "cancelled"
                    progress.last_message = "Evaluation stopped by user. Completed results are saved."
                    break

                q_pk = int(question.get("id", q_idx + 1))
                q_id = str(question.get("question_id", f"Q-{q_idx + 1}"))
                progress.current_model = sel.display_name
                progress.current_question_id = q_id

                # Skip already-completed pairs on resume
                if (model_pk, q_pk) in completed_keys:
                    progress.completed_tasks += 1
                    progress.succeeded_tasks += 1
                    progress.skipped_tasks += 1
                    progress.last_message = f"Skipped already-evaluated {q_id} for {sel.display_name}"
                    if on_progress:
                        on_progress(progress)
                    continue

                # If this provider already hit quota exhaustion, stop sending further requests
                if provider_key in paused_providers:
                    progress.last_message = (
                        f"Paused {sel.display_name} ({q_id}): quota exhausted for provider '{sel.provider}'."
                    )
                    if on_progress:
                        on_progress(progress)
                    continue

                call_params = GenerationParams(
                    temperature=gen_params.temperature,
                    max_tokens=gen_params.max_tokens,
                    num_ctx=getattr(gen_params, "num_ctx", 4096),
                    system_prompt=gen_params.system_prompt,
                    timeout_seconds=gen_params.timeout_seconds,
                    max_retries=gen_params.max_retries,
                    mock_hint={
                        "expected_answer": question.get("expected_answer", ""),
                        "evaluation_method": question.get("evaluation_method", ""),
                        "keywords": question.get("keywords", []),
                    }
                    if provider_key == "mock"
                    else None,
                )

                resp = provider.generate(str(question.get("prompt", "")), call_params)
                progress.last_latency_ms = resp.latency_ms

                if resp.status == ProviderStatus.INCOMPLETE:
                    import json as _json

                    ver_inc = verify_response(
                        prompt=str(question.get("prompt", "")),
                        response_text=resp.response_text,
                        expected_answer=str(question.get("expected_answer", "")),
                        request_ok=False,
                        request_status=ProviderStatus.INCOMPLETE,
                        error_message=resp.error_message or "Reached output token limit before completing answer.",
                    )
                    self.repo.save_response(
                        run_id=run_id,
                        model_id=model_pk,
                        question_pk=q_pk,
                        question_id=q_id,
                        response_text=resp.response_text,
                        status=ProviderStatus.INCOMPLETE,
                        latency_ms=resp.latency_ms,
                        input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens,
                        total_tokens=resp.total_tokens,
                        retry_count=resp.retry_count,
                        is_mock=resp.is_mock,
                        error_type=ProviderStatus.INCOMPLETE,
                        verification_status="Incomplete Generation",
                        verified_answer=None,
                        evidence_json=_json.dumps(resp.raw_metadata or {}),
                        explanation=ver_inc.explanation,
                    )
                    progress.completed_tasks += 1
                    progress.failed_tasks += 1
                    progress.last_score = None
                    progress.last_response_preview = resp.response_text[:140]
                    progress.last_message = f"Incomplete generation on {q_id} ({sel.display_name}): {ver_inc.explanation}"
                elif resp.ok:
                    import json as _json

                    ver = verify_response(
                        prompt=str(question.get("prompt", "")),
                        response_text=resp.response_text,
                        expected_answer=str(question.get("expected_answer", "")),
                        accepted_answers=question.get("accepted_answers") or [],
                        keywords=question.get("keywords") or [],
                        numeric_tolerance=float(question.get("numeric_tolerance", 0.0) or 0.0),
                        passages=question.get("passages"),
                        evidence_text=str(question.get("evidence_text", "")),
                        request_ok=True,
                    )
                    resp_id = self.repo.save_response(
                        run_id=run_id,
                        model_id=model_pk,
                        question_pk=q_pk,
                        question_id=q_id,
                        response_text=resp.response_text,
                        status=resp.status,
                        latency_ms=resp.latency_ms,
                        input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens,
                        total_tokens=resp.total_tokens,
                        retry_count=resp.retry_count,
                        is_mock=resp.is_mock,
                        error_type=None,
                        verification_status=ver.verification_status,
                        verified_answer=ver.verified_answer,
                        evidence_json=_json.dumps(ver.evidence_items),
                        explanation=ver.explanation,
                    )
                    from evaluation.explain import resolve_effective_method

                    eff_method = resolve_effective_method(
                        str(question.get("evaluation_method", "auto")),
                        str(question.get("expected_answer", "")),
                        question=str(question.get("prompt", "")),
                    )
                    sc = score_response(
                        question,
                        resp.response_text,
                        weights=norm_weights,
                        method_override=eff_method,
                    )
                    self.repo.save_score(
                        response_id=resp_id,
                        method_used=sc.method_used,
                        primary_score=sc.primary_score,
                        exact_match_score=sc.exact_match_score,
                        numeric_score=sc.numeric_score,
                        keyword_score=sc.keyword_score,
                        similarity_rapidfuzz=sc.similarity_rapidfuzz,
                        similarity_tfidf=sc.similarity_tfidf,
                        precision_score=sc.precision_score,
                        recall_score=sc.recall_score,
                        f1_score=sc.f1_score,
                        composite_score=sc.composite_score,
                        is_heuristic=sc.is_heuristic,
                    )
                    completed_keys.add((model_pk, q_pk))
                    progress.completed_tasks += 1
                    progress.succeeded_tasks += 1
                    progress.last_score = sc.composite_score
                    progress.last_response_preview = resp.response_text[:140]
                    progress.last_message = f"Evaluated {q_id} on {sel.display_name} ({resp.latency_ms:.0f} ms)"
                else:
                    safe_err = redact_secrets(resp.error_message or "Unknown provider error.")
                    self.repo.save_response(
                        run_id=run_id,
                        model_id=model_pk,
                        question_pk=q_pk,
                        question_id=q_id,
                        response_text="",
                        status=resp.status,
                        latency_ms=resp.latency_ms,
                        input_tokens=resp.input_tokens,
                        output_tokens=resp.output_tokens,
                        total_tokens=resp.total_tokens,
                        retry_count=resp.retry_count,
                        is_mock=resp.is_mock,
                        error_type=resp.error_type or resp.status,
                    )
                    self.repo.log_error(
                        run_id=run_id,
                        provider=sel.provider,
                        model_id=sel.model_id,
                        question_id=q_id,
                        error_type=resp.error_type or resp.status,
                        message=safe_err,
                    )
                    progress.completed_tasks += 1
                    progress.failed_tasks += 1
                    progress.last_score = None
                    progress.last_response_preview = ""
                    progress.last_message = f"Error on {q_id} ({sel.display_name}): {safe_err}"

                    if resp.status == ProviderStatus.QUOTA_EXCEEDED:
                        paused_providers.add(provider_key)
                        progress.quota_paused_providers = sorted(paused_providers)
                        progress.last_message = (
                            f"QUOTA EXCEEDED for '{sel.provider}'. Stopped sending requests to this provider. "
                            "All completed results have been saved. Resume later or select another free provider."
                        )

                # Persist running counters immediately for crash safety
                self.repo.update_run_counts(
                    run_id,
                    completed_tasks=progress.succeeded_tasks + progress.failed_tasks,
                    failed_tasks=progress.failed_tasks,
                )
                if on_progress:
                    on_progress(progress)

                if cancelled:
                    break
                if delay_seconds > 0 and provider_key != "mock" and q_idx < len(questions) - 1:
                    if provider_key not in paused_providers:
                        self._sleep(delay_seconds)

            # Release Ollama model only if THIS run loaded it (never disturb other apps on 8 GB RAM)
            if provider_key == "ollama" and sel.model_id not in preloaded_ollama:
                unload_ollama_model(sel.model_id, ollama_url)

            if cancelled:
                break

        # Determine final run status honestly
        if cancelled:
            final_status = "cancelled"
        elif paused_providers:
            final_status = "quota_paused"
        elif progress.failed_tasks > 0 and progress.succeeded_tasks == 0:
            final_status = "failed"
        elif progress.failed_tasks > 0:
            final_status = "completed_with_errors"
        else:
            final_status = "completed"

        progress.status = final_status
        self.repo.update_run_status(
            run_id,
            status=final_status,
            completed_tasks=progress.succeeded_tasks + progress.failed_tasks,
            failed_tasks=progress.failed_tasks,
        )
        if on_progress:
            on_progress(progress)
        return progress

