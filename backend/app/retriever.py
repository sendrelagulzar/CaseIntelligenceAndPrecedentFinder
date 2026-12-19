"""Multi-source precedent retriever with embedding similarity and deterministic fallback."""

from __future__ import annotations

from dataclasses import dataclass
import math
import os
import re
from typing import Any

from app.models import (
    ExecutionMode,
    ExtractedSignals,
    PrecedentRecord,
    ScoreBreakdown,
    SourceType,
    VerificationStatus,
)
from app.seed_data import get_records

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_TIMEOUT_SECONDS = 8.0

_TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9_.-]{1,}")
_VERSION_TUPLE_PATTERN = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "when",
        "after",
        "before",
        "since",
        "during",
        "on",
        "in",
        "to",
        "of",
        "is",
        "are",
        "was",
        "were",
        "be",
        "by",
        "or",
        "an",
        "as",
        "at",
    }
)

# Read-only cache of static seed embeddings keyed by (embedding_model, record_id).
_EMBEDDING_CACHE: dict[tuple[str, str], tuple[float, ...]] = {}


@dataclass(frozen=True)
class RetrievedPrecedent:
    """Intermediate retrieval candidate carrying deterministic signals and mode."""

    record: PrecedentRecord
    score: float
    score_breakdown: ScoreBreakdown
    version_matched: bool
    version_mismatch: bool
    component_matched: bool
    mode: ExecutionMode


def _tokenize(text: str) -> list[str]:
    return [
        tok
        for tok in _TOKEN_PATTERN.findall(text.lower())
        if tok not in _STOPWORDS and len(tok) > 1
    ]


def _parse_version(version: str | None) -> tuple[int, int, int] | None:
    if not version:
        return None
    match = _VERSION_TUPLE_PATTERN.search(version.strip().lower())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def _versions_match_minor(a: str, b: str) -> bool:
    pa = _parse_version(a)
    pb = _parse_version(b)
    if pa is None or pb is None:
        return a.strip().lower() == b.strip().lower()
    return (pa[0], pa[1]) == (pb[0], pb[1])


def _record_to_text(record: PrecedentRecord) -> str:
    parts = [
        record.record_id,
        record.source_type.value,
        record.title,
        record.summary,
        record.product_area or "",
        " ".join(record.components),
        " ".join(record.error_codes),
        " ".join(record.symptoms),
        " ".join(record.keywords),
        " ".join(record.affected_versions),
        record.root_cause or "",
        record.resolution_or_workaround or "",
    ]
    return "\n".join(part for part in parts if part)


def _signals_to_text(signals: ExtractedSignals) -> str:
    parts = [
        signals.summary,
        signals.product_area or "",
        signals.detected_version or "",
        signals.environment or "",
        " ".join(signals.components),
        " ".join(signals.error_codes),
        " ".join(signals.symptoms),
        " ".join(signals.keywords),
    ]
    return "\n".join(part for part in parts if part)


