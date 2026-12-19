"""End-to-end scenario, guardrail, and fallback tests via FastAPI TestClient."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

_BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

import app.main as main_module
from app.main import app, reset_metrics_state
from app.models import (
    FeedbackReceipt,
    MetricsSummary,
    NovelIssueGuardrail,
    PrecedentMatch,
    ScoreBreakdown,
    SourceType,
    TriageResponse,
    VerificationStatus,
)
from app.seed_data import get_records


@pytest.fixture(autouse=True)
def _clean_metrics_state():
    """Ensure isolated metrics state for each test."""
    reset_metrics_state()
    yield
    reset_metrics_state()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_nontechnical_symptom_maps_to_bug3312_and_pb109_with_actionable_steps(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plain-language v4.2 batch stall symptoms map to BUG-3312 and PB-109 with actionable steps."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    resp = client.post(
        "/api/triage",
        json={
            "ticket_id": "TEST-NONTECH-01",
            "subject": "Background batch jobs keep freezing after 15 minutes on v4.2",
            "description": (
                "Every time we run lots of async batch tasks at once on v4.2, the worker jobs "
                "hang after 15 minutes and queue timeouts happen because the connection pool "
                "runs out of database connections."
            ),
            "product_version": "v4.2",
            "top_k": 5,
        },
    )
    assert resp.status_code == 200
    triage = TriageResponse.model_validate(resp.json())

    match_ids = [m.record.record_id for m in triage.matches]
    assert "BUG-3312" in match_ids[:2]
    assert "PB-109" in match_ids[:3]
    assert triage.novel_issue_guardrail.is_novel_issue is False

    bug_match = next(m for m in triage.matches if m.record.record_id == "BUG-3312")
    pb_match = next(m for m in triage.matches if m.record.record_id == "PB-109")

    assert bug_match.version_matched is True
    assert bug_match.version_mismatch is False
    assert bug_match.is_verified is True
    assert len(bug_match.action_steps) >= 2
    assert len(pb_match.action_steps) >= 2
    assert any("WORKER_MAX_CONCURRENCY" in step for step in pb_match.action_steps)


def test_active_peer_case_detection_and_duplicate_linking_feedback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Surfaces recent active peer cases and records linked_duplicate feedback cleanly."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    sc_resp = client.get("/api/scenarios")
    assert sc_resp.status_code == 200
    scenarios = sc_resp.json()
    assert len(scenarios) == 5

    peer_scenario = next(s for s in scenarios if s["scenario_id"] == "active_peer_cases")
    triage_resp = client.post("/api/triage", json=peer_scenario["ticket"])
    assert triage_resp.status_code == 200
    triage = TriageResponse.model_validate(triage_resp.json())

    active_matches = [
        m for m in triage.matches if m.record.source_type == SourceType.ACTIVE_CASE
    ]
    active_ids = {m.record.record_id for m in active_matches}
    assert active_ids & {"CASE-9041", "CASE-9044", "CASE-9047"}
    assert any("peer case" in step.lower() for step in triage.recommended_next_steps)

    fb_resp = client.post(
        "/api/feedback",
        json={
            "triage_id": triage.triage_id,
            "ticket_id": peer_scenario["ticket"]["ticket_id"],
            "record_id": active_matches[0].record.record_id,
            "decision": "linked_duplicate",
            "notes": "Linked to emerging v4.3 Unicode webhook peer incident.",
        },
    )
    assert fb_resp.status_code == 200
    receipt = FeedbackReceipt.model_validate(fb_resp.json())
    assert receipt.recorded is True
    assert receipt.triage_id == triage.triage_id

    metrics_resp = client.get("/api/metrics")
    assert metrics_resp.status_code == 200
    metrics = MetricsSummary.model_validate(metrics_resp.json())
    assert metrics.total_triages == 1
    assert metrics.total_feedback_events == 1
    assert metrics.helpful_rate == 1.0
    assert "linked_duplicate=1" in (metrics_resp.headers.get("X-Feedback-Alias-Counts") or "")
    assert float(metrics_resp.headers["X-Estimated-Triage-Time-Saved-Minutes"]) > 0.0


def test_version_mismatch_warning_and_novel_guardrail_without_fabricated_root_cause(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Flags version mismatches on v3.8 records and triggers NovelIssueGuardrail safely."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    scenarios = {s["scenario_id"]: s for s in client.get("/api/scenarios").json()}

    # Part A: Version mismatch (v4.3 ticket vs legacy v3.8 records)
    mm_resp = client.post("/api/triage", json=scenarios["version_mismatch"]["ticket"])
    assert mm_resp.status_code == 200
    mm_triage = TriageResponse.model_validate(mm_resp.json())

    by_id = {m.record.record_id: m for m in mm_triage.matches}
    assert by_id["PB-131"].rank < by_id["BUG-2940"].rank
    assert by_id["HIST-7888"].rank < by_id["HIST-7420"].rank
    assert by_id["BUG-2940"].version_mismatch is True
    assert by_id["BUG-2940"].needs_verification is True
    assert "mismatch" in by_id["BUG-2940"].version_or_verification_note.lower()

    # Part B: Novel / low-confidence issue without fabricated root causes
    novel_resp = client.post("/api/triage", json=scenarios["novel_low_confidence"]["ticket"])
    assert novel_resp.status_code == 200
    novel_triage = TriageResponse.model_validate(novel_resp.json())

    guard = novel_triage.novel_issue_guardrail
    assert guard.is_novel_issue is True
    assert guard.confidence_level in ("low", "none")
    assert guard.escalation_recommended is True
    assert guard.requires_human_review is True
    assert novel_triage.matches[0].record.record_id == "PB-204"
    assert any(
        "diagnostic" in s.lower() or "pb-204" in s.lower()
        for s in guard.safe_next_steps
    )
    assert "not established" in (novel_triage.draft_internal_note or "").lower()
    assert "confirmed root cause is" not in (novel_triage.draft_customer_reply or "").lower()

    gap_fb = client.post(
        "/api/feedback",
        json={
            "triage_id": novel_triage.triage_id,
            "record_id": "PB-204",
            "decision": "flagged_gap",
            "notes": "No HSM PKCS#11 precedent in catalog yet.",
        },
    )
    assert gap_fb.status_code == 200
    metrics_resp = client.get("/api/metrics")
    assert "flagged_gap=1" in (metrics_resp.headers.get("X-Feedback-Alias-Counts") or "")


def test_unverified_no_response_historical_ticket_demotion(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Demotes unverified/closed_no_response HIST-7804 below verified precedents."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    scenarios = {s["scenario_id"]: s for s in client.get("/api/scenarios").json()}
    resp = client.post(
        "/api/triage", json=scenarios["unverified_resolution_demotion"]["ticket"]
    )
    assert resp.status_code == 200
    triage = TriageResponse.model_validate(resp.json())

    by_id = {m.record.record_id: m for m in triage.matches}
    assert "HIST-7804" in by_id
    hist_unverified = by_id["HIST-7804"]

    for verified_id in ("BUG-3277", "PB-118", "HIST-7850"):
        assert by_id[verified_id].rank < hist_unverified.rank
        assert by_id[verified_id].is_verified is True

    assert hist_unverified.is_verified is False
    assert hist_unverified.needs_verification is True
    assert hist_unverified.verification_status == VerificationStatus.UNVERIFIED
    assert (
        "no_response" in hist_unverified.version_or_verification_note.lower()
        or "unverified" in hist_unverified.version_or_verification_note.lower()
    )


def test_deterministic_fallback_when_llm_fails_or_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Falls back deterministically when API key is absent or LLM/embedding calls fail."""
    ticket_payload = {
        "ticket_id": "TEST-FALLBACK-01",
        "subject": "v4.2 async batch workers stalling with ERR_POOL_EXHAUSTED",
        "description": "Batch worker pods hit ERR_POOL_EXHAUSTED on v4.2.1 under load.",
        "product_version": "v4.2.1",
        "error_codes": ["ERR_POOL_EXHAUSTED"],
    }

    # Missing API key -> deterministic fallback
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    r_no_key = client.post("/api/triage", json=ticket_payload)
    assert r_no_key.status_code == 200
    d_no_key = TriageResponse.model_validate(r_no_key.json())
    assert d_no_key.mode == "fallback"
    assert d_no_key.fallback_reason is not None
    assert d_no_key.extracted_signals.extraction_mode == "fallback"

    # API key present, but google.genai.Client raises TimeoutError / rate-limit error
    import google.genai as genai_module

    class _FailingClient:
        def __init__(self, **_kwargs):
            self.models = self

        def generate_content(self, **_kwargs):
            raise TimeoutError("simulated 8s LLM timeout")

        def embed_content(self, **_kwargs):
            raise RuntimeError("429 RESOURCE_EXHAUSTED rate limit")

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    monkeypatch.setattr(genai_module, "Client", _FailingClient)

    r_err = client.post("/api/triage", json=ticket_payload)
    assert r_err.status_code == 200
    d_err = TriageResponse.model_validate(r_err.json())
    assert d_err.mode == "fallback"
    assert [m.record.record_id for m in d_err.matches] == [
        m.record.record_id for m in d_no_key.matches
    ]

    metrics = MetricsSummary.model_validate(client.get("/api/metrics").json())
    assert metrics.mode_breakdown.fallback_count == 2
    assert metrics.mode_breakdown.live_llm_count == 0


