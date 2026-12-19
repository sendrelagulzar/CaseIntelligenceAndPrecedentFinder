"""Grounded synthesis of scannable triage guidance with deterministic template fallback."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
from typing import Any, Sequence

from app.models import (
    ExecutionMode,
    ExtractedSignals,
    FORBIDDEN_ACTION_IDENTIFIERS,
    NovelIssueGuardrail,
    PrecedentMatch,
    SourceType,
    TicketInput,
    VerificationStatus,
)
from app.ranker import NOVEL_DIAGNOSTIC_PLAYBOOK_ID

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 8.0

_RECORD_ID_CITATION_PATTERN = re.compile(
    r"\b(?:BUG|PB|CASE|HIST|JIRA-BUG|KB-PB|ZD)-\d+\b",
    re.IGNORECASE,
)

_FORBIDDEN_AUTO_PATTERN = re.compile(
    r"(?<!never\s)(?<!do\snot\s)(?<!don't\s)(?<!no\s)"
    r"\b(?:auto[-_\s]?(?:send|reply|close|mutate)|automatically\s+(?:send|reply|close|mutate))\b",
    re.IGNORECASE,
)

_FABRICATED_ROOT_CAUSE_PATTERN = re.compile(
    r"\b(?:confirmed root cause is|definitely caused by|known root cause is|permanent fix is)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SynthesisResult:
    """Grounded guidance output aligned with TriageResponse fields in app.models."""

    matches: list[PrecedentMatch]
    novel_issue_guardrail: NovelIssueGuardrail
    recommended_next_steps: list[str]
    draft_internal_note: str
    draft_customer_reply: str
    mode: ExecutionMode


def _dedupe_steps(steps: list[str], limit: int = 5) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for step in steps:
        item = step.strip()
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
        if len(cleaned) >= limit:
            break
    return cleaned


def _is_step_safe(step: str) -> bool:
    norm = step.strip().lower()
    if norm in FORBIDDEN_ACTION_IDENTIFIERS:
        return False
    if _FORBIDDEN_AUTO_PATTERN.search(step):
        return False
    return True


def _format_why_matched(
    signals: ExtractedSignals,
    match: PrecedentMatch,
    *,
    is_novel_issue: bool,
) -> list[str]:
    rec = match.record
    bd = match.score_breakdown
    bullets: list[str] = []

    if is_novel_issue and rec.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID:
        bullets.append(
            f"{rec.record_id} prioritized by NovelIssueGuardrail for safe diagnostic log collection"
        )

    matched_codes = sorted(
        {c.upper() for c in signals.error_codes} & {c.upper() for c in rec.error_codes}
    )
    if matched_codes:
        bullets.append(f"Error code match: {', '.join(matched_codes)}")

    if bd.product_area_score >= 0.9 and rec.product_area:
        bullets.append(f"Product area match: {rec.product_area}")
    else:
        matched_comps = sorted(
            {c.lower() for c in signals.components} & {c.lower() for c in rec.components}
        )
        if matched_comps:
            bullets.append(f"Component match: {', '.join(matched_comps)}")

    if bd.symptom_score >= 0.2 or bd.keyword_score >= 0.2:
        bullets.append(
            f"Signal overlap (symptom {bd.symptom_score:.2f}, keyword {bd.keyword_score:.2f}, "
            f"semantic {bd.semantic_score:.2f})"
        )

    if rec.source_type == SourceType.ACTIVE_CASE:
        bullets.append(f"Active peer case ({rec.record_id}, status: {rec.status or 'open'})")
    elif rec.source_type == SourceType.KNOWN_BUG:
        bullets.append(f"Known bug {rec.record_id} ({rec.status or 'tracked'})")
    elif rec.source_type == SourceType.PLAYBOOK:
        bullets.append(f"Playbook {rec.record_id}")
    elif rec.source_type == SourceType.HISTORICAL_CASE:
        bullets.append(f"Historical case {rec.record_id} ({rec.status or 'closed'})")

    if match.version_matched and signals.detected_version:
        bullets.append(f"Version aligned with {signals.detected_version}")
    elif match.version_mismatch:
        bullets.append(
            f"Version mismatch: ticket {signals.detected_version or 'unknown'} vs "
            f"{', '.join(rec.affected_versions) or 'unspecified'}"
        )

    if not match.is_verified and (
        match.verification_status == VerificationStatus.UNVERIFIED
        or "no_response" in (rec.status or "").lower()
    ):
        bullets.append("Demoted: unverified / no_response historical thread")

    return _dedupe_steps(bullets or list(match.why_matched), limit=5)


def _format_version_or_verification_note(
    signals: ExtractedSignals,
    match: PrecedentMatch,
    *,
    is_novel_issue: bool,
) -> str:
    rec = match.record
    ticket_ver = signals.detected_version or "unspecified"
    rec_vers = ", ".join(rec.affected_versions) if rec.affected_versions else "unspecified"

    if is_novel_issue and rec.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID:
        return (
            f"Diagnostic-only match ({rec.record_id}): no confirmed bug or root cause applies to "
            f"{ticket_ver}; collect diagnostics before escalating."
        )[:1000]

    parts: list[str] = []
    if match.version_mismatch:
        fixed_note = f" (fixed in {rec.fixed_in_version})" if rec.fixed_in_version else ""
        parts.append(
            f"Version mismatch: ticket is {ticket_ver}, while {rec.record_id} targets {rec_vers}{fixed_note}."
        )
    elif match.version_matched:
        parts.append(f"Version aligned: {rec.record_id} applies to {ticket_ver}.")
    else:
        parts.append(f"Version context: {rec.record_id} covers {rec_vers} (ticket: {ticket_ver}).")

    if (
        rec.verification_status == VerificationStatus.UNVERIFIED
        or "no_response" in (rec.status or "").lower()
    ):
        parts.append("Unverified / closed_no_response: do not rely on this as a confirmed fix.")
    elif rec.verification_status == VerificationStatus.WORKAROUND_ONLY:
        parts.append("Workaround only: permanent fix pending engineering release.")
    elif rec.verification_status == VerificationStatus.STALE_VERSION:
        parts.append("Stale legacy version guidance: verify before recommending.")
    elif match.is_verified:
        parts.append("Verified precedent.")

    return " ".join(parts)[:1000]


def _format_action_steps(
    signals: ExtractedSignals,
    match: PrecedentMatch,
    *,
    is_novel_issue: bool,
) -> list[str]:
    rec = match.record
    steps: list[str] = []

    if is_novel_issue and rec.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID:
        steps.extend(rec.action_steps)
        return _dedupe_steps([s for s in steps if _is_step_safe(s)], limit=5)

    if match.version_mismatch:
        steps.append(
            f"Verify version applicability first (ticket {signals.detected_version or 'unspecified'} "
            f"vs {rec.record_id} {', '.join(rec.affected_versions) or 'unspecified'})"
        )
    if (
        rec.verification_status == VerificationStatus.UNVERIFIED
        or "no_response" in (rec.status or "").lower()
    ):
        steps.append(
            f"Treat {rec.record_id} as unconfirmed ({rec.status or 'unverified'}) and cross-check verified playbooks"
        )

    for step in rec.action_steps:
        if _is_step_safe(step):
            steps.append(step)

    if not steps and rec.resolution_or_workaround and _is_step_safe(rec.resolution_or_workaround):
        steps.append(f"Review documented guidance from {rec.record_id}: {rec.resolution_or_workaround}")

    if not steps:
        steps.append(f"Review {rec.record_id} details and collect logs before drafting customer reply")

    return _dedupe_steps(steps, limit=5)


def _synthesize_fallback(
    ticket: TicketInput,
    signals: ExtractedSignals,
    matches: Sequence[PrecedentMatch],
    guardrail: NovelIssueGuardrail,
) -> SynthesisResult:
    """Build deterministic, strictly grounded guidance from ranked matches and guardrail state."""
    synthesized_matches: list[PrecedentMatch] = []
    for match in matches:
        why = _format_why_matched(signals, match, is_novel_issue=guardrail.is_novel_issue)
        note = _format_version_or_verification_note(
            signals, match, is_novel_issue=guardrail.is_novel_issue
        )
        steps = _format_action_steps(signals, match, is_novel_issue=guardrail.is_novel_issue)
        synthesized_matches.append(
            match.model_copy(
                update={
                    "why_matched": why,
                    "version_or_verification_note": note,
                    "action_steps": steps,
                }
            )
        )

    if guardrail.is_novel_issue:
        cited_pb = next(
            (m.record.record_id for m in synthesized_matches if m.record.record_id == NOVEL_DIAGNOSTIC_PLAYBOOK_ID),
            None,
        )
        pb_label = cited_pb or "diagnostic log-collection playbook"
        next_steps = _dedupe_steps(
            [
                f"Follow {pb_label} to collect a sanitized diagnostic bundle and exact environment metadata",
                "Capture minimal reproduction steps and correlation IDs without guessing an unverified root cause",
                "Escalate to engineering for human investigation (do not auto-reply or mutate bug trackers)",
            ],
            limit=5,
        )
        triggers = "; ".join(guardrail.trigger_conditions) or "Low precedent confidence"
        internal_note = (
            f"[NOVEL / LOW-CONFIDENCE GUARDRAIL ACTIVE | confidence={guardrail.confidence_level}] "
            f"Ticket '{ticket.subject}' ({signals.detected_version or 'version unspecified'}) "
            f"has no confirmed matching bug or verified fix ({triggers}). "
            f"Prioritizing {pb_label} for diagnostic data collection. Root cause is NOT established."
        )[:4000]
        customer_reply = (
            "Hello,\n\n"
            f"Thank you for reporting '{ticket.subject}'. We are actively investigating this behavior "
            f"on {signals.detected_version or 'your deployment'}. Because this issue does not match a "
            "confirmed known pattern yet, could you please share a sanitized diagnostic support bundle "
            "(logs from the past 2 hours), your exact deployment topology, and any recent configuration changes?\n\n"
            "Once reviewed by our engineering team, we will follow up with next steps.\n"
            "[Draft only — requires support engineer review before sending]"
        )[:4000]
        updated_guardrail = guardrail.model_copy(update={"safe_next_steps": next_steps})
        return SynthesisResult(
            matches=synthesized_matches,
            novel_issue_guardrail=updated_guardrail,
            recommended_next_steps=next_steps,
            draft_internal_note=internal_note,
            draft_customer_reply=customer_reply,
            mode="fallback",
        )

    if not synthesized_matches:
        fallback_steps = [
            "Collect diagnostic logs and exact product version before escalating",
            "Draft customer reply requesting reproduction details for human review",
        ]
        return SynthesisResult(
            matches=[],
            novel_issue_guardrail=guardrail,
            recommended_next_steps=fallback_steps,
            draft_internal_note=f"No precedent candidates supplied for '{ticket.subject}'.",
            draft_customer_reply=(
                f"Hello, we are reviewing '{ticket.subject}' and will follow up once logs are inspected. "
                "[Draft only — requires support engineer review before sending]"
            ),
            mode="fallback",
        )

    top = synthesized_matches[0]
    cited_ids = ", ".join(m.record.record_id for m in synthesized_matches[:3])
    peer_ids = [
        m.record.record_id
        for m in synthesized_matches
        if m.record.source_type == SourceType.ACTIVE_CASE
    ]
    next_steps = list(top.action_steps)
    if peer_ids:
        next_steps.append(f"Cross-reference active peer case(s): {', '.join(peer_ids[:3])}")
    next_steps.append("Review and edit the draft customer reply manually before sending")
    next_steps = _dedupe_steps([s for s in next_steps if _is_step_safe(s)], limit=5)

    workaround_line = top.record.resolution_or_workaround or "See cited precedent action steps."
    internal_note = (
        f"Top precedent: {top.record.record_id} ({top.record.source_type.value}, score={top.score:.2f}). "
        f"Also reviewed: {cited_ids}. "
        f"{top.version_or_verification_note} "
        f"Guidance: {workaround_line}"
    )[:4000]

    if top.version_mismatch or not top.is_verified:
        customer_reply = (
            "Hello,\n\n"
            f"Thank you for reaching out regarding '{ticket.subject}'. We are reviewing your environment "
            f"({signals.detected_version or 'version unspecified'}) and verifying whether related observations "
            "apply to your release. Before making configuration changes, could you share recent logs and confirm "
            "your exact build version?\n\n"
            "[Draft only — requires support engineer review before sending]"
        )[:4000]
    else:
        customer_reply = (
            "Hello,\n\n"
            f"Thank you for reporting '{ticket.subject}'. Based on our investigation for "
            f"{signals.detected_version or 'your release'}, we have identified a matching precedent "
            f"({top.record.record_id}): {workaround_line}\n\n"
            "Please let us know if you would like assistance validating these steps or if you can share "
            "updated logs after testing.\n"
            "[Draft only — requires support engineer review before sending]"
        )[:4000]

    return SynthesisResult(
        matches=synthesized_matches,
        novel_issue_guardrail=guardrail,
        recommended_next_steps=next_steps,
        draft_internal_note=internal_note,
        draft_customer_reply=customer_reply,
        mode="fallback",
    )


def _citations_are_grounded(
    texts: list[str],
    allowed_ids: set[str],
) -> bool:
    """Ensure every cited record ID in LLM text exists in the provided candidates."""
    for text in texts:
        for match in _RECORD_ID_CITATION_PATTERN.findall(text):
            if match.upper() not in allowed_ids:
                return False
    return True


def _build_llm_prompt(
    ticket: TicketInput,
    signals: ExtractedSignals,
    matches: Sequence[PrecedentMatch],
    guardrail: NovelIssueGuardrail,
) -> str:
    candidate_context = [
        {
            "record_id": m.record.record_id,
            "external_ref": m.record.external_ref,
            "source_type": m.record.source_type.value,
            "title": m.record.title,
            "score": m.score,
            "affected_versions": m.record.affected_versions,
            "fixed_in_version": m.record.fixed_in_version,
            "status": m.record.status,
            "verification_status": m.verification_status.value,
            "version_matched": m.version_matched,
            "version_mismatch": m.version_mismatch,
            "is_verified": m.is_verified,
            "error_codes": m.record.error_codes,
            "resolution_or_workaround": m.record.resolution_or_workaround,
            "action_steps": m.record.action_steps,
        }
        for m in matches
    ]
    payload: dict[str, Any] = {
        "ticket": {
            "subject": ticket.subject,
            "product_area": signals.product_area,
            "detected_version": signals.detected_version,
            "error_codes": signals.error_codes,
            "symptoms": signals.symptoms,
        },
        "novel_issue_guardrail": {
            "is_novel_issue": guardrail.is_novel_issue,
            "confidence_level": guardrail.confidence_level,
            "reason": guardrail.reason,
        },
        "candidates": candidate_context,
    }
    return (
        "Synthesize concise, scannable support guidance strictly grounded in the JSON below.\n"
        "Rules:\n"
        "1. ONLY cite record_ids present in candidates.\n"
        "2. Never propose auto-sending customer replies or auto-closing/mutating bugs.\n"
        "3. If is_novel_issue is true, focus strictly on diagnostic log collection (e.g. PB-204) "
        "and DO NOT fabricate or claim a confirmed root cause.\n"
        "Return JSON with keys:\n"
        '- "match_updates": list of {"record_id", "why_matched": [str], '
        '"version_or_verification_note": str, "action_steps": [str]}\n'
        '- "recommended_next_steps": [str]\n'
        '- "draft_internal_note": str\n'
        '- "draft_customer_reply": str\n\n'
        f"Input JSON:\n{json.dumps(payload, ensure_ascii=True)}"
    )


def synthesize_guidance(
    ticket: TicketInput,
    signals: ExtractedSignals,
    matches: Sequence[PrecedentMatch],
    guardrail: NovelIssueGuardrail,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    model_name: str = DEFAULT_GEMINI_MODEL,
    force_fallback: bool = False,
) -> SynthesisResult:
    """Synthesize scannable grounded guidance with Gemini and deterministic template fallback."""
    fallback_result = _synthesize_fallback(ticket, signals, matches, guardrail)
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()

    if force_fallback or not api_key or not matches:
        return fallback_result

    allowed_ids: set[str] = set()
    for m in matches:
        allowed_ids.add(m.record.record_id.upper())
        if m.record.external_ref:
            allowed_ids.add(m.record.external_ref.upper())

    try:
        from google import genai
        from google.genai import types

        timeout_ms = max(1000, int(timeout_seconds * 1000))
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        response = client.models.generate_content(
            model=model_name,
            contents=_build_llm_prompt(ticket, signals, matches, guardrail),
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            return fallback_result
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            return fallback_result

        updates_by_id: dict[str, dict[str, Any]] = {}
        for item in parsed.get("match_updates") or []:
            if isinstance(item, dict) and isinstance(item.get("record_id"), str):
                rid = item["record_id"].strip().upper()
                if rid not in allowed_ids:
                    return fallback_result
                updates_by_id[rid] = item

        updated_matches: list[PrecedentMatch] = []
        texts_to_check: list[str] = []
        for fb_match in fallback_result.matches:
            rid_upper = fb_match.record.record_id.upper()
            upd = updates_by_id.get(rid_upper)
            if not upd:
                updated_matches.append(fb_match)
                continue

            why_list = _dedupe_steps(
                [str(x) for x in (upd.get("why_matched") or fb_match.why_matched)], limit=5
            )
            note_str = str(
                upd.get("version_or_verification_note") or fb_match.version_or_verification_note
            ).strip()[:1000]
            steps_list = _dedupe_steps(
                [str(x) for x in (upd.get("action_steps") or fb_match.action_steps)], limit=5
            )
            if not why_list or not note_str or not steps_list:
                return fallback_result
            if not all(_is_step_safe(s) for s in steps_list):
                return fallback_result

            texts_to_check.extend(why_list)
            texts_to_check.append(note_str)
            texts_to_check.extend(steps_list)

            updated_matches.append(
                fb_match.model_copy(
                    update={
                        "why_matched": why_list,
                        "version_or_verification_note": note_str,
                        "action_steps": steps_list,
                    }
                )
            )

        rec_steps = _dedupe_steps(
            [str(x) for x in (parsed.get("recommended_next_steps") or fallback_result.recommended_next_steps)],
            limit=5,
        )
        internal_note = str(
            parsed.get("draft_internal_note") or fallback_result.draft_internal_note
        ).strip()[:4000]
        customer_reply = str(
            parsed.get("draft_customer_reply") or fallback_result.draft_customer_reply
        ).strip()[:4000]

        if not rec_steps or not internal_note or not customer_reply:
            return fallback_result
        if not all(_is_step_safe(s) for s in rec_steps):
            return fallback_result

        texts_to_check.extend(rec_steps)
        texts_to_check.extend([internal_note, customer_reply])

        if not _citations_are_grounded(texts_to_check, allowed_ids):
            return fallback_result

        if guardrail.is_novel_issue:
            combined_novel_text = " ".join(texts_to_check)
            if _FABRICATED_ROOT_CAUSE_PATTERN.search(combined_novel_text):
                return fallback_result
            if not any(
                kw in combined_novel_text.lower()
                for kw in ("diagnostic", "log", "bundle", "reproduc", "pb-204")
            ):
                return fallback_result

        updated_guardrail = (
            guardrail.model_copy(update={"safe_next_steps": rec_steps})
            if guardrail.is_novel_issue
            else guardrail
        )
        return SynthesisResult(
            matches=updated_matches,
            novel_issue_guardrail=updated_guardrail,
            recommended_next_steps=rec_steps,
            draft_internal_note=internal_note,
            draft_customer_reply=customer_reply,
            mode="live_llm",
        )
    except Exception:
        return fallback_result