def _cosine_similarity(vec_a: list[float] | tuple[float, ...], vec_b: list[float] | tuple[float, ...]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def _compute_tfidf_similarities(
    signals: ExtractedSignals, records: list[PrecedentRecord]
) -> dict[str, float]:
    if not records:
        return {}
    doc_tokens: dict[str, list[str]] = {
        rec.record_id: _tokenize(_record_to_text(rec)) for rec in records
    }
    query_tokens = _tokenize(_signals_to_text(signals))
    if not query_tokens:
        return {rec.record_id: 0.0 for rec in records}

    num_docs = len(records)
    df: dict[str, int] = {}
    for tokens in doc_tokens.values():
        for tok in set(tokens):
            df[tok] = df.get(tok, 0) + 1

    def idf(term: str) -> float:
        return math.log((num_docs + 1.0) / (df.get(term, 0) + 1.0)) + 1.0

    def to_vec(tokens: list[str]) -> dict[str, float]:
        tf: dict[str, int] = {}
        for tok in tokens:
            tf[tok] = tf.get(tok, 0) + 1
        total = float(len(tokens) or 1)
        return {tok: (count / total) * idf(tok) for tok, count in tf.items()}

    q_vec = to_vec(query_tokens)
    q_norm = math.sqrt(sum(w * w for w in q_vec.values()))
    if q_norm == 0.0:
        return {rec.record_id: 0.0 for rec in records}

    scores: dict[str, float] = {}
    for rec in records:
        r_vec = to_vec(doc_tokens[rec.record_id])
        r_norm = math.sqrt(sum(w * w for w in r_vec.values()))
        if r_norm == 0.0:
            scores[rec.record_id] = 0.0
            continue
        dot = sum(weight * r_vec.get(tok, 0.0) for tok, weight in q_vec.items())
        scores[rec.record_id] = max(0.0, min(1.0, dot / (q_norm * r_norm)))
    return scores


def _compute_embedding_similarities(
    signals: ExtractedSignals,
    records: list[PrecedentRecord],
    *,
    timeout_seconds: float,
    embedding_model: str,
    force_fallback: bool,
) -> tuple[dict[str, float], ExecutionMode]:
    """Compute semantic similarity via Gemini embeddings, falling back to TF-IDF."""
    fallback_scores = _compute_tfidf_similarities(signals, records)
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if force_fallback or not api_key or not records:
        return fallback_scores, "fallback"

    try:
        from google import genai
        from google.genai import types

        timeout_ms = max(1000, int(timeout_seconds * 1000))
        http_opts = types.HttpOptions(timeout=timeout_ms)
        client = genai.Client(api_key=api_key, http_options=http_opts)

        uncached = [
            rec for rec in records if (embedding_model, rec.record_id) not in _EMBEDDING_CACHE
        ]
        if uncached:
            rec_texts = [_record_to_text(rec) for rec in uncached]
            rec_resp = client.models.embed_content(
                model=embedding_model,
                contents=rec_texts,
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_DOCUMENT",
                    http_options=http_opts,
                ),
            )
            embeddings = getattr(rec_resp, "embeddings", None) or []
            if len(embeddings) != len(uncached):
                return fallback_scores, "fallback"
            for rec, emb in zip(uncached, embeddings):
                values = tuple(float(v) for v in (getattr(emb, "values", None) or []))
                if not values:
                    return fallback_scores, "fallback"
                _EMBEDDING_CACHE[(embedding_model, rec.record_id)] = values

        query_resp = client.models.embed_content(
            model=embedding_model,
            contents=_signals_to_text(signals),
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                http_options=http_opts,
            ),
        )
        query_embeddings = getattr(query_resp, "embeddings", None) or []
        if not query_embeddings:
            return fallback_scores, "fallback"
        query_vec = [float(v) for v in (getattr(query_embeddings[0], "values", None) or [])]
        if not query_vec:
            return fallback_scores, "fallback"

        semantic_scores: dict[str, float] = {}
        for rec in records:
            cached_vec = _EMBEDDING_CACHE.get((embedding_model, rec.record_id))
            if not cached_vec or len(cached_vec) != len(query_vec):
                return fallback_scores, "fallback"
            semantic_scores[rec.record_id] = _cosine_similarity(query_vec, cached_vec)
        return semantic_scores, "live_llm"
    except Exception:
        return fallback_scores, "fallback"


def _set_recall(query_items: set[str], target_items: set[str]) -> float:
    if not query_items or not target_items:
        return 0.0
    overlap = len(query_items & target_items)
    denom = min(len(query_items), len(target_items))
    return overlap / float(denom or 1)


def _evaluate_version(
    signals: ExtractedSignals, record: PrecedentRecord
) -> tuple[float, bool, bool]:
    """Return (version_compatibility_score, version_matched, version_mismatch)."""
    ticket_ver = signals.detected_version
    if not ticket_ver or not record.affected_versions:
        return 0.5, False, False

    matched = any(_versions_match_minor(ticket_ver, ver) for ver in record.affected_versions)
    if matched:
        if record.verification_status == VerificationStatus.STALE_VERSION:
            return 0.4, False, True
        return 1.0, True, False

    parsed_ticket = _parse_version(ticket_ver)
    parsed_fixed = _parse_version(record.fixed_in_version)
    if parsed_ticket and parsed_fixed and parsed_ticket >= parsed_fixed:
        return 0.25, False, True

    return 0.2, False, True


def _matches_explicit_filters(
    record: PrecedentRecord,
    *,
    component_filter: str | None,
    version_filter: str | None,
    status_filter: str | None,
) -> bool:
    if component_filter:
        comp_needle = component_filter.strip().lower()
        haystack = {c.lower() for c in record.components}
        if record.product_area:
            haystack.add(record.product_area.lower())
        if not any(comp_needle in item for item in haystack):
            return False

    if version_filter:
        if not any(_versions_match_minor(version_filter, v) for v in record.affected_versions):
            return False

    if status_filter:
        status_needle = status_filter.strip().lower()
        rec_status = (record.status or "").strip().lower()
        if status_needle not in rec_status:
            return False

    return True


