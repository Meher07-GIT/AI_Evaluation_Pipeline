"""End-to-end integration tests: runner -> provider -> scorer -> SQLite -> resume."""

from __future__ import annotations

from database.repository import DatabaseRepository
from evaluation.runner import EvaluationRunner, ModelSelection
from providers.base import ProviderStatus


def test_full_mock_run_and_analytics(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    questions = temp_repo.get_dataset_questions(ds_id)[:6]

    runner = EvaluationRunner(temp_repo, sleep_fn=lambda _: None)
    prog = runner.execute(
        run_name="Integration Mock Run",
        dataset_id=ds_id,
        questions=questions,
        models=[
            ModelSelection("mock", "mock-strict-v1", "[MOCK] Strict", is_mock=True),
            ModelSelection("mock", "mock-fast-v1", "[MOCK] Fast", is_mock=True),
        ],
        delay_seconds=0.0,
    )

    assert prog.status == "completed"
    assert prog.succeeded_tasks == 12
    assert prog.failed_tasks == 0

    summary = temp_repo.get_dashboard_summary(include_mock=True)
    assert summary["total_runs"] == 1
    assert summary["successful_requests"] == 12
    assert summary["avg_score_pct"] is not None

    # Excluding mock runs must return 0 live runs honestly
    live_summary = temp_repo.get_dashboard_summary(include_mock=False)
    assert live_summary["total_runs"] == 0

    lb = temp_repo.get_leaderboard_df(run_id=prog.run_id, include_mock=True)
    assert len(lb) == 2

    # Manual review updates final_score
    df = temp_repo.get_run_results_df(prog.run_id)
    target_resp_id = int(df.iloc[0]["response_id"])
    temp_repo.update_manual_review(
        response_id=target_resp_id,
        manual_score=0.85,
        manual_label="Pass",
        manual_notes="Verified manually.",
    )
    df_after = temp_repo.get_run_results_df(prog.run_id)
    row = df_after[df_after["response_id"] == target_resp_id].iloc[0]
    assert row["manual_label"] == "Pass"
    assert abs(float(row["final_score"]) - 0.85) < 0.001


def test_quota_exhaustion_halts_provider_preserves_other_and_resumes(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    questions = temp_repo.get_dataset_questions(ds_id)[:4]

    runner = EvaluationRunner(temp_repo, sleep_fn=lambda _: None)
    prog = runner.execute(
        run_name="Quota Halt Test",
        dataset_id=ds_id,
        questions=questions,
        models=[
            ModelSelection(
                "mock",
                "mock-strict-v1",
                "[MOCK] Strict",
                is_mock=True,
                simulate_error=ProviderStatus.QUOTA_EXCEEDED,
            ),
        ],
        delay_seconds=0.0,
    )
    assert prog.status == "quota_paused"
    assert "mock" in prog.quota_paused_providers
    # Only the FIRST question should have hit the provider before halting!
    assert prog.failed_tasks == 1
    assert len(temp_repo.list_errors(run_id=prog.run_id)) == 1

    # Resuming with healthy provider finishes all 4 tasks
    resumed = runner.execute(
        run_name="Quota Halt Test",
        dataset_id=ds_id,
        questions=questions,
        models=[ModelSelection("mock", "mock-strict-v1", "[MOCK] Strict", is_mock=True)],
        delay_seconds=0.0,
        resume_run_id=prog.run_id,
    )
    assert resumed.status == "completed"
    assert resumed.succeeded_tasks == 4


def test_cancellation_preserves_partial_results_and_excludes_unreviewed_manual(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    all_q = temp_repo.get_dataset_questions(ds_id)
    # Mix 2 deterministic + 1 manual_review question
    det_qs = [q for q in all_q if q["evaluation_method"] == "exact_match"][:2]
    man_qs = [q for q in all_q if q["evaluation_method"] == "manual_review"][:1]
    subset = det_qs + man_qs

    # Cancel right after first 2 questions
    calls = {"n": 0}

    def _stop_after_two() -> bool:
        calls["n"] += 1
        return calls["n"] > 2

    runner = EvaluationRunner(temp_repo, sleep_fn=lambda _: None)
    cancelled = runner.execute(
        run_name="Cancel Test",
        dataset_id=ds_id,
        questions=subset,
        models=[ModelSelection("mock", "mock-strict-v1", "[MOCK] Strict", is_mock=True)],
        delay_seconds=0.0,
        should_stop=_stop_after_two,
    )
    assert cancelled.status == "cancelled"
    assert cancelled.succeeded_tasks == 2

    # Resume finishes the 3rd (manual_review) question without re-querying first 2
    done = runner.execute(
        run_name="Cancel Test",
        dataset_id=ds_id,
        questions=subset,
        models=[ModelSelection("mock", "mock-strict-v1", "[MOCK] Strict", is_mock=True)],
        delay_seconds=0.0,
        resume_run_id=cancelled.run_id,
    )
    assert done.status == "completed"
    assert done.skipped_tasks == 2
    assert done.succeeded_tasks == 3

    lb = temp_repo.get_leaderboard_df(run_id=done.run_id, include_mock=True)
    row = lb.iloc[0]
    assert int(row["total_requests"]) == 3
    assert int(row["succeeded"]) == 3
    assert int(row["scored_count"]) == 2
    assert int(row["pending_manual_review"]) == 1
    assert abs(float(row["coverage_pct"]) - 66.7) < 0.2
    assert int(row["failed"]) == 0


def test_timeout_failure_counted_separately_from_scores(temp_repo: DatabaseRepository):
    ds_id = temp_repo.list_datasets()[0]["id"]
    qs = temp_repo.get_dataset_questions(ds_id)[:2]
    runner = EvaluationRunner(temp_repo, sleep_fn=lambda _: None)
    prog = runner.execute(
        run_name="Timeout Test",
        dataset_id=ds_id,
        questions=qs,
        models=[
            ModelSelection(
                "mock",
                "mock-fast-v1",
                "[MOCK] Fast",
                is_mock=True,
                simulate_error=ProviderStatus.TIMEOUT,
            )
        ],
        delay_seconds=0.0,
    )
    assert prog.status == "failed"
    assert prog.failed_tasks == 2
    lb = temp_repo.get_leaderboard_df(run_id=prog.run_id, include_mock=True)
    row = lb.iloc[0]
    assert int(row["failed"]) == 2
    assert int(row["scored_count"]) == 0
    assert row["avg_score_pct"] is None or row["avg_score_pct"] != row["avg_score_pct"]