def test_domain_guardrails_block_auto_reply_and_auto_bug_close(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensures auto_reply_allowed and auto_bug_close_allowed stay False everywhere."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    api_paths = {route.path for route in main_module.app.routes if route.path.startswith("/api")}
    assert api_paths == {"/api/scenarios", "/api/triage", "/api/feedback", "/api/metrics"}

    scenarios = client.get("/api/scenarios").json()
    resp = client.post("/api/triage", json=scenarios[0]["ticket"])
    assert resp.status_code == 200
    triage = TriageResponse.model_validate(resp.json())

    assert triage.guardrails.auto_reply_allowed is False
    assert triage.guardrails.auto_bug_close_allowed is False
    assert triage.guardrails.bug_mutation_allowed is False
    assert triage.guardrails.human_approval_required is True

    metrics = MetricsSummary.model_validate(client.get("/api/metrics").json())
    assert metrics.auto_replies_sent == 0
    assert metrics.auto_bugs_closed == 0

    sample_rec = get_records()[0]
    with pytest.raises(ValidationError):
        PrecedentMatch(
            rank=1,
            record=sample_rec,
            score=0.9,
            score_breakdown=ScoreBreakdown(total_score=0.9),
            why_matched=["Test"],
            version_or_verification_note="Verified",
            action_steps=["Auto-send customer reply immediately"],
        )

    with pytest.raises(ValidationError):
        NovelIssueGuardrail(
            is_novel_issue=True,
            reason="Novel issue",
            safe_next_steps=["Automatically close engineering bug"],
        )
