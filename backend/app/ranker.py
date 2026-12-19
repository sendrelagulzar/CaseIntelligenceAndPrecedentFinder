"""Deterministic precedent ranker, version/verification evaluator, and novel-issue guardrail."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Sequence

from app.models import (
    ActionType,
    ExtractedSignals,
    NovelIssueGuardrail,
    PrecedentMatch,
    PrecedentRecord,
    ScoreBreakdown,
    SourceType,
    VerificationStatus,
)
from app.retriever import RetrievedPrecedent
from app.seed_data import get_records

NOVEL_DIAGNOSTIC_PLAYBOOK_ID = "PB-204"
_VERSION_TUPLE_PATTERN = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?")

_SOURCE_PRIORITY: dict[SourceType, float] = {
    SourceType.KNOWN_BUG: 1.0,
    SourceType.PLAYBOOK: 0.96,
    SourceType.ACTIVE_CASE: 0.92,
    SourceType.HISTORICAL_CASE: 0.88,
}


def _parse_version(version: str | None) -> tuple[int, int, int] | None:
    if not version:
        return None
    match = _VERSION_TUPLE_PATTERN.search(version.strip().lower())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))


def _versions_match_minor(a: str, b: str) -> bool:
    pa = _parse_version(a)
    pb = _parse_version(b)
    if pa is None or pb is None:
        return a.strip().lower() == b.strip().lower()
    return (pa[0], pa[1]) == (pb[0], pb[1])


def _is_unverified_or_no_response(record: PrecedentRecord) -> bool:
    status_lower = (record.status or "").strip().lower()
    return (
        record.verification_status == VerificationStatus.UNVERIFIED
        or "no_response" in status_lower
    )


def _evaluate_version_alignment(
    signals: ExtractedSignals, record: PrecedentRecord
) -> tuple[float, bool, bool, str]:
    """Evaluate version compatibility and build an explicit version/verification note."""
    ticket_ver = signals.detected_version
    rec_versions = record.affected_versions
    is_stale = record.verification_status == VerificationStatus.STALE_VERSION
    is_unverified = _is_unverified_or_no_response(record)

    version_matched = False
    version_mismatch = False
    version_score = 0.5
    notes: list[str] = []

    if ticket_ver and rec_versions:
        if any(_versions_match_minor(ticket_ver, ver) for ver in rec_versions):
            if is_stale:
                version_mismatch = True
                version_score = 0.25
                notes.append(
                    f"Version flagged stale ({', '.join(rec_versions)}); verify applicability for {ticket_ver}."
                )
            else:
                version_matched = True
                version_score = 1.0
                notes.append(f"Version aligned: matches {ticket_ver} ({', '.join(rec_versions)}).")
        else:
            version_mismatch = True
            parsed_ticket = _parse_version(ticket_ver)
            parsed_fixed = _parse_version(record.fixed_in_version)
            if parsed_ticket and parsed_fixed and parsed_ticket >= parsed_fixed:
                version_score = 0.15
                notes.append(
                    f"Version mismatch: ticket is on {ticket_ver}, while {record.record_id} "
                    f"affects {', '.join(rec_versions)} and was fixed in {record.fixed_in_version}."
                )
            else:
                version_score = 0.15
                notes.append(
                    f"Version mismatch: ticket is on {ticket_ver}, whereas {record.record_id} "
                    f"applies to {', '.join(rec_versions)}."
                )
    elif is_stale:
        version_mismatch = True
        version_score = 0.2
        notes.append(
            f"Stale legacy version record ({', '.join(rec_versions) or 'unspecified'}); "
            "requires verification against current release."
        )
    elif rec_versions:
        notes.append(f"Applies to versions {', '.join(rec_versions)} (ticket version unspecified).")
    else:
        notes.append("No version constraint specified on precedent record.")

    if is_unverified:
        notes.append(
            "Unverified / no_response precedent: demoted because customer confirmation is missing."
        )
    elif record.verification_status == VerificationStatus.WORKAROUND_ONLY:
        notes.append("Workaround only: permanent engineering fix not yet released.")
    elif record.verification_status == VerificationStatus.VERIFIED and not version_mismatch:
        notes.append("Verified resolution or diagnostic guidance.")

    return version_score, version_matched, version_mismatch, " ".join(notes)


def _compute_recency_and_verification_score(record: PrecedentRecord) -> float:
    if record.verification_status == VerificationStatus.VERIFIED:
        base = 1.0
    elif record.verification_status == VerificationStatus.WORKAROUND_ONLY:
        base = 0.72
    elif record.verification_status == VerificationStatus.STALE_VERSION:
        base = 0.25
    else:
        base = 0.15

    if "no_response" in (record.status or "").lower():
        base = min(base, 0.12)

    if record.source_type == SourceType.ACTIVE_CASE and record.updated_at is not None:
        now_utc = datetime.now(timezone.utc)
        updated = (
            record.updated_at
            if record.updated_at.tzinfo is not None
            else record.updated_at.replace(tzinfo=timezone.utc)
        )
        age_days = max(0.0, (now_utc - updated).total_seconds() / 86400.0)
        if age_days <= 3.0 and base >= 0.7:
            base = min(1.0, base + 0.08)

    return round(base, 4)


def _build_why_matched(
    signals: ExtractedSignals,
    candidate: RetrievedPrecedent,
    *,
    version_matched: bool,
    version_mismatch: bool,
    is_unverified: bool,
) -> list[str]:
    rec = candidate.record
    bd = candidate.score_breakdown
    reasons: list[str] = []

    matched_codes = sorted(
        {c.upper() for c in signals.error_codes} & {c.upper() for c in rec.error_codes}
    )
    if matched_codes:
        reasons.append(f"Matched error signature(s): {', '.join(matched_codes)}")

    if bd.product_area_score >= 0.9:
        reasons.append(f"Exact product area match: {rec.product_area}")
    elif bd.product_area_score > 0.0:
        matched_comps = sorted(
            {c.lower() for c in signals.components} & {c.lower() for c in rec.components}
        )
        if matched_comps:
            reasons.append(f"Overlapping component(s): {', '.join(matched_comps)}")

    if bd.symptom_score >= 0.25:
        reasons.append(f"Symptom overlap score: {bd.symptom_score:.2f}")
    if bd.keyword_score >= 0.2:
        reasons.append(f"Keyword overlap score: {bd.keyword_score:.2f}")
    if bd.semantic_score >= 0.25:
        reasons.append(f"Semantic similarity score: {bd.semantic_score:.2f}")

    if version_matched:
        reasons.append(f"Product version aligned ({signals.detected_version})")
    elif version_mismatch:
        reasons.append(
            f"Version mismatch flagged (ticket {signals.detected_version or 'unknown'} vs "
            f"record {', '.join(rec.affected_versions) or 'unspecified'})"
        )

    if rec.source_type == SourceType.ACTIVE_CASE:
        reasons.append(f"Active peer case ({rec.status or 'open'})")
    elif rec.source_type == SourceType.KNOWN_BUG:
        reasons.append(f"Known engineering bug ({rec.external_ref or rec.record_id})")
    elif rec.source_type == SourceType.PLAYBOOK:
        reasons.append(f"Operational playbook ({rec.external_ref or rec.record_id})")

    if is_unverified:
        reasons.append("Demoted due to unverified or closed_no_response status")

    if not reasons:
        reasons.append(f"Low-signal lexical baseline match ({rec.source_type.value})")
    return reasons


def _select_recommended_actions(
    record: PrecedentRecord,
    *,
    version_mismatch: bool,
    is_unverified: bool,
) -> list[ActionType]:
    """Select strictly human-in-the-loop ActionType values (never auto-reply or auto-bug-close)."""
    if is_unverified or version_mismatch:
        return [
            ActionType.COLLECT_LOGS,
            ActionType.REQUEST_REPRODUCTION,
            ActionType.INVESTIGATE,
        ]
    if record.source_type == SourceType.PLAYBOOK:
        return [
            ActionType.FOLLOW_PLAYBOOK,
            ActionType.COLLECT_LOGS,
            ActionType.DRAFT_CUSTOMER_REPLY,
        ]
    if record.source_type == SourceType.KNOWN_BUG:
        actions = [ActionType.INVESTIGATE]
        if record.resolution_or_workaround:
            actions.append(ActionType.APPLY_WORKAROUND)
        actions.extend([ActionType.ESCALATE_ENGINEERING, ActionType.DRAFT_CUSTOMER_REPLY])
        return actions
    if record.source_type == SourceType.ACTIVE_CASE:
        return [
            ActionType.LINK_ACTIVE_CASE,
            ActionType.INVESTIGATE,
            ActionType.DRAFT_CUSTOMER_REPLY,
        ]
    return [
        ActionType.APPLY_WORKAROUND,
        ActionType.DRAFT_CUSTOMER_REPLY,
    ]


def _score_and_build_match(
    signals: ExtractedSignals,
    candidate: RetrievedPrecedent,
) -> tuple[PrecedentMatch, float]:
    """Compute ranked PrecedentMatch and raw evidence strength (excluding version/source priors)."""
    rec = candidate.record.model_copy(deep=True)
    bd = candidate.score_breakdown

    version_score, version_matched, version_mismatch, ver_note = _evaluate_version_alignment(
        signals, rec
    )
    verif_score = _compute_recency_and_verification_score(rec)
    is_unverified = _is_unverified_or_no_response(rec)
    is_verified = (
        rec.verification_status == VerificationStatus.VERIFIED and not version_mismatch
    )
    needs_verification = not is_verified

    evidence_score = (
        0.30 * bd.semantic_score
        + 0.32 * bd.error_code_score
        + 0.16 * bd.keyword_score
        + 0.12 * bd.symptom_score
        + 0.10 * bd.product_area_score
    )

    ranked_score = (
        0.74 * evidence_score
        + 0.14 * version_score
        + 0.12 * verif_score
    ) * _SOURCE_PRIORITY.get(rec.source_type, 0.9)

    if is_unverified:
        ranked_score *= 0.55
    if version_mismatch:
        ranked_score *= 0.70

    ranked_score = round(max(0.0, min(1.0, ranked_score)), 4)

    updated_breakdown = ScoreBreakdown(
        keyword_score=bd.keyword_score,
        error_code_score=bd.error_code_score,
        symptom_score=bd.symptom_score,
        product_area_score=bd.product_area_score,
        version_compatibility_score=round(version_score, 4),
        semantic_score=bd.semantic_score,
        recency_or_verification_score=verif_score,
        total_score=ranked_score,
    )

    why_matched = _build_why_matched(
        signals,
        candidate,
        version_matched=version_matched,
        version_mismatch=version_mismatch,
        is_unverified=is_unverified,
    )

    action_steps = list(rec.action_steps)
    if version_mismatch:
        action_steps.insert(
            0,
            f"Verify version applicability before acting: ticket is {signals.detected_version or 'unknown'} "
            f"vs precedent {', '.join(rec.affected_versions) or 'unspecified'}",
        )
    if is_unverified:
        action_steps.insert(
            0,
            "Do not treat this unverified/no_response thread as a confirmed fix; validate against verified playbooks",
        )

    match = PrecedentMatch(
        rank=1,
        record=rec,
        score=ranked_score,
        score_breakdown=updated_breakdown,
        why_matched=why_matched,
        version_or_verification_note=ver_note,
        action_steps=action_steps,
        recommended_actions=_select_recommended_actions(
            rec,
            version_mismatch=version_mismatch,
            is_unverified=is_unverified,
        ),
        version_matched=version_matched,
        version_mismatch=version_mismatch,
        is_verified=is_verified,
        needs_verification=needs_verification,
        verification_status=rec.verification_status,
    )
    return match, round(evidence_score, 4)


def _load_diagnostic_playbook() -> PrecedentRecord | None:
    for rec in get_records():
        if rec.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID:
            return rec
    return None


def _assess_novel_issue(
    signals: ExtractedSignals,
    scored_pairs: list[tuple[PrecedentMatch, float]],
) -> NovelIssueGuardrail:
    """Determine if evidence is insufficient/novel and build NovelIssueGuardrail."""
    trigger_conditions: list[str] = []

    if not scored_pairs:
        trigger_conditions.append("No precedent records matched retrieval filters.")
        return NovelIssueGuardrail(
            is_novel_issue=True,
            confidence_level="none",
            novelty_score=1.0,
            reason=(
                "No candidate precedents were retrieved. Do not fabricate a root cause; "
                "collect diagnostic logs via PB-204 and escalate for human engineering review."
            ),
            trigger_conditions=trigger_conditions,
            safe_next_steps=[
                "Follow PB-204 to collect a sanitized diagnostic support bundle",
                "Capture exact product version, environment topology, and minimal reproduction steps",
                "Escalate to engineering without fabricating a root cause or auto-replying",
            ],
            escalation_recommended=True,
            requires_human_review=True,
        )

    top_match, top_evidence = scored_pairs[0]
    best_evidence = max(ev for _, ev in scored_pairs)
    best_error_overlap = max(m.score_breakdown.error_code_score for m, _ in scored_pairs)
    best_area_overlap = max(m.score_breakdown.product_area_score for m, _ in scored_pairs)
    has_confirmed_or_workaround_bug = any(
        m.record.source_type == SourceType.KNOWN_BUG
        and m.score_breakdown.error_code_score > 0.0
        and not m.version_mismatch
        for m, _ in scored_pairs
    )
    has_verified_precedent = any(
        m.is_verified and ev >= 0.35 for m, ev in scored_pairs
    )

    if best_evidence < 0.35:
        trigger_conditions.append(
            f"Best precedent evidence score ({best_evidence:.2f}) is below 0.35 threshold."
        )
    if signals.error_codes and best_error_overlap == 0.0:
        trigger_conditions.append(
            f"Zero overlap with reported error signature(s): {', '.join(signals.error_codes)}."
        )
    if signals.product_area and best_area_overlap == 0.0:
        trigger_conditions.append(
            f"No existing precedent covers product area '{signals.product_area}'."
        )
    if "novel_or_ambiguous" in {k.lower() for k in signals.keywords}:
        trigger_conditions.append("Signal extractor flagged ticket as novel or ambiguous.")
    if not has_confirmed_or_workaround_bug and not has_verified_precedent:
        trigger_conditions.append(
            "No confirmed bug or verified resolution applies cleanly to the ticket version and symptoms."
        )

    is_novel = (
        best_evidence < 0.35
        or (bool(signals.error_codes) and best_error_overlap == 0.0 and best_area_overlap < 0.5)
        or (not has_verified_precedent and best_evidence < 0.45)
    )

    if is_novel:
        novelty_score = round(max(0.55, min(1.0, 1.0 - best_evidence)), 4)
        confidence_level = "none" if best_evidence < 0.15 else "low"
        return NovelIssueGuardrail(
            is_novel_issue=True,
            confidence_level=confidence_level,
            novelty_score=novelty_score,
            reason=(
                "Low precedent confidence and no confirmed matching bug or verified fix. "
                "Fabricating a root cause is strictly prohibited; prioritize diagnostic playbook PB-204."
            ),
            trigger_conditions=trigger_conditions,
            safe_next_steps=[
                "Follow diagnostic playbook PB-204 to collect a sanitized support bundle",
                "Request exact reproduction steps, environment topology, and recent config changes",
                "Escalate findings to engineering for human investigation without fabricating a root cause",
            ],
            escalation_recommended=True,
            requires_human_review=True,
        )

    if top_match.is_verified and (
        top_match.score >= 0.72
        or (top_match.score >= 0.65 and top_match.score_breakdown.error_code_score >= 0.8)
    ):
        confidence_level = "high"
    elif top_match.score >= 0.45:
        confidence_level = "medium"
    else:
        confidence_level = "low"

    return NovelIssueGuardrail(
        is_novel_issue=False,
        confidence_level=confidence_level,
        novelty_score=round(max(0.0, min(0.45, 1.0 - best_evidence)), 4),
        reason=(
            f"Matching precedent evidence found (top match {top_match.record.record_id}, "
            f"score {top_match.score:.2f}); human review still required before customer reply."
        ),
        trigger_conditions=[],
        safe_next_steps=[
            f"Review top precedent {top_match.record.record_id} and verify version/environment fit",
            "Draft customer reply for support engineer approval rather than sending automatically",
        ],
        escalation_recommended=(
            top_match.record.source_type == SourceType.KNOWN_BUG and top_match.version_mismatch
        ),
        requires_human_review=True,
    )


def _promote_diagnostic_playbook(
    signals: ExtractedSignals,
    ranked_matches: list[PrecedentMatch],
    top_k: int,
) -> list[PrecedentMatch]:
    """Ensure diagnostic playbook PB-204 is prioritized at rank 1 for novel issues."""
    existing_idx = next(
        (i for i, m in enumerate(ranked_matches) if m.record.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID),
        None,
    )
    if existing_idx is not None:
        pb_match = ranked_matches.pop(existing_idx)
        floor_score = (ranked_matches[0].score + 0.05) if ranked_matches else 0.45
        promoted_score = round(min(0.55, max(pb_match.score, floor_score)), 4)
        pb_match = pb_match.model_copy(
            update={
                "score": promoted_score,
                "score_breakdown": pb_match.score_breakdown.model_copy(
                    update={"total_score": promoted_score}
                ),
                "why_matched": [
                    "Prioritized by NovelIssueGuardrail for safe diagnostic log collection (PB-204)",
                    *pb_match.why_matched,
                ],
                "version_or_verification_note": (
                    "Diagnostic playbook prioritized for novel/low-confidence issue; "
                    "do not fabricate a root cause."
                ),
            }
        )
    else:
        pb_record = _load_diagnostic_playbook()
        if pb_record is None:
            return ranked_matches[:top_k]
        pb_candidate = RetrievedPrecedent(
            record=pb_record,
            score=0.5,
            score_breakdown=ScoreBreakdown(
                version_compatibility_score=1.0,
                recency_or_verification_score=1.0,
                total_score=0.5,
            ),
            version_matched=bool(signals.detected_version),
            version_mismatch=False,
            component_matched=False,
            mode="fallback",
        )
        pb_match, _ = _score_and_build_match(signals, pb_candidate)
        floor_score = (ranked_matches[0].score + 0.05) if ranked_matches else 0.45
        promoted_score = round(min(0.55, max(pb_match.score, floor_score)), 4)
        pb_match = pb_match.model_copy(
            update={
                "score": promoted_score,
                "score_breakdown": pb_match.score_breakdown.model_copy(
                    update={"total_score": promoted_score}
                ),
                "why_matched": [
                    "Prioritized by NovelIssueGuardrail for safe diagnostic log collection (PB-204)",
                    "No confirmed bug or verified case matched the novel error signature",
                ],
                "version_or_verification_note": (
                    "Diagnostic playbook prioritized for novel/low-confidence issue; "
                    "do not fabricate a root cause."
                ),
            }
        )

    reordered = [pb_match, *ranked_matches]
    return reordered[:top_k]


def rank_precedents(
    signals: ExtractedSignals,
    candidates: Sequence[RetrievedPrecedent],
    *,
    top_k: int = 5,
) -> tuple[list[PrecedentMatch], NovelIssueGuardrail]:
    """Rank retrieved candidates deterministically and evaluate NovelIssueGuardrail."""
    scored_pairs: list[tuple[PrecedentMatch, float]] = [
        _score_and_build_match(signals, candidate) for candidate in candidates
    ]

    scored_pairs.sort(
        key=lambda pair: (
            pair[0].score,
            1 if pair[0].is_verified else 0,
            0 if pair[0].version_mismatch else 1,
            pair[0].record.record_id,
        ),
        reverse=True,
    )

    guardrail = _assess_novel_issue(signals, scored_pairs)
    ranked_matches = [match for match, _ in scored_pairs]

    if guardrail.is_novel_issue:
        ranked_matches = _promote_diagnostic_playbook(signals, ranked_matches, top_k=top_k)
    else:
        ranked_matches = ranked_matches[:top_k]

    final_matches: list[PrecedentMatch] = [
        match.model_copy(update={"rank": idx})
        for idx, match in enumerate(ranked_matches, start=1)
    ]
    return final_matches, guardrail