def _score_candidate(
    signals: ExtractedSignals,
    record: PrecedentRecord,
    semantic_score: float,
) -> tuple[float, ScoreBreakdown, bool, bool, bool]:
    query_codes = {c.upper() for c in signals.error_codes}
    record_codes = {c.upper() for c in record.error_codes}
    error_code_score = _set_recall(query_codes, record_codes)

    query_keywords = {k.lower() for k in signals.keywords} | set(
        _tokenize(" ".join(signals.components))
    )
    record_keywords = {k.lower() for k in record.keywords} | set(
        _tokenize(f"{record.title} {' '.join(record.components)}")
    )
    keyword_score = _set_recall(query_keywords, record_keywords)

    query_symptom_tokens = set(_tokenize(" ".join(signals.symptoms)))
    record_symptom_tokens = set(_tokenize(" ".join(record.symptoms) + " " + record.summary))
    symptom_score = _set_recall(query_symptom_tokens, record_symptom_tokens)

    comp_overlap = bool(
        {c.lower() for c in signals.components} & {c.lower() for c in record.components}
    )
    area_match = bool(
        signals.product_area
        and record.product_area
        and signals.product_area.lower() == record.product_area.lower()
    )
    if area_match:
        product_area_score = 1.0
    elif comp_overlap:
        product_area_score = 0.6
    else:
        product_area_score = 0.0

    version_score, version_matched, version_mismatch = _evaluate_version(signals, record)

    if record.verification_status == VerificationStatus.VERIFIED:
        verification_score = 1.0
    elif record.verification_status == VerificationStatus.WORKAROUND_ONLY:
        verification_score = 0.75
    elif record.verification_status == VerificationStatus.STALE_VERSION:
        verification_score = 0.35
    else:
        verification_score = 0.25

    total = (
        0.28 * semantic_score
        + 0.24 * error_code_score
        + 0.16 * keyword_score
        + 0.12 * symptom_score
        + 0.10 * product_area_score
        + 0.05 * version_score
        + 0.05 * verification_score
    )
    total = round(max(0.0, min(1.0, total)), 4)

    breakdown = ScoreBreakdown(
        keyword_score=round(keyword_score, 4),
        error_code_score=round(error_code_score, 4),
        symptom_score=round(symptom_score, 4),
        product_area_score=round(product_area_score, 4),
        version_compatibility_score=round(version_score, 4),
        semantic_score=round(semantic_score, 4),
        recency_or_verification_score=round(verification_score, 4),
        total_score=total,
    )
    return total, breakdown, version_matched, version_mismatch, (area_match or comp_overlap)


def retrieve_precedents(
    signals: ExtractedSignals,
    *,
    include_sources: list[SourceType] | None = None,
    per_source_limit: int = 5,
    total_limit: int | None = None,
    component_filter: str | None = None,
    version_filter: str | None = None,
    status_filter: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    force_fallback: bool = False,
) -> tuple[list[RetrievedPrecedent], ExecutionMode]:
    """Search simultaneously across all requested source types without mutating seed data.

    Returns ``(candidates, mode)`` where ``mode`` is ``"live_llm"`` when embedding
    retrieval succeeded or ``"fallback"`` when deterministic token/TF-IDF retrieval was used.
    """
    target_sources = list(include_sources) if include_sources else list(SourceType)
    allowed_source_set = set(target_sources)

    all_records = get_records()
    filtered_records = [
        rec
        for rec in all_records
        if rec.source_type in allowed_source_set
        and _matches_explicit_filters(
            rec,
            component_filter=component_filter,
            version_filter=version_filter,
            status_filter=status_filter,
        )
    ]

    semantic_scores, mode = _compute_embedding_similarities(
        signals,
        filtered_records,
        timeout_seconds=timeout_seconds,
        embedding_model=embedding_model,
        force_fallback=force_fallback,
    )

    by_source: dict[SourceType, list[RetrievedPrecedent]] = {src: [] for src in target_sources}
    for rec in filtered_records:
        sem_score = semantic_scores.get(rec.record_id, 0.0)
        total, breakdown, v_matched, v_mismatch, comp_matched = _score_candidate(
            signals, rec, sem_score
        )
        by_source[rec.source_type].append(
            RetrievedPrecedent(
                record=rec,
                score=total,
                score_breakdown=breakdown,
                version_matched=v_matched,
                version_mismatch=v_mismatch,
                component_matched=comp_matched,
                mode=mode,
            )
        )

    combined: list[RetrievedPrecedent] = []
    for src in target_sources:
        bucket = sorted(
            by_source[src],
            key=lambda item: (item.score, item.record.record_id),
            reverse=True,
        )
        if per_source_limit > 0:
            bucket = bucket[:per_source_limit]
        combined.extend(bucket)

    combined.sort(key=lambda item: (item.score, item.record.record_id), reverse=True)
    if total_limit is not None and total_limit > 0:
        combined = combined[:total_limit]

    return combined, mode


def retrieve_by_source(
    signals: ExtractedSignals,
    *,
    include_sources: list[SourceType] | None = None,
    per_source_limit: int = 5,
    component_filter: str | None = None,
    version_filter: str | None = None,
    status_filter: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    embedding_model: str = DEFAULT_EMBEDDING_MODEL,
    force_fallback: bool = False,
) -> tuple[dict[SourceType, list[RetrievedPrecedent]], ExecutionMode]:
    """Convenience wrapper returning retrieved candidates grouped by SourceType."""
    target_sources = list(include_sources) if include_sources else list(SourceType)
    candidates, mode = retrieve_precedents(
        signals,
        include_sources=target_sources,
        per_source_limit=per_source_limit,
        component_filter=component_filter,
        version_filter=version_filter,
        status_filter=status_filter,
        timeout_seconds=timeout_seconds,
        embedding_model=embedding_model,
        force_fallback=force_fallback,
    )
    grouped: dict[SourceType, list[RetrievedPrecedent]] = {src: [] for src in target_sources}
    for item in candidates:
        grouped[item.record.source_type].append(item)
    return grouped, mode
