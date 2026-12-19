"""Single source of truth for Precedent Finder schemas, enums, and domain guardrails."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


ExecutionMode = Literal["live_llm", "fallback"]

FORBIDDEN_ACTION_IDENTIFIERS: frozenset[str] = frozenset(
    {
        "auto_reply",
        "auto_send_reply",
        "send_customer_reply",
        "auto_close_bug",
        "close_bug",
        "close_engineering_bug",
        "mutate_bug",
        "update_bug_status",
    }
)

_FORBIDDEN_STEP_PATTERN = re.compile(
    r"(?<!never\s)(?<!do\snot\s)(?<!don't\s)(?<!no\s)"
    r"\b(?:auto[-_\s]?(?:send|reply|close|mutate)|automatically\s+(?:send|reply|close|mutate))\b",
    re.IGNORECASE,
)


def _validate_safe_action_steps(steps: list[str]) -> list[str]:
    """Reject action steps that instruct auto-replying or auto-closing/mutating bugs."""
    for step in steps:
        normalized = step.strip().lower()
        if normalized in FORBIDDEN_ACTION_IDENTIFIERS:
            raise ValueError(
                f"Forbidden out-of-scope action '{step}': auto-reply and bug mutation are disallowed."
            )
        if _FORBIDDEN_STEP_PATTERN.search(step):
            raise ValueError(
                f"Forbidden out-of-scope action step '{step}': "
                "never auto-send customer replies or auto-close/mutate engineering bugs."
            )
    return steps


class StrictSchema(BaseModel):
    """Base model enforcing strict field names and whitespace normalization."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        populate_by_name=True,
    )


class SourceType(str, Enum):
    """Supported precedent knowledge sources."""

    HISTORICAL_CASE = "historical_case"
    ACTIVE_CASE = "active_case"
    KNOWN_BUG = "known_bug"
    PLAYBOOK = "playbook"


