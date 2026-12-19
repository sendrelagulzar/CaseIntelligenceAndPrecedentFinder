"""FastAPI application exposing precedent triage, scenario presets, feedback, and metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
import time
from typing import Any
from uuid import uuid4

from fastapi import Body, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from app.extractor import extract_signals
from app.models import (
    DomainGuardrails,
    ExecutionMode,
    FeedbackDecision,
    FeedbackEvent,
    FeedbackReceipt,
    MetricsSummary,
    ModeBreakdownMetrics,
    SourceBreakdownMetrics,
    SourceType,
    TicketInput,
    TriageResponse,
)
from app.ranker import rank_precedents
from app.retriever import retrieve_precedents
from app.seed_data import get_records, get_scenarios
from app.synthesizer import synthesize_guidance

_FEEDBACK_DECISION_ALIASES: dict[str, FeedbackDecision] = {
    "confirmed_fix": FeedbackDecision.HELPFUL,
    "linked_duplicate": FeedbackDecision.HELPFUL,
    "flagged_gap": FeedbackDecision.ESCALATED_NOVEL,
}

_ESTIMATED_MINUTES_SAVED_PER_TRIAGE = 8.0
_ESTIMATED_MINUTES_SAVED_PER_HELPFUL_FEEDBACK = 12.0


@dataclass
class _SourceAccumulator:
    match_count: int = 0
    helpful_count: int = 0
    not_helpful_count: int = 0
    score_sum: float = 0.0


@dataclass
class _RuntimeMetricsState:
    total_triages: int = 0
    novel_issue_count: int = 0
    top_score_sum: float = 0.0
    latency_ms_sum: float = 0.0
    live_llm_count: int = 0
    fallback_count: int = 0
    guardrail_blocks_enforced: int = 0
    feedback_events: list[FeedbackEvent] = field(default_factory=list)
    feedback_alias_counts: dict[str, int] = field(
        default_factory=lambda: {
            "confirmed_fix": 0,
            "linked_duplicate": 0,
            "flagged_gap": 0,
        }
    )
    source_stats: dict[SourceType, _SourceAccumulator] = field(
        default_factory=lambda: {src: _SourceAccumulator() for src in SourceType}
    )
    triage_record_sources: dict[tuple[str, str], SourceType] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


_STATE_LOCK = Lock()
_METRICS_STATE = _RuntimeMetricsState()
_RECORD_SOURCE_LOOKUP: dict[str, SourceType] = {
    rec.record_id: rec.source_type for rec in get_records()
}

app = FastAPI(
    title="Precedent Finder API",
    version="1.0.0",
    description=(
        "Support precedent triage API with deterministic guardrails. "
        "Never auto-sends customer replies and never auto-closes or mutates engineering bugs."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=[
        "X-Estimated-Triage-Time-Saved-Minutes",
        "X-Feedback-Alias-Counts",
    ],
)


def reset_metrics_state() -> None:
    """Reset in-memory triage and feedback metrics state (primarily for isolated tests)."""
    with _STATE_LOCK:
        global _METRICS_STATE
        _METRICS_STATE = _RuntimeMetricsState()


def compute_estimated_triage_time_saved_minutes() -> float:
    """Compute estimated support triage minutes saved from triages and confirmed feedback."""
    with _STATE_LOCK:
        helpful_events = sum(
            1
            for fb in _METRICS_STATE.feedback_events
            if fb.decision in (FeedbackDecision.HELPFUL, FeedbackDecision.PARTIAL)
        )
        base_minutes = _METRICS_STATE.total_triages * _ESTIMATED_MINUTES_SAVED_PER_TRIAGE
        bonus_minutes = helpful_events * _ESTIMATED_MINUTES_SAVED_PER_HELPFUL_FEEDBACK
        return round(base_minutes + bonus_minutes, 2)


def _normalize_feedback_payload(raw_payload: dict[str, Any]) -> tuple[FeedbackEvent, str | None]:
    """Normalize supported feedback decision aliases into FeedbackEvent from app.models."""
    payload = dict(raw_payload)
    alias_used: str | None = None
    raw_decision = payload.get("decision")

    if isinstance(raw_decision, str):
        normalized_key = raw_decision.strip().lower()
        if normalized_key in _FEEDBACK_DECISION_ALIASES:
            alias_used = normalized_key
            payload["decision"] = _FEEDBACK_DECISION_ALIASES[normalized_key].value
            existing_notes = (payload.get("notes") or "").strip()
            tag = f"[{normalized_key}]"
            if tag not in existing_notes:
                payload["notes"] = f"{tag} {existing_notes}".strip()

    try:
        event = FeedbackEvent.model_validate(payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    return event, alias_used


@app.get("/api/scenarios")
def list_scenarios() -> list[dict[str, Any]]:
    """Return the five immutable demo triage scenario presets."""
    return get_scenarios()


@app.post("/api/triage", response_model=TriageResponse)
def run_triage(ticket: TicketInput) -> TriageResponse:
    """Run extraction, multi-source retrieval, deterministic ranking, and grounded synthesis."""
    started = time.perf_counter()

    signals = extract_signals(ticket)
    candidates, retrieval_mode = retrieve_precedents(
        signals,
        include_sources=ticket.include_sources,
        per_source_limit=max(5, ticket.top_k),
    )
    matches, guardrail = rank_precedents(signals, candidates, top_k=ticket.top_k)
    synthesis = synthesize_guidance(ticket, signals, matches, guardrail)

    fallback_stages: list[str] = []
    if signals.extraction_mode != "live_llm":
        fallback_stages.append("extractor")
    if retrieval_mode != "live_llm":
        fallback_stages.append("retriever")
    if synthesis.mode != "live_llm":
        fallback_stages.append("synthesizer")

    overall_mode: ExecutionMode = "live_llm" if not fallback_stages else "fallback"
    fallback_reason = (
        None
        if overall_mode == "live_llm"
        else f"Deterministic fallback active in stage(s): {', '.join(fallback_stages)}."
    )

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    triage_id = f"tr-{uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc)

    response = TriageResponse(
        triage_id=triage_id,
        ticket_id=ticket.ticket_id,
        mode=overall_mode,
        fallback_reason=fallback_reason,
        extracted_signals=signals,
        matches=synthesis.matches,
        novel_issue_guardrail=synthesis.novel_issue_guardrail,
        recommended_next_steps=synthesis.recommended_next_steps,
        draft_internal_note=synthesis.draft_internal_note,
        draft_customer_reply=synthesis.draft_customer_reply,
        guardrails=DomainGuardrails(),
        latency_ms=latency_ms,
        created_at=created_at,
    )

    with _STATE_LOCK:
        _METRICS_STATE.total_triages += 1
        if overall_mode == "live_llm":
            _METRICS_STATE.live_llm_count += 1
        else:
            _METRICS_STATE.fallback_count += 1

        if response.novel_issue_guardrail.is_novel_issue:
            _METRICS_STATE.novel_issue_count += 1

        if response.matches:
            _METRICS_STATE.top_score_sum += response.matches[0].score

        _METRICS_STATE.latency_ms_sum += latency_ms

        guard_events = 1  # DomainGuardrails enforces zero auto-reply / auto-bug-close on every triage.
        if response.novel_issue_guardrail.is_novel_issue:
            guard_events += 1
        guard_events += sum(
            1 for m in response.matches if m.version_mismatch or m.needs_verification
        )
        _METRICS_STATE.guardrail_blocks_enforced += guard_events

        for match in response.matches:
            acc = _METRICS_STATE.source_stats[match.record.source_type]
            acc.match_count += 1
            acc.score_sum += match.score
            _METRICS_STATE.triage_record_sources[(triage_id, match.record.record_id)] = (
                match.record.source_type
            )

        _METRICS_STATE.updated_at = created_at

    return response


@app.post("/api/feedback", response_model=FeedbackReceipt)
def submit_feedback(raw_payload: dict[str, Any] = Body(...)) -> FeedbackReceipt:
    """Record human triage feedback (including confirmed_fix, linked_duplicate, flagged_gap)."""
    event, alias_used = _normalize_feedback_payload(raw_payload)
    feedback_id = event.feedback_id or f"fb-{uuid4().hex[:12]}"
    created_at = event.created_at
    stored_event = event.model_copy(update={"feedback_id": feedback_id})

    with _STATE_LOCK:
        _METRICS_STATE.feedback_events.append(stored_event)
        if alias_used and alias_used in _METRICS_STATE.feedback_alias_counts:
            _METRICS_STATE.feedback_alias_counts[alias_used] += 1

        resolved_source = stored_event.source_type
        if resolved_source is None and stored_event.record_id:
            resolved_source = _METRICS_STATE.triage_record_sources.get(
                (stored_event.triage_id, stored_event.record_id)
            ) or _RECORD_SOURCE_LOOKUP.get(stored_event.record_id)

        if resolved_source is not None:
            acc = _METRICS_STATE.source_stats[resolved_source]
            if stored_event.decision in (FeedbackDecision.HELPFUL, FeedbackDecision.PARTIAL):
                acc.helpful_count += 1
            elif stored_event.decision in (
                FeedbackDecision.NOT_HELPFUL,
                FeedbackDecision.FALSE_POSITIVE,
                FeedbackDecision.ESCALATED_NOVEL,
            ):
                acc.not_helpful_count += 1

        _METRICS_STATE.updated_at = datetime.now(timezone.utc)

    return FeedbackReceipt(
        feedback_id=feedback_id,
        recorded=True,
        triage_id=stored_event.triage_id,
        decision=stored_event.decision,
        created_at=created_at,
    )


@app.get("/api/metrics", response_model=MetricsSummary)
def get_metrics(response: Response) -> MetricsSummary:
    """Return aggregated triage, feedback, mode, and guardrail compliance metrics."""
    with _STATE_LOCK:
        total_triages = _METRICS_STATE.total_triages
        total_feedback = len(_METRICS_STATE.feedback_events)
        helpful_total = sum(
            1
            for fb in _METRICS_STATE.feedback_events
            if fb.decision in (FeedbackDecision.HELPFUL, FeedbackDecision.PARTIAL)
        )

        helpful_rate = round(helpful_total / float(total_feedback), 4) if total_feedback else 0.0
        novel_issue_rate = (
            round(_METRICS_STATE.novel_issue_count / float(total_triages), 4)
            if total_triages
            else 0.0
        )
        avg_top_score = (
            round(_METRICS_STATE.top_score_sum / float(total_triages), 4)
            if total_triages
            else 0.0
        )
        avg_latency_ms = (
            round(_METRICS_STATE.latency_ms_sum / float(total_triages), 2)
            if total_triages
            else 0.0
        )

        source_breakdown = [
            SourceBreakdownMetrics(
                source_type=src,
                match_count=acc.match_count,
                helpful_count=acc.helpful_count,
                not_helpful_count=acc.not_helpful_count,
                avg_score=(
                    round(acc.score_sum / float(acc.match_count), 4)
                    if acc.match_count
                    else 0.0
                ),
            )
            for src, acc in _METRICS_STATE.source_stats.items()
        ]

        estimated_saved = round(
            total_triages * _ESTIMATED_MINUTES_SAVED_PER_TRIAGE
            + helpful_total * _ESTIMATED_MINUTES_SAVED_PER_HELPFUL_FEEDBACK,
            2,
        )
        alias_header = (
            f"confirmed_fix={_METRICS_STATE.feedback_alias_counts['confirmed_fix']},"
            f"linked_duplicate={_METRICS_STATE.feedback_alias_counts['linked_duplicate']},"
            f"flagged_gap={_METRICS_STATE.feedback_alias_counts['flagged_gap']}"
        )

        summary = MetricsSummary(
            total_triages=total_triages,
            total_feedback_events=total_feedback,
            helpful_rate=helpful_rate,
            novel_issue_rate=novel_issue_rate,
            avg_top_score=avg_top_score,
            avg_latency_ms=avg_latency_ms,
            mode_breakdown=ModeBreakdownMetrics(
                live_llm_count=_METRICS_STATE.live_llm_count,
                fallback_count=_METRICS_STATE.fallback_count,
            ),
            source_breakdown=source_breakdown,
            guardrail_blocks_enforced=_METRICS_STATE.guardrail_blocks_enforced,
            auto_replies_sent=0,
            auto_bugs_closed=0,
            updated_at=_METRICS_STATE.updated_at,
        )

    response.headers["X-Estimated-Triage-Time-Saved-Minutes"] = str(estimated_saved)
    response.headers["X-Feedback-Alias-Counts"] = alias_header
    return summary
