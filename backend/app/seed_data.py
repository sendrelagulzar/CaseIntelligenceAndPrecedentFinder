"""Immutable seed dataset of precedent records and demo triage scenarios."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from app.models import (
    PrecedentRecord,
    SeverityLevel,
    SourceType,
    TicketInput,
    VerificationStatus,
)


def _utc(year: int, month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    """Build a timezone-aware UTC datetime for seed metadata."""
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


RECORDS: tuple[PrecedentRecord, ...] = (
    # ------------------------------------------------------------------
    # Known Bugs (10)
    # ------------------------------------------------------------------
    PrecedentRecord(
        record_id="BUG-3312",
        source_type=SourceType.KNOWN_BUG,
        title="v4.2 async batch worker connection pool exhaustion under concurrent job spikes",
        summary=(
            "In v4.2 releases, the async batch dispatcher acquires SQLAlchemy pool connections "
            "before awaiting downstream webhook callbacks, exhausting the DB connection pool "
            "and stalling batch workers during concurrent job bursts."
        ),
        product_area="async-batch-worker",
        affected_versions=["v4.2", "v4.2.0", "v4.2.1"],
        fixed_in_version="v4.3",
        environment="kubernetes / linux",
        error_codes=["ERR_POOL_EXHAUSTED", "PG_TIMEOUT_503", "WORKER_CONN_LEAK"],
        symptoms=[
            "async batch jobs hang after 15 minutes",
            "connection pool exhausted during batch burst",
            "worker pods stuck waiting for database connection",
            "elevated 503 queue timeouts on async batch endpoints",
        ],
        keywords=[
            "async",
            "batch",
            "worker",
            "connection",
            "pool",
            "exhaustion",
            "timeout",
            "leak",
            "v4.2",
        ],
        components=["batch-worker", "db-pool", "async-executor"],
        root_cause=(
            "Unbounded coroutine fan-out holds DB session checkouts across external HTTP awaits "
            "instead of releasing sessions prior to I/O."
        ),
        resolution_or_workaround=(
            "Upgrade to v4.3 or apply PB-109 mitigation: cap WORKER_MAX_CONCURRENCY=8, "
            "set DB_POOL_RECYCLE=300, and roll worker pods."
        ),
        action_steps=[
            "Confirm cluster is running v4.2.x and inspect pool saturation metrics",
            "Reference BUG-3312 read-only on the support ticket without modifying Jira state",
            "Follow playbook PB-109 to cap async batch worker concurrency and recycle leaked connections",
            "Draft customer reply outlining the temporary mitigation and v4.3 upgrade path",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 20, 16, 0),
        updated_at=_utc(2026, 11, 20, 16, 0),
        status="fixed_in_v4.3",
        external_ref="JIRA-BUG-3312",
        owner_team="Core Batch Runtime",
        severity=SeverityLevel.CRITICAL,
    ),
    PrecedentRecord(
        record_id="BUG-3189",
        source_type=SourceType.KNOWN_BUG,
        title="OAuth2 state mismatch during concurrent multi-tab SSO login",
        summary=(
            "Users opening multiple browser tabs simultaneously overwrite the single-value "
            "OAuth2 state cookie, triggering ERR_OAUTH_STATE_MISMATCH on callback."
        ),
        product_area="auth-gateway",
        affected_versions=["v4.0", "v4.1", "v4.2"],
        fixed_in_version="v4.3",
        environment="kubernetes / browser-sso",
        error_codes=["ERR_OAUTH_STATE_MISMATCH", "AUTH_409_CONFLICT"],
        symptoms=[
            "sso login loop across multiple tabs",
            "oauth callback rejected with state mismatch",
            "intermittent 409 conflict on idp redirect",
        ],
        keywords=["oauth2", "sso", "multi-tab", "state", "cookie", "login", "redirect"],
        components=["auth-gateway", "session-store"],
        root_cause="Single-slot OAuth state cookie gets overwritten when parallel tabs initiate /authorize.",
        resolution_or_workaround="Enable Redis-backed keyed OAuth state store per PB-112 or upgrade to v4.3.",
        action_steps=[
            "Check auth-gateway logs for ERR_OAUTH_STATE_MISMATCH correlation IDs",
            "Apply Redis keyed state store setting from PB-112",
            "Draft customer reply explaining multi-tab workaround and v4.3 fix",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 5, 10, 30),
        updated_at=_utc(2026, 11, 5, 10, 30),
        status="fixed_in_v4.3",
        external_ref="JIRA-BUG-3189",
        owner_team="Identity Platform",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="BUG-2940",
        source_type=SourceType.KNOWN_BUG,
        title="v3.8 legacy TLS 1.2 cipher negotiation failure behind FIPS proxies",
        summary=(
            "Legacy v3.8 ingress controller defaults to deprecated RSA key exchange ciphers "
            "rejected by strict FIPS TLS inspection proxies."
        ),
        product_area="edge-ingress",
        affected_versions=["v3.8", "v3.9"],
        fixed_in_version="v4.0",
        environment="on-prem / fips-proxy",
        error_codes=["ERR_TLS_HANDSHAKE", "SSL_ALERT_40"],
        symptoms=[
            "tls handshake fails with alert 40",
            "fips proxy drops ingress connection",
            "ssl negotiation timeout on v3.8",
        ],
        keywords=["tls", "handshake", "fips", "cipher", "ingress", "proxy", "v3.8", "ssl"],
        components=["edge-ingress", "nginx-proxy"],
        root_cause="v3.8 cipher list omits ECDHE-ECDSA suites required by modern FIPS 140-3 proxies.",
        resolution_or_workaround="Upgrade past v3.8 or override legacy cipher list in v3.8 ingress template.",
        action_steps=[
            "Verify whether tenant is still on legacy v3.8 before recommending v3.8 cipher overrides",
            "Note that v3.8 cipher templates are deprecated in v4.2 and v4.3",
            "Escalate to platform migration team if tenant remains on EOL v3.8",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2025, 9, 14, 9, 0),
        updated_at=_utc(2025, 9, 14, 9, 0),
        status="fixed_in_v4.0",
        external_ref="JIRA-BUG-2940",
        owner_team="Edge Networking",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="BUG-3345",
        source_type=SourceType.KNOWN_BUG,
        title="Webhook HMAC signature validation fails on escaped Unicode payloads",
        summary=(
            "Outbound webhook signer canonicalizes JSON with ensure_ascii=True while the receiver "
            "validator hashes raw UTF-8 bytes, causing HMAC mismatches on emoji and non-ASCII text."
        ),
        product_area="webhooks",
        affected_versions=["v4.2", "v4.3"],
        fixed_in_version=None,
        environment="multi-region / cloud",
        error_codes=["ERR_WEBHOOK_HMAC_INVALID", "WEBHOOK_401_SIG"],
        symptoms=[
            "webhook hmac signature mismatch",
            "401 invalid signature on payloads with unicode or emoji",
            "webhook retries piling up on non-ascii customer names",
        ],
        keywords=["webhook", "hmac", "signature", "unicode", "utf8", "401", "v4.3", "mismatch"],
        components=["webhook-dispatcher", "crypto-signer"],
        root_cause="Mismatch between JSON canonicalization flags in signer and verification middleware.",
        resolution_or_workaround=(
            "Advise webhook consumers to verify against the raw HTTP request body before JSON parsing "
            "while engineering prepares the signer patch."
        ),
        action_steps=[
            "Confirm payload contains non-ASCII or escaped Unicode sequences",
            "Link active peer cases experiencing the same v4.3 webhook signature regression",
            "Draft customer reply advising raw-body HMAC verification workaround",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 12, 1, 20, 0),
        updated_at=_utc(2026, 12, 2, 10, 15),
        status="investigating",
        external_ref="JIRA-BUG-3345",
        owner_team="Integrations Core",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="BUG-3277",
        source_type=SourceType.KNOWN_BUG,
        title="Streaming CSV export truncates at 100,000 rows due to chunk buffer flush race",
        summary=(
            "Large asynchronous CSV exports in v4.2 close the HTTP chunked response early "
            "when generator backpressure coincides with gzip buffer flushing."
        ),
        product_area="reporting-export",
        affected_versions=["v4.2", "v4.2.1"],
        fixed_in_version="v4.3",
        environment="kubernetes / cloud",
        error_codes=["ERR_EXPORT_TRUNCATED", "STREAM_EOF_EARLY"],
        symptoms=[
            "csv export cuts off at 100000 rows",
            "downloaded report file ends mid-line without error banner",
            "stream eof early on large reporting exports",
        ],
        keywords=["csv", "export", "truncated", "100000", "streaming", "buffer", "gzip", "v4.2"],
        components=["reporting-export", "stream-writer"],
        root_cause="Flush race between async chunk iterator and compression wrapper closes stream prematurely.",
        resolution_or_workaround="Follow PB-118 to set EXPORT_CHUNK_ROWS=5000 and schedule upgrade to v4.3.",
        action_steps=[
            "Verify truncated row count and export job ID in reporting-export logs",
            "Apply verified chunk-size mitigation from PB-118 rather than disabling compression globally",
            "Draft customer reply explaining verified chunk workaround and v4.3 fix",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 12, 14, 0),
        updated_at=_utc(2026, 11, 12, 14, 0),
        status="fixed_in_v4.3",
        external_ref="JIRA-BUG-3277",
        owner_team="Reporting & Analytics",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="BUG-3015",
        source_type=SourceType.KNOWN_BUG,
        title="RBAC custom role permission cache remains stale after IdP group rename",
        summary=(
            "In v3.8 and v4.0, renaming an identity provider group leaves old role bindings cached "
            "for up to 24 hours, returning unexpected 403 errors."
        ),
        product_area="rbac-iam",
        affected_versions=["v3.8", "v4.0"],
        fixed_in_version="v4.2",
        environment="kubernetes / enterprise-idp",
        error_codes=["ERR_RBAC_DENIED_403"],
        symptoms=[
            "users receive 403 after group rename",
            "rbac permission cache not invalidating",
            "role assignments stale for 24 hours",
        ],
        keywords=["rbac", "403", "permissions", "cache", "group", "rename", "v3.8", "v4.0"],
        components=["rbac-iam", "policy-cache"],
        root_cause="TTL invalidation key used display name instead of immutable group UUID.",
        resolution_or_workaround="Run manual policy cache invalidation per PB-125 or upgrade to v4.2+.",
        action_steps=[
            "Confirm customer product version before suggesting legacy v3.8/v4.0 cache flush",
            "Follow PB-125 to inspect group UUID mapping",
            "Draft customer reply with verified cache refresh procedure",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2026, 4, 18, 11, 0),
        updated_at=_utc(2026, 4, 18, 11, 0),
        status="fixed_in_v4.2",
        external_ref="JIRA-BUG-3015",
        owner_team="Identity Platform",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="BUG-3361",
        source_type=SourceType.KNOWN_BUG,
        title="S3 multipart upload checksum mismatch on objects over 5GB with SSE-KMS",
        summary=(
            "v4.3 storage connector miscomputes composite ETag checksums for multipart uploads "
            "exceeding 5GB when SSE-KMS bucket encryption is enforced."
        ),
        product_area="storage-connector",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="aws / sse-kms",
        error_codes=["ERR_S3_ETAG_MISMATCH", "KMS_CHECKSUM_FAIL"],
        symptoms=[
            "large archive upload >5gb fails checksum",
            "s3 multipart etag mismatch under sse-kms",
            "backup job aborts on final CompleteMultipartUpload",
        ],
        keywords=["s3", "multipart", "5gb", "kms", "checksum", "etag", "v4.3", "upload"],
        components=["storage-connector", "s3-uploader"],
        root_cause="Part size boundary calculation diverges from AWS SDK SigV4 trailing checksum header.",
        resolution_or_workaround="Set S3_MULTIPART_THRESHOLD_MB=256 and S3_USE_SIGV4_PAYLOAD_HASH=true.",
        action_steps=[
            "Verify object size exceeds 5GB and bucket uses SSE-KMS",
            "Share verified environment variable workaround from PB-140",
            "Attach case reference as read-only observation to BUG-3361",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 11, 29, 17, 30),
        updated_at=_utc(2026, 11, 30, 9, 0),
        status="confirmed_open",
        external_ref="JIRA-BUG-3361",
        owner_team="Storage Engine",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="BUG-3220",
        source_type=SourceType.KNOWN_BUG,
        title="Redis sentinel failover leaves notification pub/sub listener orphaned",
        summary=(
            "During Redis sentinel master promotion in v4.2, the notification worker reconnects "
            "command pools but fails to re-subscribe pub/sub channels."
        ),
        product_area="notifications",
        affected_versions=["v4.2"],
        fixed_in_version="v4.3",
        environment="kubernetes / redis-sentinel",
        error_codes=["ERR_REDIS_PUBSUB_STALE"],
        symptoms=[
            "slack and email alerts delayed after redis failover",
            "notification worker stops receiving pubsub events",
            "no errors logged despite silent alert drop",
        ],
        keywords=["redis", "sentinel", "failover", "pubsub", "notifications", "alerts", "v4.2"],
        components=["notifications", "redis-client"],
        root_cause="Pub/sub listener loop catches ReadOnlyError without re-issuing SUBSCRIBE after failover.",
        resolution_or_workaround="Enable SENTINEL_RECONNECT_RESUBSCRIBE=true per PB-147 or upgrade to v4.3.",
        action_steps=[
            "Check Redis sentinel failover timestamps against alert delivery gap",
            "Follow PB-147 to verify pub/sub subscriber count and enable reconnect flag",
            "Draft customer reply with restart and flag verification instructions",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 15, 13, 0),
        updated_at=_utc(2026, 11, 15, 13, 0),
        status="fixed_in_v4.3",
        external_ref="JIRA-BUG-3220",
        owner_team="Messaging & Alerts",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="BUG-3104",
        source_type=SourceType.KNOWN_BUG,
        title="Audit log index shard rollover fails silently on UTC month boundary",
        summary=(
            "v4.0 audit index rotation acquires a non-reentrant lock during UTC midnight rollover, "
            "dropping audit index writes until restart."
        ),
        product_area="audit-logging",
        affected_versions=["v4.0"],
        fixed_in_version="v4.2",
        environment="linux / elasticsearch",
        error_codes=["ERR_AUDIT_SHARD_LOCK"],
        symptoms=[
            "audit events missing after month-end midnight utc",
            "shard rollover lock contention",
        ],
        keywords=["audit", "shard", "rollover", "lock", "utc", "v4.0", "index"],
        components=["audit-logging", "index-rotator"],
        root_cause="Non-reentrant advisory lock held across async shard alias swap.",
        resolution_or_workaround="Upgrade to v4.2+ where reentrant lease-based shard rotation is enabled.",
        action_steps=[
            "Confirm customer is running v4.0 before applying legacy shard unlock steps",
            "Recommend upgrade to v4.2 or v4.3 for permanent fix",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2026, 5, 22, 8, 45),
        updated_at=_utc(2026, 5, 22, 8, 45),
        status="fixed_in_v4.2",
        external_ref="JIRA-BUG-3104",
        owner_team="Compliance Telemetry",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="BUG-3388",
        source_type=SourceType.KNOWN_BUG,
        title="GraphQL pagination cursor throws 500 when filtering soft-deleted tenants",
        summary=(
            "Querying tenant audit edges with includeDeleted=false and an opaque cursor in v4.3 "
            "raises a KeyError during cursor hydration."
        ),
        product_area="api-gateway",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="cloud / graphql",
        error_codes=["ERR_GQL_CURSOR_500"],
        symptoms=[
            "graphql query returns 500 with pagination cursor",
            "error occurs after organization soft-delete",
        ],
        keywords=["graphql", "cursor", "pagination", "500", "soft-deleted", "tenant", "v4.3"],
        components=["api-gateway", "graphql-resolver"],
        root_cause="Under investigation by API Gateway team.",
        resolution_or_workaround="Request page without stale cursor token or use offset-based REST endpoint.",
        action_steps=[
            "Collect failing GraphQL query variables and correlation ID",
            "Suggest REST offset endpoint temporarily while engineering investigates",
            "Escalate with reproduction payload to API Gateway team",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=None,
        updated_at=_utc(2026, 12, 1, 19, 30),
        status="investigating",
        external_ref="JIRA-BUG-3388",
        owner_team="API Platform",
        severity=SeverityLevel.MEDIUM,
    ),
    # ------------------------------------------------------------------
    # Playbooks (8)
    # ------------------------------------------------------------------
    PrecedentRecord(
        record_id="PB-109",
        source_type=SourceType.PLAYBOOK,
        title="Mitigating v4.2 async batch worker connection pool exhaustion",
        summary=(
            "Standard SRE mitigation runbook for v4.2 batch worker clusters experiencing "
            "SQLAlchemy/PostgreSQL connection pool exhaustion and 503 queue timeouts."
        ),
        product_area="async-batch-worker",
        affected_versions=["v4.2", "v4.2.0", "v4.2.1"],
        fixed_in_version="v4.3",
        environment="kubernetes / postgres",
        error_codes=["ERR_POOL_EXHAUSTED", "PG_TIMEOUT_503", "WORKER_CONN_LEAK"],
        symptoms=[
            "connection pool exhausted",
            "batch workers stalled waiting for db connections",
            "high idle-in-transaction connections from batch-worker",
        ],
        keywords=[
            "pb-109",
            "playbook",
            "mitigation",
            "async",
            "batch",
            "worker",
            "connection",
            "pool",
            "exhaustion",
            "v4.2",
        ],
        components=["batch-worker", "db-pool"],
        root_cause="See BUG-3312: coroutine fan-out holds DB connections across external webhook awaits.",
        resolution_or_workaround=(
            "Cap WORKER_MAX_CONCURRENCY=8, set DB_POOL_SIZE=30 and DB_POOL_RECYCLE=300, "
            "perform rolling restart of batch-worker pods, and plan upgrade to v4.3."
        ),
        action_steps=[
            "Inspect pg_stat_activity for idle-in-transaction connections owned by batch_worker",
            "Set WORKER_MAX_CONCURRENCY=8 and DB_POOL_RECYCLE=300 on the batch-worker deployment",
            "Run rolling restart on batch-worker pods to release orphaned pool slots",
            "Draft customer reply with PB-109 parameters and ask customer to monitor queue depth for 30 minutes",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 21, 11, 0),
        updated_at=_utc(2026, 11, 21, 11, 0),
        status="published",
        external_ref="KB-PB-109",
        owner_team="Production SRE",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="PB-204",
        source_type=SourceType.PLAYBOOK,
        title="Diagnostic log-collection and safe escalation playbook for novel issues",
        summary=(
            "Structured diagnostic capture and safe human escalation procedure when no verified "
            "precedent or known bug explains the customer's symptoms with high confidence."
        ),
        product_area="general-diagnostics",
        affected_versions=["v3.8", "v4.0", "v4.2", "v4.3"],
        fixed_in_version=None,
        environment="all-deployments",
        error_codes=[],
        symptoms=[
            "unfamiliar error signature",
            "low precedent match confidence",
            "novel failure mode without matching bug or playbook",
            "unexplained runtime crash or hardware security module error",
        ],
        keywords=[
            "novel",
            "diagnostic",
            "log",
            "collection",
            "escalation",
            "low-confidence",
            "unknown",
            "support-bundle",
            "reproduction",
        ],
        components=["support-bundle", "diagnostics", "telemetry"],
        root_cause="Unknown or novel failure condition requiring primary diagnostic telemetry.",
        resolution_or_workaround=(
            "Capture sanitized support bundle, exact version/topology metadata, and minimal repro "
            "before escalating to engineering for triage."
        ),
        action_steps=[
            "Collect sanitized diagnostic bundle via support-bundle-collect --since=2h --sanitize-secrets",
            "Document exact product version, external hardware/network integrations, and recent config changes",
            "Request minimal reproduction steps and correlation IDs before filing engineering escalation",
            "Draft customer reply requesting diagnostic bundle without asserting an unverified root cause",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 28, 15, 0),
        updated_at=_utc(2026, 11, 28, 15, 0),
        status="published",
        external_ref="KB-PB-204",
        owner_team="Escalation Engineering",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="PB-112",
        source_type=SourceType.PLAYBOOK,
        title="OAuth2 and SAML SSO state mismatch and clock-skew troubleshooting",
        summary="Step-by-step runbook for diagnosing SSO state mismatches, cookie SameSite drops, and IdP clock skew.",
        product_area="auth-gateway",
        affected_versions=["v4.0", "v4.2", "v4.3"],
        fixed_in_version=None,
        environment="cloud / enterprise-idp",
        error_codes=["ERR_OAUTH_STATE_MISMATCH", "AUTH_409_CONFLICT", "SAML_ASSERTION_EXPIRED"],
        symptoms=["sso login loop", "oauth state mismatch", "saml assertion expired"],
        keywords=["oauth2", "saml", "sso", "cookie", "redis", "clock-skew", "auth"],
        components=["auth-gateway", "session-store"],
        resolution_or_workaround="Enable AUTH_STATE_BACKEND=redis and verify NTP drift < 5s across auth nodes.",
        action_steps=[
            "Capture HAR trace of /authorize and /callback redirects with secrets redacted",
            "Switch AUTH_STATE_BACKEND=redis for multi-tab state isolation",
            "Draft customer reply requesting HAR trace if issue persists",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 10, 9, 0),
        updated_at=_utc(2026, 11, 10, 9, 0),
        status="published",
        external_ref="KB-PB-112",
        owner_team="Identity Platform",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="PB-118",
        source_type=SourceType.PLAYBOOK,
        title="Streaming CSV export backpressure and chunk-size mitigation",
        summary="Verified mitigation for truncated or timed-out streaming CSV exports exceeding 100k rows.",
        product_area="reporting-export",
        affected_versions=["v4.2", "v4.3"],
        fixed_in_version="v4.3",
        environment="kubernetes / cloud",
        error_codes=["ERR_EXPORT_TRUNCATED", "STREAM_EOF_EARLY"],
        symptoms=["csv export truncated at 100000 rows", "reporting stream closes early"],
        keywords=["csv", "export", "chunk", "backpressure", "reporting", "stream", "100000"],
        components=["reporting-export", "stream-writer"],
        resolution_or_workaround="Set EXPORT_CHUNK_ROWS=5000 and EXPORT_FLUSH_INTERVAL_MS=250; keep gzip enabled.",
        action_steps=[
            "Verify export job row count and ingress proxy read timeout",
            "Apply EXPORT_CHUNK_ROWS=5000 and EXPORT_FLUSH_INTERVAL_MS=250",
            "Draft customer reply with verified chunk tuning and v4.3 upgrade note",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 14, 16, 30),
        updated_at=_utc(2026, 11, 14, 16, 30),
        status="published",
        external_ref="KB-PB-118",
        owner_team="Reporting & Analytics",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="PB-125",
        source_type=SourceType.PLAYBOOK,
        title="RBAC group binding verification and forced policy cache refresh",
        summary="Diagnostic steps for unexpected 403 responses after IdP group renames or role updates.",
        product_area="rbac-iam",
        affected_versions=["v3.8", "v4.0", "v4.2", "v4.3"],
        fixed_in_version=None,
        environment="kubernetes / enterprise-idp",
        error_codes=["ERR_RBAC_DENIED_403"],
        symptoms=["403 forbidden after group rename", "stale role permissions"],
        keywords=["rbac", "403", "iam", "group", "policy", "cache", "refresh"],
        components=["rbac-iam", "policy-cache"],
        resolution_or_workaround="Inspect effective token claims and trigger safe per-tenant policy cache refresh.",
        action_steps=[
            "Inspect decoded JWT group claims against tenant role bindings",
            "Run read-only rbac-audit check before requesting cache refresh",
            "Draft customer reply explaining group UUID sync behavior",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 10, 29, 12, 0),
        updated_at=_utc(2026, 10, 29, 12, 0),
        status="published",
        external_ref="KB-PB-125",
        owner_team="Identity Platform",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="PB-131",
        source_type=SourceType.PLAYBOOK,
        title="v4.2 and v4.3 edge TLS and mTLS certificate chain verification",
        summary="Runbook for diagnosing TLS handshake alerts in v4.2+ edge-ingress with enterprise proxies and mTLS.",
        product_area="edge-ingress",
        affected_versions=["v4.2", "v4.3"],
        fixed_in_version=None,
        environment="kubernetes / enterprise-proxy",
        error_codes=["ERR_TLS_HANDSHAKE", "SSL_ALERT_40"],
        symptoms=["tls handshake failure on v4.3", "mtls client cert rejected", "missing intermediate ca"],
        keywords=["tls", "mtls", "handshake", "certificate", "chain", "proxy", "v4.2", "v4.3"],
        components=["edge-ingress", "tls-terminator"],
        resolution_or_workaround="Upload full leaf+intermediate PEM chain and confirm TLS 1.2/1.3 ALPN support on proxy.",
        action_steps=[
            "Run openssl s_client -showcerts against ingress endpoint to check intermediate chain",
            "Verify proxy TLS 1.3 / ECDHE cipher compatibility without re-enabling deprecated v3.8 RSA suites",
            "Draft customer reply requesting s_client output and full CA chain verification",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 24, 10, 0),
        updated_at=_utc(2026, 11, 24, 10, 0),
        status="published",
        external_ref="KB-PB-131",
        owner_team="Edge Networking",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="PB-140",
        source_type=SourceType.PLAYBOOK,
        title="S3 SSE-KMS multipart upload tuning and ETag verification",
        summary="Mitigation procedure for multipart uploads exceeding 5GB under AWS SSE-KMS encryption.",
        product_area="storage-connector",
        affected_versions=["v4.2", "v4.3"],
        fixed_in_version=None,
        environment="aws / sse-kms",
        error_codes=["ERR_S3_ETAG_MISMATCH", "KMS_CHECKSUM_FAIL"],
        symptoms=["s3 multipart upload fails above 5gb", "etag checksum mismatch"],
        keywords=["s3", "kms", "multipart", "etag", "checksum", "upload", "5gb"],
        components=["storage-connector", "s3-uploader"],
        resolution_or_workaround="Configure S3_MULTIPART_THRESHOLD_MB=256 and S3_USE_SIGV4_PAYLOAD_HASH=true.",
        action_steps=[
            "Confirm KMS key policy allows kms:GenerateDataKey on connector IAM role",
            "Apply S3_MULTIPART_THRESHOLD_MB=256 and S3_USE_SIGV4_PAYLOAD_HASH=true",
            "Draft customer reply with upload retry verification checklist",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 30, 8, 30),
        updated_at=_utc(2026, 11, 30, 8, 30),
        status="published",
        external_ref="KB-PB-140",
        owner_team="Storage Engine",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="PB-147",
        source_type=SourceType.PLAYBOOK,
        title="Redis sentinel failover pub/sub health check and reconnect recovery",
        summary="Diagnostic and recovery guide for stalled notification delivery after Redis sentinel promotions.",
        product_area="notifications",
        affected_versions=["v4.2", "v4.3"],
        fixed_in_version="v4.3",
        environment="kubernetes / redis-sentinel",
        error_codes=["ERR_REDIS_PUBSUB_STALE"],
        symptoms=["alerts delayed after redis failover", "pubsub channels have zero active listeners"],
        keywords=["redis", "sentinel", "pubsub", "notifications", "failover", "resubscribe"],
        components=["notifications", "redis-client"],
        resolution_or_workaround="Verify PUBSUB NUMSUB counts, set SENTINEL_RECONNECT_RESUBSCRIBE=true, and bounce worker.",
        action_steps=[
            "Check Redis PUBSUB NUMSUB channel counts on new master",
            "Enable SENTINEL_RECONNECT_RESUBSCRIBE=true in notifications worker config",
            "Draft customer reply confirming safe worker restart steps",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 18, 14, 15),
        updated_at=_utc(2026, 11, 18, 14, 15),
        status="published",
        external_ref="KB-PB-147",
        owner_team="Messaging & Alerts",
        severity=SeverityLevel.HIGH,
    ),
    # ------------------------------------------------------------------
    # Active Open Cases (8) - recent timestamps (2026-12-01 to 2026-12-02)
    # ------------------------------------------------------------------
    PrecedentRecord(
        record_id="CASE-9041",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: Enterprise tenant webhook HMAC rejections on Unicode payloads",
        summary=(
            "Enterprise customer on v4.3 experiencing 401 ERR_WEBHOOK_HMAC_INVALID on Jira and "
            "Zendesk sync webhooks whenever ticket titles contain emoji or accented characters."
        ),
        product_area="webhooks",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="cloud / us-east",
        error_codes=["ERR_WEBHOOK_HMAC_INVALID", "WEBHOOK_401_SIG"],
        symptoms=[
            "webhook hmac verification fails with 401",
            "failures only happen on unicode or emoji characters",
            "retry queue backing up for webhook endpoints",
        ],
        keywords=["webhook", "hmac", "unicode", "emoji", "401", "v4.3", "active"],
        components=["webhook-dispatcher", "crypto-signer"],
        root_cause="Consistent with active investigation BUG-3345.",
        resolution_or_workaround="Customer testing raw-body HMAC verification middleware.",
        action_steps=[
            "Cross-reference peer cases CASE-9044 and CASE-9047 in internal notes",
            "Share raw-body verification workaround from BUG-3345",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 12, 2, 14, 20),
        updated_at=_utc(2026, 12, 2, 14, 20),
        status="investigating",
        external_ref="ZD-9041",
        owner_team="Enterprise Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="CASE-9044",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: EU customer webhook signature mismatches after v4.3 rollout",
        summary=(
            "EU-west deployment upgraded to v4.3 this morning and began seeing ERR_WEBHOOK_HMAC_INVALID "
            "on webhooks containing non-ASCII European customer names."
        ),
        product_area="webhooks",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="cloud / eu-west",
        error_codes=["ERR_WEBHOOK_HMAC_INVALID"],
        symptoms=[
            "webhook signature mismatch after v4.3 upgrade",
            "non-ascii payloads rejected by receiver",
        ],
        keywords=["webhook", "hmac", "signature", "non-ascii", "eu", "v4.3", "rollout"],
        components=["webhook-dispatcher", "crypto-signer"],
        root_cause="Suspected BUG-3345 regression after v4.3 upgrade.",
        resolution_or_workaround="Pending confirmation of raw request buffer hashing on receiver.",
        action_steps=[
            "Link peer incident context from CASE-9041 for internal triage alignment",
            "Draft customer reply confirming active engineering investigation on BUG-3345",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 12, 2, 15, 5),
        updated_at=_utc(2026, 12, 2, 15, 5),
        status="open",
        external_ref="ZD-9044",
        owner_team="Enterprise Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="CASE-9047",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: FinTech webhook consumer rejecting signed events with 401 since v4.3 upgrade",
        summary=(
            "FinTech customer's webhook receiver rejects signed billing events with 401 HMAC mismatch "
            "since yesterday's v4.3 rollout; ASCII-only test pings succeed."
        ),
        product_area="webhooks",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="cloud / us-west",
        error_codes=["ERR_WEBHOOK_HMAC_INVALID", "WEBHOOK_401_SIG"],
        symptoms=[
            "ascii test webhook succeeds but production payloads return 401",
            "hmac mismatch since v4.3 upgrade",
        ],
        keywords=["webhook", "hmac", "401", "fintech", "v4.3", "ascii", "unicode"],
        components=["webhook-dispatcher", "crypto-signer"],
        root_cause="Matches active cluster around BUG-3345.",
        resolution_or_workaround="Customer reviewing receiver canonicalization order.",
        action_steps=[
            "Note emerging multi-tenant cluster (CASE-9041, CASE-9044, CASE-9047)",
            "Draft customer reply comparing ASCII test pass vs Unicode payload behavior",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 12, 2, 15, 50),
        updated_at=_utc(2026, 12, 2, 15, 50),
        status="escalated",
        external_ref="ZD-9047",
        owner_team="Integrations Support",
        severity=SeverityLevel.CRITICAL,
    ),
    PrecedentRecord(
        record_id="CASE-9038",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: v4.2 batch worker pods queuing with PG_TIMEOUT_503",
        summary=(
            "Customer running v4.2.1 on EKS reported batch queue backlog and PG_TIMEOUT_503 "
            "during end-of-month invoice sync; PB-109 mitigation currently being monitored."
        ),
        product_area="async-batch-worker",
        affected_versions=["v4.2.1"],
        fixed_in_version="v4.3",
        environment="kubernetes / aws-eks",
        error_codes=["ERR_POOL_EXHAUSTED", "PG_TIMEOUT_503"],
        symptoms=["batch worker pods queuing", "database connection timeout 503"],
        keywords=["batch", "worker", "pg_timeout_503", "pool", "eks", "v4.2.1"],
        components=["batch-worker", "db-pool"],
        root_cause="Matches BUG-3312.",
        resolution_or_workaround="PB-109 concurrency cap applied; monitoring 24h stability.",
        action_steps=[
            "Track mitigation outcome before recommending v4.3 maintenance window",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 12, 2, 11, 10),
        updated_at=_utc(2026, 12, 2, 11, 10),
        status="monitoring",
        external_ref="ZD-9038",
        owner_team="Cloud Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="CASE-9035",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: 6.4GB nightly archive failing S3 upload with ETag mismatch on v4.3",
        summary=(
            "Compliance backup job uploading 6.4GB tarballs to SSE-KMS S3 bucket fails "
            "with ERR_S3_ETAG_MISMATCH on v4.3."
        ),
        product_area="storage-connector",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="aws / sse-kms",
        error_codes=["ERR_S3_ETAG_MISMATCH"],
        symptoms=["6.4gb backup upload fails", "etag mismatch with sse-kms"],
        keywords=["s3", "etag", "kms", "backup", "6gb", "v4.3"],
        components=["storage-connector", "s3-uploader"],
        root_cause="Linked to BUG-3361.",
        resolution_or_workaround="Awaiting customer test of PB-140 threshold flags.",
        action_steps=[
            "Follow up with customer on PB-140 multipart threshold change",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 12, 2, 9, 30),
        updated_at=_utc(2026, 12, 2, 9, 30),
        status="investigating",
        external_ref="ZD-9035",
        owner_team="Cloud Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="CASE-9029",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: GraphQL cursor 500 error after archiving subsidiary tenant",
        summary=(
            "Customer on v4.3 hits ERR_GQL_CURSOR_500 when paging tenant audit logs "
            "immediately after soft-deleting a subsidiary workspace."
        ),
        product_area="api-gateway",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="cloud / graphql",
        error_codes=["ERR_GQL_CURSOR_500"],
        symptoms=["graphql pagination returns 500", "occurs after subsidiary soft-delete"],
        keywords=["graphql", "cursor", "500", "soft-delete", "v4.3"],
        components=["api-gateway", "graphql-resolver"],
        root_cause="Matches BUG-3388.",
        resolution_or_workaround="Customer temporarily switched integration to REST offset pagination.",
        action_steps=[
            "Collect failing cursor token and GraphQL query variables for API Platform team",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=_utc(2026, 12, 1, 21, 45),
        updated_at=_utc(2026, 12, 1, 21, 45),
        status="investigating",
        external_ref="ZD-9029",
        owner_team="Developer Support",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="CASE-9022",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: Slack alert delivery stalled after Redis maintenance window",
        summary=(
            "On-prem v4.2 customer noticed Slack and email alerts stopped firing after "
            "planned Redis sentinel failover despite healthy pod readiness probes."
        ),
        product_area="notifications",
        affected_versions=["v4.2"],
        fixed_in_version="v4.3",
        environment="on-prem / redis-sentinel",
        error_codes=["ERR_REDIS_PUBSUB_STALE"],
        symptoms=["slack alerts stopped after redis failover", "pods show healthy"],
        keywords=["redis", "sentinel", "slack", "alerts", "failover", "v4.2"],
        components=["notifications", "redis-client"],
        root_cause="Matches BUG-3220.",
        resolution_or_workaround="Pending PB-147 reconnect flag rollout.",
        action_steps=[
            "Verify PUBSUB NUMSUB output on customer Redis master per PB-147",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 12, 1, 18, 15),
        updated_at=_utc(2026, 12, 1, 18, 15),
        status="open",
        external_ref="ZD-9022",
        owner_team="Enterprise Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="CASE-9018",
        source_type=SourceType.ACTIVE_CASE,
        title="Active: Intermittent OAuth2 state mismatch for SSO users with pinned tabs",
        summary=(
            "Support team sees ERR_OAUTH_STATE_MISMATCH each morning when users restore "
            "6 pinned browser tabs on v4.2."
        ),
        product_area="auth-gateway",
        affected_versions=["v4.2"],
        fixed_in_version="v4.3",
        environment="cloud / browser-sso",
        error_codes=["ERR_OAUTH_STATE_MISMATCH"],
        symptoms=["pinned tabs trigger oauth state mismatch", "morning sso login failure"],
        keywords=["oauth", "sso", "pinned-tabs", "state", "v4.2"],
        components=["auth-gateway", "session-store"],
        root_cause="Matches BUG-3189.",
        resolution_or_workaround="Awaiting customer confirmation after enabling Redis state store.",
        action_steps=[
            "Confirm HAR trace matches concurrent /authorize requests per PB-112",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 12, 1, 14, 0),
        updated_at=_utc(2026, 12, 1, 14, 0),
        status="awaiting_customer_logs",
        external_ref="ZD-9018",
        owner_team="Identity Support",
        severity=SeverityLevel.MEDIUM,
    ),
    # ------------------------------------------------------------------
    # Historical Cases (14)
    # ------------------------------------------------------------------
    PrecedentRecord(
        record_id="HIST-7701",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: v4.2 async batch worker pool exhaustion stabilized with PB-109",
        summary=(
            "Customer on v4.2.0 experienced daily batch worker freezes and ERR_POOL_EXHAUSTED "
            "during payroll runs; resolved immediately using PB-109 concurrency limits and later upgraded to v4.3."
        ),
        product_area="async-batch-worker",
        affected_versions=["v4.2.0"],
        fixed_in_version="v4.3",
        environment="kubernetes / postgres",
        error_codes=["ERR_POOL_EXHAUSTED", "WORKER_CONN_LEAK"],
        symptoms=["batch worker freezes during payroll bursts", "postgres max_connections hit"],
        keywords=["async", "batch", "worker", "pool", "pb-109", "v4.2", "resolved"],
        components=["batch-worker", "db-pool"],
        root_cause="BUG-3312 coroutine connection retention.",
        resolution_or_workaround="Applied WORKER_MAX_CONCURRENCY=8 and DB_POOL_RECYCLE=300; verified zero stalls over 14 days.",
        action_steps=[
            "Apply PB-109 configuration changes and confirm connection count drops below 30",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 22, 13, 0),
        updated_at=_utc(2026, 11, 22, 13, 0),
        status="resolved_confirmed",
        external_ref="ZD-7701",
        owner_team="Cloud Support",
        severity=SeverityLevel.CRITICAL,
    ),
    PrecedentRecord(
        record_id="HIST-7420",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved (v3.8 Legacy): Edge TLS handshake alert 40 fixed via legacy nginx cipher override",
        summary=(
            "On legacy v3.8, corporate inspection proxy failed TLS handshake with ERR_TLS_HANDSHAKE "
            "and SSL_ALERT_40; resolved by patching v3.8 ingress ConfigMap to force legacy TLS 1.2 RSA ciphers."
        ),
        product_area="edge-ingress",
        affected_versions=["v3.8"],
        fixed_in_version="v4.0",
        environment="on-prem / fips-proxy",
        error_codes=["ERR_TLS_HANDSHAKE", "SSL_ALERT_40"],
        symptoms=[
            "tls handshake fails with ssl alert 40",
            "enterprise proxy drops ingress tls connection",
        ],
        keywords=["tls", "handshake", "ssl_alert_40", "proxy", "cipher", "nginx", "v3.8"],
        components=["edge-ingress", "nginx-proxy"],
        root_cause="Legacy v3.8 ingress template lacked modern cipher negotiation.",
        resolution_or_workaround="Patched v3.8 nginx SSL_CIPHERS ConfigMap (template removed in v4.2/v4.3).",
        action_steps=[
            "Verify customer is on v3.8 before referencing legacy nginx ConfigMap override",
            "Do not apply v3.8 cipher overrides to v4.2 or v4.3 clusters; use PB-131 instead",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2025, 10, 3, 15, 20),
        updated_at=_utc(2025, 10, 3, 15, 20),
        status="resolved_legacy",
        external_ref="ZD-7420",
        owner_team="Edge Networking",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="HIST-7395",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved (v3.8 Legacy): RBAC 403 error cleared with legacy sync script",
        summary="v3.8 deployment showed ERR_RBAC_DENIED_403 after Okta group rename; resolved with v3.8 CLI sync.",
        product_area="rbac-iam",
        affected_versions=["v3.8"],
        fixed_in_version="v4.2",
        environment="on-prem / okta",
        error_codes=["ERR_RBAC_DENIED_403"],
        symptoms=["403 after okta group rename"],
        keywords=["rbac", "403", "okta", "v3.8", "legacy"],
        components=["rbac-iam"],
        root_cause="v3.8 group name cache key bug (BUG-3015).",
        resolution_or_workaround="Ran v3.8-only rbac_sync.py --legacy-v3 script.",
        action_steps=[
            "Check version first; rbac_sync.py --legacy-v3 does not exist in v4.2+",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2025, 8, 19, 10, 0),
        updated_at=_utc(2025, 8, 19, 10, 0),
        status="resolved_legacy",
        external_ref="ZD-7395",
        owner_team="Identity Support",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="HIST-7512",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved (v4.0 Legacy): Month-end audit shard rollover lock cleared",
        summary="v4.0 customer hit ERR_AUDIT_SHARD_LOCK on Feb 28 rollover; cleared advisory lock and scheduled v4.2 upgrade.",
        product_area="audit-logging",
        affected_versions=["v4.0"],
        fixed_in_version="v4.2",
        environment="linux / elasticsearch",
        error_codes=["ERR_AUDIT_SHARD_LOCK"],
        symptoms=["audit log gap after midnight utc month end"],
        keywords=["audit", "shard", "rollover", "lock", "v4.0"],
        components=["audit-logging", "index-rotator"],
        root_cause="BUG-3104 non-reentrant rollover lock in v4.0.",
        resolution_or_workaround="Cleared advisory lock in v4.0 index metadata and upgraded to v4.2.",
        action_steps=[
            "Confirm cluster is v4.0 before checking legacy advisory lock key",
        ],
        verification_status=VerificationStatus.STALE_VERSION,
        last_verified_at=_utc(2026, 3, 5, 16, 45),
        updated_at=_utc(2026, 3, 5, 16, 45),
        status="resolved_legacy",
        external_ref="ZD-7512",
        owner_team="Compliance Support",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="HIST-7804",
        source_type=SourceType.HISTORICAL_CASE,
        title="Unverified (No Response): CSV export truncation thread suggesting gzip disable",
        summary=(
            "Customer on v4.2 reported CSV exports truncating at 100,000 rows with ERR_EXPORT_TRUNCATED; "
            "agent suggested disabling streaming gzip (EXPORT_STREAM_GZIP=false), but customer never replied "
            "and thread closed due to no_response."
        ),
        product_area="reporting-export",
        affected_versions=["v4.2"],
        fixed_in_version=None,
        environment="kubernetes / cloud",
        error_codes=["ERR_EXPORT_TRUNCATED", "STREAM_EOF_EARLY"],
        symptoms=[
            "csv export cuts off at 100000 rows",
            "downloaded report truncated mid-line",
            "stream eof early during large csv download",
        ],
        keywords=["csv", "export", "truncated", "100000", "gzip", "no_response", "unverified", "v4.2"],
        components=["reporting-export", "stream-writer"],
        root_cause="Unconfirmed; hypothesis predated BUG-3277 investigation.",
        resolution_or_workaround="Unverified suggestion to set EXPORT_STREAM_GZIP=false (customer never confirmed).",
        action_steps=[
            "Treat suggestion cautiously because thread closed with no_response and lacks verification",
            "Prefer verified PB-118 chunk tuning and BUG-3277 guidance over disabling gzip",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=None,
        updated_at=_utc(2026, 10, 14, 9, 15),
        status="closed_no_response",
        external_ref="ZD-7804",
        owner_team="Cloud Support",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="HIST-7819",
        source_type=SourceType.HISTORICAL_CASE,
        title="Unverified (No Response): Redis pub/sub stall thread suggesting manual FLUSHDB",
        summary=(
            "Customer reported delayed notifications after Redis restart; an early reply suggested "
            "flushing ephemeral Redis keys, and the ticket auto-closed with no_response without verification."
        ),
        product_area="notifications",
        affected_versions=["v4.2"],
        fixed_in_version=None,
        environment="kubernetes / redis-sentinel",
        error_codes=["ERR_REDIS_PUBSUB_STALE"],
        symptoms=["notifications delayed after redis failover", "pubsub listener stale"],
        keywords=["redis", "pubsub", "notifications", "no_response", "unverified", "flush"],
        components=["notifications", "redis-client"],
        root_cause="Unverified; predates BUG-3220 root cause.",
        resolution_or_workaround="Unconfirmed suggestion; do not flush production Redis keyspace without SRE sign-off.",
        action_steps=[
            "Do not recommend destructive Redis flush based on unverified no_response thread",
            "Use verified PB-147 reconnect procedure instead",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=None,
        updated_at=_utc(2026, 10, 22, 17, 0),
        status="closed_no_response",
        external_ref="ZD-7819",
        owner_team="Messaging & Alerts",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="HIST-7833",
        source_type=SourceType.HISTORICAL_CASE,
        title="Unverified (No Response): Embedded webview OAuth state mismatch",
        summary=(
            "Mobile app webview returned ERR_OAUTH_STATE_MISMATCH on v4.0; customer was asked to test "
            "SameSite=None cookie settings and never responded."
        ),
        product_area="auth-gateway",
        affected_versions=["v4.0"],
        fixed_in_version=None,
        environment="mobile-webview",
        error_codes=["ERR_OAUTH_STATE_MISMATCH"],
        symptoms=["oauth state mismatch in mobile webview"],
        keywords=["oauth", "webview", "samesite", "no_response", "unverified"],
        components=["auth-gateway"],
        root_cause="Unverified; customer went silent prior to log capture.",
        resolution_or_workaround="Unconfirmed SameSite cookie note; verify with PB-112.",
        action_steps=[
            "Request fresh HAR trace per PB-112 before recommending cookie changes",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=None,
        updated_at=_utc(2026, 9, 28, 12, 30),
        status="closed_no_response",
        external_ref="ZD-7833",
        owner_team="Identity Support",
        severity=SeverityLevel.LOW,
    ),
    PrecedentRecord(
        record_id="HIST-7850",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: v4.2 CSV export truncation fixed via PB-118 chunk tuning",
        summary=(
            "Analytics customer on v4.2 saw 450k-row CSV exports truncate cleanly at 100,000 rows; "
            "resolved and confirmed full export completion using PB-118 chunk settings."
        ),
        product_area="reporting-export",
        affected_versions=["v4.2"],
        fixed_in_version="v4.3",
        environment="kubernetes / cloud",
        error_codes=["ERR_EXPORT_TRUNCATED", "STREAM_EOF_EARLY"],
        symptoms=["450k row csv export truncates at 100000 rows", "stream eof early"],
        keywords=["csv", "export", "100000", "truncated", "pb-118", "verified", "v4.2"],
        components=["reporting-export", "stream-writer"],
        root_cause="Confirmed BUG-3277 chunk flush race.",
        resolution_or_workaround="Applied EXPORT_CHUNK_ROWS=5000 and EXPORT_FLUSH_INTERVAL_MS=250; customer verified 450k rows.",
        action_steps=[
            "Apply PB-118 chunk tuning and verify row count matches UI preview",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 16, 15, 0),
        updated_at=_utc(2026, 11, 16, 15, 0),
        status="resolved_confirmed",
        external_ref="ZD-7850",
        owner_team="Reporting & Analytics",
        severity=SeverityLevel.MEDIUM,
    ),
    PrecedentRecord(
        record_id="HIST-7862",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: Redis sentinel failover alert outage resolved with PB-147",
        summary=(
            "Enterprise tenant on v4.2 lost PagerDuty and Slack alerts after Redis master promotion; "
            "confirmed restored after enabling SENTINEL_RECONNECT_RESUBSCRIBE=true."
        ),
        product_area="notifications",
        affected_versions=["v4.2"],
        fixed_in_version="v4.3",
        environment="kubernetes / redis-sentinel",
        error_codes=["ERR_REDIS_PUBSUB_STALE"],
        symptoms=["alerts dropped after redis promotion", "zero pubsub subscribers"],
        keywords=["redis", "sentinel", "alerts", "pubsub", "pb-147", "verified", "v4.2"],
        components=["notifications", "redis-client"],
        root_cause="Confirmed BUG-3220.",
        resolution_or_workaround="Enabled SENTINEL_RECONNECT_RESUBSCRIBE=true and restarted notifications pods.",
        action_steps=[
            "Follow PB-147 to confirm active channel subscriptions after restart",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 19, 10, 45),
        updated_at=_utc(2026, 11, 19, 10, 45),
        status="resolved_confirmed",
        external_ref="ZD-7862",
        owner_team="Messaging & Alerts",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="HIST-7610",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: v4.0 multi-tab OAuth state mismatch eliminated via Redis state store",
        summary="Customer on v4.0 resolved morning SSO login failures by migrating OAuth state storage to Redis.",
        product_area="auth-gateway",
        affected_versions=["v4.0"],
        fixed_in_version="v4.3",
        environment="cloud / browser-sso",
        error_codes=["ERR_OAUTH_STATE_MISMATCH", "AUTH_409_CONFLICT"],
        symptoms=["multi-tab sso error 409", "oauth state mismatch"],
        keywords=["oauth", "sso", "redis", "state", "v4.0", "verified"],
        components=["auth-gateway", "session-store"],
        root_cause="BUG-3189 single-cookie state overwrite.",
        resolution_or_workaround="Set AUTH_STATE_BACKEND=redis and confirmed zero 409 errors over 30 days.",
        action_steps=[
            "Verify Redis session store connectivity and apply PB-112",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 9, 12, 14, 0),
        updated_at=_utc(2026, 9, 12, 14, 0),
        status="resolved_confirmed",
        external_ref="ZD-7610",
        owner_team="Identity Support",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="HIST-7901",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: v4.3 8GB archive S3 SSE-KMS upload succeeded with PB-140 flags",
        summary=(
            "Customer on v4.3 hit ERR_S3_ETAG_MISMATCH on 8GB backups; confirmed resolution after "
            "configuring S3_MULTIPART_THRESHOLD_MB=256 and S3_USE_SIGV4_PAYLOAD_HASH=true."
        ),
        product_area="storage-connector",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="aws / sse-kms",
        error_codes=["ERR_S3_ETAG_MISMATCH", "KMS_CHECKSUM_FAIL"],
        symptoms=["8gb upload fails etag check", "s3 kms multipart failure"],
        keywords=["s3", "kms", "8gb", "etag", "pb-140", "v4.3", "verified"],
        components=["storage-connector", "s3-uploader"],
        root_cause="Confirmed BUG-3361.",
        resolution_or_workaround="Applied PB-140 upload flags; 8GB archive completed cleanly.",
        action_steps=[
            "Share PB-140 settings and confirm successful test upload",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 30, 16, 10),
        updated_at=_utc(2026, 11, 30, 16, 10),
        status="resolved_confirmed",
        external_ref="ZD-7901",
        owner_team="Storage Engine",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="HIST-7888",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: v4.3 enterprise proxy TLS handshake fixed by uploading full intermediate CA chain",
        summary=(
            "Customer on v4.3 hit ERR_TLS_HANDSHAKE through a corporate TLS proxy because the custom "
            "ingress secret omitted the intermediate CA certificate; resolved using PB-131."
        ),
        product_area="edge-ingress",
        affected_versions=["v4.3"],
        fixed_in_version=None,
        environment="kubernetes / enterprise-proxy",
        error_codes=["ERR_TLS_HANDSHAKE", "SSL_ALERT_40"],
        symptoms=[
            "tls handshake fails behind corporate proxy on v4.3",
            "ssl alert 40 during ingress connection",
        ],
        keywords=["tls", "handshake", "ssl_alert_40", "proxy", "intermediate", "ca", "v4.3", "pb-131"],
        components=["edge-ingress", "tls-terminator"],
        root_cause="Missing intermediate CA in customer TLS secret for v4.3 ingress.",
        resolution_or_workaround="Bundled full leaf + intermediate PEM chain per PB-131; verified handshake.",
        action_steps=[
            "Run openssl s_client check from PB-131 to confirm intermediate CA chain",
            "Draft customer reply with PEM bundle ordering instructions",
        ],
        verification_status=VerificationStatus.VERIFIED,
        last_verified_at=_utc(2026, 11, 27, 13, 30),
        updated_at=_utc(2026, 11, 27, 13, 30),
        status="resolved_confirmed",
        external_ref="ZD-7888",
        owner_team="Edge Networking",
        severity=SeverityLevel.HIGH,
    ),
    PrecedentRecord(
        record_id="HIST-7644",
        source_type=SourceType.HISTORICAL_CASE,
        title="Resolved: GraphQL nightly BI sync 429 burst mitigated via persisted queries",
        summary="Nightly BI connector triggered ERR_GQL_RATE_429 in v4.0; resolved with persisted query batching.",
        product_area="api-gateway",
        affected_versions=["v4.0", "v4.2"],
        fixed_in_version=None,
        environment="cloud / graphql",
        error_codes=["ERR_GQL_RATE_429"],
        symptoms=["nightly bi sync fails with 429 rate limit"],
        keywords=["graphql", "429", "rate-limit", "bi", "persisted-queries"],
        components=["api-gateway", "graphql-resolver"],
        root_cause="Unbatched per-record GraphQL queries exceeded tenant burst limit.",
        resolution_or_workaround="Enabled persisted query batching of 100 IDs per request.",
        action_steps=[
            "Review tenant GraphQL burst telemetry and share batching guide",
        ],
        verification_status=VerificationStatus.WORKAROUND_ONLY,
        last_verified_at=_utc(2026, 8, 11, 11, 0),
        updated_at=_utc(2026, 8, 11, 11, 0),
        status="resolved_workaround",
        external_ref="ZD-7644",
        owner_team="API Platform",
        severity=SeverityLevel.LOW,
    ),
    PrecedentRecord(
        record_id="HIST-7755",
        source_type=SourceType.HISTORICAL_CASE,
        title="Unverified (No Response): Batch worker OOM 137 on malformed JSON import",
        summary=(
            "Customer on v4.2 reported batch worker pod OOMKill (exit 137) on an import job; "
            "ticket closed with no_response before sample payload was provided."
        ),
        product_area="async-batch-worker",
        affected_versions=["v4.2"],
        fixed_in_version=None,
        environment="kubernetes / linux",
        error_codes=["ERR_WORKER_OOM_137"],
        symptoms=["batch worker killed with exit code 137", "memory spike during json import"],
        keywords=["batch", "worker", "oom", "137", "json", "no_response", "unverified"],
        components=["batch-worker"],
        root_cause="Unverified; sample payload was never uploaded.",
        resolution_or_workaround="Request sanitized payload sample and memory profile before escalating.",
        action_steps=[
            "Request pod memory limits and sanitized sample JSON payload",
        ],
        verification_status=VerificationStatus.UNVERIFIED,
        last_verified_at=None,
        updated_at=_utc(2026, 10, 30, 18, 0),
        status="closed_no_response",
        external_ref="ZD-7755",
        owner_team="Cloud Support",
        severity=SeverityLevel.MEDIUM,
    ),
)


SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario_id": "symptom_to_bug_resolution",
        "name": "Symptom-to-Bug Resolution (v4.2 Batch Worker Pool Exhaustion)",
        "category": "symptom_to_bug",
        "description": (
            "Demonstrates direct matching from runtime symptoms and pool exhaustion errors "
            "on v4.2 to BUG-3312 and mitigation playbook PB-109."
        ),
        "expected_focus": ["BUG-3312", "PB-109", "CASE-9038", "HIST-7701"],
        "ticket": TicketInput(
            ticket_id="DEMO-101",
            subject="v4.2 async batch workers hang after 15 minutes with DB pool timeouts",
            description=(
                "Since upgrading our production cluster to v4.2.1, async batch jobs stall after "
                "running for ~15 minutes during peak webhook traffic. Worker pods stay Ready but "
                "new jobs sit queued and PostgreSQL shows dozens of idle-in-transaction connections."
            ),
            product_area="async-batch-worker",
            product_version="v4.2.1",
            environment="kubernetes / aws-eks",
            error_logs=(
                "ERROR async_executor: ERR_POOL_EXHAUSTED QueuePool limit of size 20 overflow 10 reached\n"
                "WARN api_proxy: PG_TIMEOUT_503 upstream batch-worker timed out after 30000ms"
            ),
            error_codes=["ERR_POOL_EXHAUSTED", "PG_TIMEOUT_503"],
            customer_tier="enterprise",
            reported_severity=SeverityLevel.CRITICAL,
            tags=["batch", "v4.2", "pool-exhaustion"],
            top_k=5,
        ),
    },
    {
        "scenario_id": "active_peer_cases",
        "name": "Active Peer Cases (Emerging v4.3 Webhook HMAC Mismatches)",
        "category": "active_peer_cases",
        "description": (
            "Demonstrates surfacing a cluster of recent open peer incidents (CASE-9041, CASE-9044, "
            "CASE-9047) alongside active investigation BUG-3345."
        ),
        "expected_focus": ["CASE-9041", "CASE-9044", "CASE-9047", "BUG-3345"],
        "ticket": TicketInput(
            ticket_id="DEMO-102",
            subject="Customer webhook endpoints rejecting v4.3 signed events with 401 HMAC mismatch",
            description=(
                "After rolling out v4.3 yesterday, our outbound webhook integration started failing "
                "HMAC verification on customer tickets that contain emoji or accented characters. "
                "Plain ASCII test events validate without issue."
            ),
            product_area="webhooks",
            product_version="v4.3",
            environment="cloud / us-east",
            error_logs="ERR_WEBHOOK_HMAC_INVALID status=401 sig_header=sha256=... payload_encoding=utf-8",
            error_codes=["ERR_WEBHOOK_HMAC_INVALID", "WEBHOOK_401_SIG"],
            customer_tier="enterprise",
            reported_severity=SeverityLevel.HIGH,
            tags=["webhooks", "v4.3", "hmac"],
            top_k=5,
        ),
    },
    {
        "scenario_id": "version_mismatch",
        "name": "Version Mismatch Guardrail (v4.3 TLS Handshake vs. Stale v3.8 Fix)",
        "category": "version_mismatch",
        "description": (
            "Demonstrates flagging stale v3.8 precedents (BUG-2940, HIST-7420) with version mismatch "
            "warnings while prioritizing verified v4.3 guidance (HIST-7888, PB-131)."
        ),
        "expected_focus": ["HIST-7888", "PB-131", "BUG-2940", "HIST-7420"],
        "ticket": TicketInput(
            ticket_id="DEMO-103",
            subject="ERR_TLS_HANDSHAKE behind enterprise inspection proxy on v4.3",
            description=(
                "We deployed v4.3 behind our corporate TLS inspection proxy and ingress connections "
                "immediately abort with SSL_ALERT_40 during handshake. An internal note mentioned an "
                "old nginx cipher override from v3.8—should we apply that?"
            ),
            product_area="edge-ingress",
            product_version="v4.3",
            environment="kubernetes / enterprise-proxy",
            error_logs="TLS error: ERR_TLS_HANDSHAKE SSL_ALERT_40 handshake_failure",
            error_codes=["ERR_TLS_HANDSHAKE", "SSL_ALERT_40"],
            customer_tier="enterprise",
            reported_severity=SeverityLevel.HIGH,
            tags=["tls", "v4.3", "proxy"],
            top_k=5,
        ),
    },
    {
        "scenario_id": "unverified_resolution_demotion",
        "name": "Unverified Resolution Demotion (CSV Export Truncation)",
        "category": "unverified_demotion",
        "description": (
            "Demonstrates demoting an unverified closed_no_response thread (HIST-7804) below "
            "verified precedents (BUG-3277, PB-118, HIST-7850) despite strong keyword overlap."
        ),
        "expected_focus": ["BUG-3277", "PB-118", "HIST-7850", "HIST-7804"],
        "ticket": TicketInput(
            ticket_id="DEMO-104",
            subject="Streaming CSV export cuts off at exactly 100,000 rows on v4.2",
            description=(
                "Our scheduled compliance report downloads cleanly up to 100,000 rows and then "
                "terminates mid-line with STREAM_EOF_EARLY on v4.2.1. Someone suggested disabling gzip "
                "globally—is that verified?"
            ),
            product_area="reporting-export",
            product_version="v4.2.1",
            environment="kubernetes / cloud",
            error_logs="ERR_EXPORT_TRUNCATED STREAM_EOF_EARLY flushed_rows=100000 expected_rows=420000",
            error_codes=["ERR_EXPORT_TRUNCATED", "STREAM_EOF_EARLY"],
            customer_tier="business",
            reported_severity=SeverityLevel.MEDIUM,
            tags=["csv", "export", "v4.2"],
            top_k=5,
        ),
    },
    {
        "scenario_id": "novel_low_confidence",
        "name": "Novel / Low-Confidence Issue (Hardware HSM PKCS#11 Segfault)",
        "category": "novel_issue",
        "description": (
            "Demonstrates triggering NovelIssueGuardrail and surfacing diagnostic playbook PB-204 "
            "when an unfamiliar hardware integration failure has no matching precedent."
        ),
        "expected_focus": ["PB-204"],
        "ticket": TicketInput(
            ticket_id="DEMO-105",
            subject="Key-rotation daemon segfaults in PKCS#11 Luna HSM driver over air-gapped gRPC",
            description=(
                "In our air-gapped GovCloud deployment on v4.3, rotating tenant envelope keys against "
                "a Thales Luna Network HSM via PKCS#11 crashes the crypto-rotator sidecar with SIGSEGV "
                "inside libCryptoki2_64.so right after gRPC mTLS channel renegotiation."
            ),
            product_area="crypto-hsm-rotator",
            product_version="v4.3",
            environment="air-gapped / thales-luna-hsm",
            error_logs=(
                "FATAL crypto-rotator: ERR_PKCS11_HSM_SEGFAULT signal=11 libCryptoki2_64.so+0x4a19c\n"
                "grpc_mtls_renegotiate slot_id=3 session_handle=0x00007f"
            ),
            error_codes=["ERR_PKCS11_HSM_SEGFAULT"],
            customer_tier="govcloud-enterprise",
            reported_severity=SeverityLevel.CRITICAL,
            tags=["hsm", "pkcs11", "segfault", "air-gapped"],
            top_k=5,
        ),
    },
)


def get_records() -> list[PrecedentRecord]:
    """Return deep copies of seed records so retrieval never mutates canonical data."""
    return [record.model_copy(deep=True) for record in RECORDS]


def get_scenarios() -> list[dict[str, Any]]:
    """Return deep copies of demo scenarios so callers cannot mutate presets."""
    return [
        {
            **deepcopy({k: v for k, v in scenario.items() if k != "ticket"}),
            "ticket": scenario["ticket"].model_copy(deep=True),
        }
        for scenario in SCENARIOS
    ]


def get_scenario_by_id(scenario_id: str) -> dict[str, Any] | None:
    """Look up a demo scenario preset by its scenario_id without mutating state."""
    for scenario in SCENARIOS:
        if scenario["scenario_id"] == scenario_id:
            return {
                **deepcopy({k: v for k, v in scenario.items() if k != "ticket"}),
                "ticket": scenario["ticket"].model_copy(deep=True),
            }
    return None