class SeverityLevel(str, Enum):
    """Normalized ticket and bug severity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class VerificationStatus(str, Enum):
    """Verification state of a precedent record relative to current versions."""

    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    STALE_VERSION = "stale_version"
    WORKAROUND_ONLY = "workaround_only"


class ActionType(str, Enum):
    """Human-in-the-loop actions permitted by domain guardrails."""

    INVESTIGATE = "investigate"
    COLLECT_LOGS = "collect_logs"
    APPLY_WORKAROUND = "apply_workaround"
    FOLLOW_PLAYBOOK = "follow_playbook"
    LINK_ACTIVE_CASE = "link_active_case"
    DRAFT_CUSTOMER_REPLY = "draft_customer_reply"
    ESCALATE_ENGINEERING = "escalate_engineering"
    REQUEST_REPRODUCTION = "request_reproduction"


class FeedbackDecision(str, Enum):
    """Support engineer feedback classification on a triage result or match."""

    HELPFUL = "helpful"
    NOT_HELPFUL = "not_helpful"
    PARTIAL = "partial"
    FALSE_POSITIVE = "false_positive"
    ESCALATED_NOVEL = "escalated_novel"


class TicketInput(StrictSchema):
    """Incoming support ticket payload submitted for precedent search and triage."""

    ticket_id: str | None = Field(default=None, max_length=128)
    subject: str = Field(..., min_length=1, max_length=300)
    description: str = Field(..., min_length=1, max_length=10000)
    product_area: str | None = Field(default=None, max_length=120)
    product_version: str | None = Field(default=None, max_length=64)
    environment: str | None = Field(default=None, max_length=120)
    error_logs: str | None = Field(default=None, max_length=20000)
    error_codes: list[str] = Field(default_factory=list)
    customer_tier: str | None = Field(default=None, max_length=64)
    reported_severity: SeverityLevel | None = Field(default=None)
    tags: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    include_sources: list[SourceType] = Field(
        default_factory=lambda: list(SourceType),
        min_length=1,
    )


class ExtractedSignals(StrictSchema):
    """Structured diagnostic signals extracted from a support ticket."""

    summary: str = Field(..., min_length=1, max_length=1000)
    product_area: str | None = Field(default=None, max_length=120)
    detected_version: str | None = Field(default=None, max_length=64)
    environment: str | None = Field(default=None, max_length=120)
    error_codes: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)
    suspected_severity: SeverityLevel = Field(default=SeverityLevel.MEDIUM)
    extraction_mode: ExecutionMode = Field(default="fallback")


class PrecedentRecord(StrictSchema):
    """Canonical precedent item across historical cases, active cases, known bugs, and playbooks."""

    record_id: str = Field(..., min_length=1, max_length=128)
    source_type: SourceType
    title: str = Field(..., min_length=1, max_length=300)
    summary: str = Field(..., min_length=1, max_length=4000)
    product_area: str | None = Field(default=None, max_length=120)
    affected_versions: list[str] = Field(default_factory=list)
    fixed_in_version: str | None = Field(default=None, max_length=64)
    environment: str | None = Field(default=None, max_length=120)
    error_codes: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)
    root_cause: str | None = Field(default=None, max_length=2000)
    resolution_or_workaround: str | None = Field(default=None, max_length=4000)
    action_steps: list[str] = Field(default_factory=list)
    verification_status: VerificationStatus = Field(default=VerificationStatus.UNVERIFIED)
    last_verified_at: datetime | None = Field(default=None)
    updated_at: datetime | None = Field(default=None)
    status: str | None = Field(default=None, max_length=64)
    external_ref: str | None = Field(default=None, max_length=256)
    owner_team: str | None = Field(default=None, max_length=120)
    severity: SeverityLevel | None = Field(default=None)

    @field_validator("action_steps")
    @classmethod
    def check_action_steps_safe(cls, value: list[str]) -> list[str]:
        return _validate_safe_action_steps(value)


class ScoreBreakdown(StrictSchema):
    """Deterministic component scores contributing to a precedent match score."""

    keyword_score: float = Field(default=0.0, ge=0.0, le=1.0)
    error_code_score: float = Field(default=0.0, ge=0.0, le=1.0)
    symptom_score: float = Field(default=0.0, ge=0.0, le=1.0)
    product_area_score: float = Field(default=0.0, ge=0.0, le=1.0)
    version_compatibility_score: float = Field(default=0.0, ge=0.0, le=1.0)
    semantic_score: float = Field(default=0.0, ge=0.0, le=1.0)
    recency_or_verification_score: float = Field(default=0.0, ge=0.0, le=1.0)
    total_score: float = Field(default=0.0, ge=0.0, le=1.0)


class PrecedentMatch(StrictSchema):
    """Ranked precedent candidate with explainability, version flags, and safe action steps."""

    rank: int = Field(default=1, ge=1)
    record: PrecedentRecord
    score: float = Field(..., ge=0.0, le=1.0)
    score_breakdown: ScoreBreakdown
    why_matched: list[str] = Field(default_factory=list)
    version_or_verification_note: str = Field(..., min_length=1, max_length=1000)
    action_steps: list[str] = Field(default_factory=list)
    recommended_actions: list[ActionType] = Field(default_factory=list)
    version_matched: bool = Field(default=False)
    version_mismatch: bool = Field(default=False)
    is_verified: bool = Field(default=False)
    needs_verification: bool = Field(default=True)
    verification_status: VerificationStatus = Field(default=VerificationStatus.UNVERIFIED)

    @field_validator("action_steps")
    @classmethod
    def check_action_steps_safe(cls, value: list[str]) -> list[str]:
        return _validate_safe_action_steps(value)


class NovelIssueGuardrail(StrictSchema):
    """Guardrail assessment triggered when ticket evidence indicates an unfamiliar or novel issue."""

    is_novel_issue: bool = Field(default=False)
    confidence_level: Literal["high", "medium", "low", "none"] = Field(default="low")
    novelty_score: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str = Field(..., min_length=1, max_length=1000)
    trigger_conditions: list[str] = Field(default_factory=list)
    safe_next_steps: list[str] = Field(default_factory=list)
    escalation_recommended: bool = Field(default=False)
    requires_human_review: Literal[True] = Field(default=True)

    @field_validator("safe_next_steps")
    @classmethod
    def check_safe_next_steps(cls, value: list[str]) -> list[str]:
        return _validate_safe_action_steps(value)


class DomainGuardrails(StrictSchema):
    """Explicit runtime enforcement flags preventing autonomous customer replies or bug mutations."""

    auto_reply_allowed: Literal[False] = Field(default=False)
    auto_bug_close_allowed: Literal[False] = Field(default=False)
    bug_mutation_allowed: Literal[False] = Field(default=False)
    human_approval_required: Literal[True] = Field(default=True)
    blocked_actions: list[str] = Field(
        default_factory=lambda: sorted(FORBIDDEN_ACTION_IDENTIFIERS)
    )


class TriageResponse(StrictSchema):
    """Top-level response returned by the precedent triage workflow."""

    triage_id: str = Field(..., min_length=1, max_length=128)
    ticket_id: str | None = Field(default=None, max_length=128)
    mode: Literal["live_llm", "fallback"]
    fallback_reason: str | None = Field(default=None, max_length=500)
    extracted_signals: ExtractedSignals
    matches: list[PrecedentMatch] = Field(default_factory=list)
    novel_issue_guardrail: NovelIssueGuardrail
    recommended_next_steps: list[str] = Field(default_factory=list)
    draft_internal_note: str | None = Field(default=None, max_length=4000)
    draft_customer_reply: str | None = Field(
        default=None,
        max_length=4000,
        description="Human-editable draft only; never auto-sent to customers.",
    )
    guardrails: DomainGuardrails = Field(default_factory=DomainGuardrails)
    latency_ms: float = Field(default=0.0, ge=0.0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("recommended_next_steps")
    @classmethod
    def check_recommended_next_steps_safe(cls, value: list[str]) -> list[str]:
        return _validate_safe_action_steps(value)


class FeedbackEvent(StrictSchema):
    """Human feedback event recorded against a triage result or precedent match."""

    feedback_id: str | None = Field(default=None, max_length=128)
    triage_id: str = Field(..., min_length=1, max_length=128)
    ticket_id: str | None = Field(default=None, max_length=128)
    record_id: str | None = Field(default=None, max_length=128)
    source_type: SourceType | None = Field(default=None)
    decision: FeedbackDecision
    was_version_accurate: bool | None = Field(default=None)
    notes: str | None = Field(default=None, max_length=2000)
    reviewer_id: str | None = Field(default=None, max_length=128)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FeedbackReceipt(StrictSchema):
    """Acknowledgement returned when a feedback event is stored."""

    feedback_id: str = Field(..., min_length=1, max_length=128)
    recorded: Literal[True] = Field(default=True)
    triage_id: str = Field(..., min_length=1, max_length=128)
    decision: FeedbackDecision
    created_at: datetime


class SourceBreakdownMetrics(StrictSchema):
    """Aggregated match and feedback statistics for a single precedent source type."""

    source_type: SourceType
    match_count: int = Field(default=0, ge=0)
    helpful_count: int = Field(default=0, ge=0)
    not_helpful_count: int = Field(default=0, ge=0)
    avg_score: float = Field(default=0.0, ge=0.0, le=1.0)


class ModeBreakdownMetrics(StrictSchema):
    """Counts of triage executions by execution mode."""

    live_llm_count: int = Field(default=0, ge=0)
    fallback_count: int = Field(default=0, ge=0)


class MetricsSummary(StrictSchema):
    """System-wide triage, feedback, latency, and guardrail compliance metrics."""

    total_triages: int = Field(default=0, ge=0)
    total_feedback_events: int = Field(default=0, ge=0)
    helpful_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    novel_issue_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    avg_top_score: float = Field(default=0.0, ge=0.0, le=1.0)
    avg_latency_ms: float = Field(default=0.0, ge=0.0)
    mode_breakdown: ModeBreakdownMetrics = Field(default_factory=ModeBreakdownMetrics)
    source_breakdown: list[SourceBreakdownMetrics] = Field(default_factory=list)
    guardrail_blocks_enforced: int = Field(default=0, ge=0)
    auto_replies_sent: Literal[0] = Field(default=0)
    auto_bugs_closed: Literal[0] = Field(default=0)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
