"""Ticket signal extraction using Gemini (google-genai) with deterministic fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from app.models import ExecutionMode, ExtractedSignals, SeverityLevel, TicketInput

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 8.0

_PRODUCT_AREA_RULES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "async-batch-worker",
        (
            "async batch",
            "batch worker",
            "batch-worker",
            "batch job",
            "async_executor",
            "queuepool",
            "connection pool",
            "pg_stat_activity",
            "err_pool_exhausted",
            "pg_timeout_503",
            "worker_conn_leak",
            "err_worker_oom_137",
            "idle-in-transaction",
        ),
        ("batch-worker", "db-pool", "async-executor"),
    ),
    (
        "webhooks",
        (
            "webhook",
            "hmac",
            "err_webhook_hmac_invalid",
            "webhook_401_sig",
            "sig_header",
            "canonicalization",
        ),
        ("webhook-dispatcher", "crypto-signer"),
    ),
    (
        "edge-ingress",
        (
            "err_tls_handshake",
            "ssl_alert_40",
            "tls handshake",
            "mtls",
            "inspection proxy",
            "cipher",
            "intermediate ca",
            "edge-ingress",
            "s_client",
        ),
        ("edge-ingress", "tls-terminator", "nginx-proxy"),
    ),
    (
        "reporting-export",
        (
            "csv export",
            "reporting-export",
            "err_export_truncated",
            "stream_eof_early",
            "100,000 rows",
            "100000 rows",
            "gzip",
            "chunk",
        ),
        ("reporting-export", "stream-writer"),
    ),
    (
        "storage-connector",
        (
            "storage-connector",
            "err_s3_etag_mismatch",
            "kms_checksum_fail",
            "sse-kms",
            "multipart",
            "etag",
            "sigv4",
            "s3 upload",
        ),
        ("storage-connector", "s3-uploader"),
    ),
    (
        "notifications",
        (
            "redis",
            "sentinel",
            "pubsub",
            "err_redis_pubsub_stale",
            "slack alert",
            "notification",
            "resubscribe",
        ),
        ("notifications", "redis-client"),
    ),
    (
        "auth-gateway",
        (
            "oauth",
            "oauth2",
            "sso",
            "saml",
            "err_oauth_state_mismatch",
            "auth_409_conflict",
            "saml_assertion_expired",
            "/authorize",
            "/callback",
            "multi-tab",
            "pinned tab",
        ),
        ("auth-gateway", "session-store"),
    ),
    (
        "rbac-iam",
        (
            "rbac",
            "err_rbac_denied_403",
            "group rename",
            "role binding",
            "permission cache",
        ),
        ("rbac-iam", "policy-cache"),
    ),
    (
        "audit-logging",
        (
            "audit log",
            "audit-logging",
            "err_audit_shard_lock",
            "shard rollover",
            "elasticsearch",
        ),
        ("audit-logging", "index-rotator"),
    ),
    (
        "api-gateway",
        (
            "graphql",
            "err_gql_cursor_500",
            "err_gql_rate_429",
            "pagination cursor",
            "persisted quer",
            "soft-delet",
        ),
        ("api-gateway", "graphql-resolver"),
    ),
    (
        "crypto-hsm-rotator",
        (
            "hsm",
            "pkcs#11",
            "pkcs11",
            "cryptoki",
            "luna",
            "key-rotation",
            "key rotation",
            "err_pkcs11_hsm_segfault",
        ),
        ("crypto-hsm-rotator", "pkcs11-driver"),
    ),
)

_ENVIRONMENT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("aws-eks", "kubernetes / aws-eks"),
    ("eks", "kubernetes / aws-eks"),
    ("kubernetes", "kubernetes / linux"),
    ("sse-kms", "aws / sse-kms"),
    ("govcloud", "govcloud / air-gapped"),
    ("air-gapped", "air-gapped / enterprise"),
    ("fips", "on-prem / fips-proxy"),
    ("inspection proxy", "kubernetes / enterprise-proxy"),
    ("redis-sentinel", "kubernetes / redis-sentinel"),
    ("sentinel", "kubernetes / redis-sentinel"),
    ("on-prem", "on-prem / linux"),
    ("graphql", "cloud / graphql"),
    ("us-east", "cloud / us-east"),
    ("eu-west", "cloud / eu-west"),
)

_RECENT_CHANGE_PATTERN = re.compile(
    r"\b(?:since|after|following|post[- ])\s*"
    r"(?:upgrading|upgrade|rollout|rolling out|deploying|deployment|maintenance|"
    r"migration|failover|renegotiation|renaming|soft[- ]deleting|config change)\b"
    r"[^.!?\n]{0,80}",
    re.IGNORECASE,
)

_ERROR_SIGNATURE_PATTERN = re.compile(
    r"\b(?:ERR_[A-Z0-9_]+|PG_TIMEOUT_\d+|SSL_ALERT_\d+|WEBHOOK_\d+_[A-Z0-9_]+|"
    r"AUTH_\d+_[A-Z0-9_]+|KMS_[A-Z0-9_]+|STREAM_EOF_[A-Z0-9_]+|"
    r"WORKER_[A-Z0-9_]+|SAML_[A-Z0-9_]+|SIGSEGV|OOMKill|QueuePool)\b"
)

_VERSION_PATTERN = re.compile(
    r"(?<!TLS\s)(?<!HTTP/)(?<!PKCS#)(?<!140-)\bv?([1-9]\d*\.\d+(?:\.\d+)?)\b"
)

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
        "our",
        "their",
        "have",
        "has",
        "are",
        "was",
        "were",
        "been",
        "being",
        "they",
        "them",
        "only",
        "also",
        "about",
        "which",
        "where",
        "there",
        "would",
        "should",
        "could",
        "running",
        "cluster",
        "customer",
        "customers",
        "ticket",
        "issue",
        "error",
        "errors",
        "fails",
        "failed",
        "failing",
    }
)


def _dedupe_preserve_order(items: list[str], limit: int | None = None) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if limit is not None and len(result) >= limit:
            break
    return result


def _normalize_version(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    return cleaned if cleaned.lower().startswith("v") else f"v{cleaned}"


def _extract_version(ticket: TicketInput, full_text: str) -> str | None:
    if ticket.product_version:
        return _normalize_version(ticket.product_version)
    matches = _VERSION_PATTERN.findall(full_text)
    if matches:
        best = max(matches, key=lambda v: v.count("."))
        return _normalize_version(best)
    return None


def _extract_error_codes(ticket: TicketInput, full_text: str) -> list[str]:
    found = list(ticket.error_codes)
    found.extend(_ERROR_SIGNATURE_PATTERN.findall(full_text))
    return _dedupe_preserve_order(found, limit=15)


def _infer_area_and_components(
    ticket: TicketInput, full_text_lower: str
) -> tuple[str | None, list[str]]:
    best_area: str | None = ticket.product_area
    best_score = 0
    matched_components: list[str] = []

    for area, triggers, comps in _PRODUCT_AREA_RULES:
        hits = sum(1 for trigger in triggers if trigger in full_text_lower)
        if ticket.product_area and ticket.product_area.lower() == area.lower():
            hits += 3
        if hits > 0:
            matched_components.extend(comps)
        if hits > best_score:
            best_score = hits
            if not ticket.product_area:
                best_area = area

    return best_area, _dedupe_preserve_order(matched_components, limit=8)


def _infer_environment(ticket: TicketInput, full_text_lower: str) -> str | None:
    if ticket.environment:
        return ticket.environment
    for needle, env_label in _ENVIRONMENT_KEYWORDS:
        if needle in full_text_lower:
            return env_label
    return None


def _extract_symptoms(ticket: TicketInput) -> list[str]:
    symptom_verbs = (
        "fail",
        "hang",
        "stall",
        "timeout",
        "truncat",
        "reject",
        "mismatch",
        "segfault",
        "crash",
        "drop",
        "delay",
        "queue",
        "exhaust",
        "oom",
        "500",
        "503",
        "401",
        "403",
        "409",
        "429",
    )
    candidates: list[str] = [ticket.subject]
    for sentence in re.split(r"[.;\n]+", ticket.description):
        s = sentence.strip()
        if len(s) >= 12 and any(verb in s.lower() for verb in symptom_verbs):
            candidates.append(s[:180])
    return _dedupe_preserve_order(candidates, limit=6)


def _infer_severity(
    ticket: TicketInput, full_text_lower: str, error_codes: list[str]
) -> SeverityLevel:
    if ticket.reported_severity is not None:
        return ticket.reported_severity
    joined_codes = " ".join(error_codes).lower()
    if any(
        tok in full_text_lower or tok in joined_codes
        for tok in ("sigsegv", "segfault", "pool_exhausted", "oom", "outage", "critical")
    ):
        return SeverityLevel.CRITICAL
    if any(
        tok in full_text_lower or tok in joined_codes
        for tok in ("503", "401", "tls", "handshake", "etag", "failover", "timeout")
    ):
        return SeverityLevel.HIGH
    if any(tok in full_text_lower for tok in ("minor", "cosmetic", "typo")):
        return SeverityLevel.LOW
    return SeverityLevel.MEDIUM


def _extract_deterministic_signals(
    ticket: TicketInput, mode: ExecutionMode = "fallback"
) -> ExtractedSignals:
    """Extract structured diagnostic signals deterministically using regex and keyword rules."""
    parts = [ticket.subject, ticket.description]
    if ticket.error_logs:
        parts.append(ticket.error_logs)
    if ticket.tags:
        parts.append(" ".join(ticket.tags))
    full_text = "\n".join(parts)
    full_text_lower = full_text.lower()

    detected_version = _extract_version(ticket, full_text)
    error_codes = _extract_error_codes(ticket, full_text)
    product_area, components = _infer_area_and_components(ticket, full_text_lower)
    environment = _infer_environment(ticket, full_text_lower)
    symptoms = _extract_symptoms(ticket)
    severity = _infer_severity(ticket, full_text_lower, error_codes)

    recent_change_matches = _RECENT_CHANGE_PATTERN.findall(full_text)
    is_novel_or_ambiguous = (
        product_area is None
        or product_area == "crypto-hsm-rotator"
        or (len(ticket.description) < 40 and not error_codes)
    )

    tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{2,}", full_text_lower)
    keyword_pool: list[str] = list(ticket.tags)
    keyword_pool.extend(components)
    keyword_pool.extend(code.lower() for code in error_codes)
    if detected_version:
        keyword_pool.append(detected_version.lower())
    if recent_change_matches:
        keyword_pool.append("recent_change")
    if is_novel_or_ambiguous:
        keyword_pool.append("novel_or_ambiguous")
    keyword_pool.extend(tok for tok in tokens if tok not in _STOPWORDS and not tok.isdigit())
    keywords = _dedupe_preserve_order(keyword_pool, limit=25)

    summary_parts = [ticket.subject.strip()]
    if recent_change_matches:
        summary_parts.append(f"Recent change: {recent_change_matches[0].strip()}")
    if detected_version:
        summary_parts.append(f"Version: {detected_version}")
    summary = " | ".join(summary_parts)[:1000]

    return ExtractedSignals(
        summary=summary,
        product_area=product_area,
        detected_version=detected_version,
        environment=environment,
        error_codes=error_codes,
        symptoms=symptoms,
        keywords=keywords,
        components=components,
        suspected_severity=severity,
        extraction_mode=mode,
    )


def _build_gemini_prompt(ticket: TicketInput) -> str:
    payload: dict[str, Any] = {
        "ticket_id": ticket.ticket_id,
        "subject": ticket.subject,
        "description": ticket.description,
        "product_area": ticket.product_area,
        "product_version": ticket.product_version,
        "environment": ticket.environment,
        "error_logs": (ticket.error_logs or "")[:3000],
        "error_codes": ticket.error_codes,
        "reported_severity": ticket.reported_severity.value if ticket.reported_severity else None,
        "tags": ticket.tags,
    }
    return (
        "Extract structured support triage signals from this ticket into the JSON schema.\n"
        "Preserve exact error codes, detected product version, components, environment, symptoms, "
        "recent changes (summarize in summary and tag 'recent_change' in keywords if present), "
        "and novelty/ambiguity indicators ('novel_or_ambiguous' in keywords if unfamiliar).\n"
        f"Ticket JSON:\n{json.dumps(payload, ensure_ascii=True)}"
    )


def extract_signals(
    ticket: TicketInput,
    *,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    model_name: str = DEFAULT_GEMINI_MODEL,
    force_fallback: bool = False,
) -> ExtractedSignals:
    """Extract structured diagnostic signals via google-genai with deterministic fallback.

    Returns an ``ExtractedSignals`` instance whose ``extraction_mode`` is ``"live_llm"``
    when Gemini responds cleanly within ``timeout_seconds``, or ``"fallback"`` when no API key
    is configured, ``force_fallback`` is True, or an API/timeout/parsing error occurs.
    """
    baseline = _extract_deterministic_signals(ticket, mode="fallback")
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()

    if force_fallback or not api_key:
        return baseline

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
            contents=_build_gemini_prompt(ticket),
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=ExtractedSignals,
            ),
        )

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            return baseline

        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            return baseline

        merged_error_codes = _dedupe_preserve_order(
            baseline.error_codes + list(parsed.get("error_codes") or []),
            limit=15,
        )
        merged_symptoms = _dedupe_preserve_order(
            list(parsed.get("symptoms") or []) + baseline.symptoms,
            limit=8,
        )
        merged_components = _dedupe_preserve_order(
            list(parsed.get("components") or []) + baseline.components,
            limit=10,
        )
        merged_keywords = _dedupe_preserve_order(
            list(parsed.get("keywords") or []) + baseline.keywords,
            limit=25,
        )

        return ExtractedSignals(
            summary=(parsed.get("summary") or baseline.summary)[:1000],
            product_area=ticket.product_area or parsed.get("product_area") or baseline.product_area,
            detected_version=_normalize_version(parsed.get("detected_version"))
            or baseline.detected_version,
            environment=ticket.environment or parsed.get("environment") or baseline.environment,
            error_codes=merged_error_codes,
            symptoms=merged_symptoms,
            keywords=merged_keywords,
            components=merged_components,
            suspected_severity=ticket.reported_severity
            or parsed.get("suspected_severity")
            or baseline.suspected_severity,
            extraction_mode="live_llm",
        )
    except Exception:
        return baseline
