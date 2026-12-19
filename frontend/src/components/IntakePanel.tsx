import { useEffect, useId, useMemo, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

/**
 * Execution mode values mirrored from backend/app/models.py (ExecutionMode).
 */
export type ExecutionMode = "live_llm" | "fallback";

/**
 * Source types mirrored from backend/app/models.py (SourceType).
 */
export type SourceType =
  | "historical_case"
  | "active_case"
  | "known_bug"
  | "playbook";

/**
 * Severity levels mirrored from backend/app/models.py (SeverityLevel).
 */
export type SeverityLevel = "low" | "medium" | "high" | "critical";

/**
 * Verification states mirrored from backend/app/models.py (VerificationStatus).
 */
export type VerificationStatus =
  | "verified"
  | "unverified"
  | "stale_version"
  | "workaround_only";

/**
 * Human-in-the-loop action types mirrored from backend/app/models.py (ActionType).
 */
export type ActionType =
  | "investigate"
  | "collect_logs"
  | "apply_workaround"
  | "follow_playbook"
  | "link_active_case"
  | "draft_customer_reply"
  | "escalate_engineering"
  | "request_reproduction";

export const SEVERITY_LEVELS: readonly SeverityLevel[] = [
  "low",
  "medium",
  "high",
  "critical",
] as const;

export const SOURCE_TYPES: readonly SourceType[] = [
  "historical_case",
  "active_case",
  "known_bug",
  "playbook",
] as const;

/**
 * Request payload for POST /api/triage mirrored from backend/app/models.py (TicketInput).
 */
export interface TicketInput {
  ticket_id?: string | null;
  subject: string;
  description: string;
  product_area?: string | null;
  product_version?: string | null;
  environment?: string | null;
  error_logs?: string | null;
  error_codes?: string[];
  customer_tier?: string | null;
  reported_severity?: SeverityLevel | null;
  tags?: string[];
  top_k?: number;
  include_sources?: SourceType[];
}

/**
 * Structured signals mirrored from backend/app/models.py (ExtractedSignals).
 */
export interface ExtractedSignals {
  summary: string;
  product_area: string | null;
  detected_version: string | null;
  environment: string | null;
  error_codes: string[];
  symptoms: string[];
  keywords: string[];
  components: string[];
  suspected_severity: SeverityLevel;
  extraction_mode: ExecutionMode;
}

/**
 * Precedent record mirrored from backend/app/models.py (PrecedentRecord).
 */
export interface PrecedentRecord {
  record_id: string;
  source_type: SourceType;
  title: string;
  summary: string;
  product_area: string | null;
  affected_versions: string[];
  fixed_in_version: string | null;
  environment: string | null;
  error_codes: string[];
  symptoms: string[];
  keywords: string[];
  components: string[];
  root_cause: string | null;
  resolution_or_workaround: string | null;
  action_steps: string[];
  verification_status: VerificationStatus;
  last_verified_at: string | null;
  updated_at: string | null;
  status: string | null;
  external_ref: string | null;
  owner_team: string | null;
  severity: SeverityLevel | null;
}

/**
 * Score breakdown mirrored from backend/app/models.py (ScoreBreakdown).
 */
export interface ScoreBreakdown {
  keyword_score: number;
  error_code_score: number;
  symptom_score: number;
  product_area_score: number;
  version_compatibility_score: number;
  semantic_score: number;
  recency_or_verification_score: number;
  total_score: number;
}

/**
 * Ranked precedent match mirrored from backend/app/models.py (PrecedentMatch).
 */
export interface PrecedentMatch {
  rank: number;
  record: PrecedentRecord;
  score: number;
  score_breakdown: ScoreBreakdown;
  why_matched: string[];
  version_or_verification_note: string;
  action_steps: string[];
  recommended_actions: ActionType[];
  version_matched: boolean;
  version_mismatch: boolean;
  is_verified: boolean;
  needs_verification: boolean;
  verification_status: VerificationStatus;
}

/**
 * Novel issue assessment mirrored from backend/app/models.py (NovelIssueGuardrail).
 */
export interface NovelIssueGuardrail {
  is_novel_issue: boolean;
  confidence_level: "high" | "medium" | "low" | "none";
  novelty_score: number;
  reason: string;
  trigger_conditions: string[];
  safe_next_steps: string[];
  escalation_recommended: boolean;
  requires_human_review: true;
}

/**
 * Guardrail flags mirrored from backend/app/models.py (DomainGuardrails).
 */
export interface DomainGuardrails {
  auto_reply_allowed: false;
  auto_bug_close_allowed: false;
  bug_mutation_allowed: false;
  human_approval_required: true;
  blocked_actions: string[];
}

/**
 * Response payload from POST /api/triage mirrored from backend/app/models.py (TriageResponse).
 */
export interface TriageResponse {
  triage_id: string;
  ticket_id: string | null;
  mode: ExecutionMode;
  fallback_reason: string | null;
  extracted_signals: ExtractedSignals;
  matches: PrecedentMatch[];
  novel_issue_guardrail: NovelIssueGuardrail;
  recommended_next_steps: string[];
  draft_internal_note: string | null;
  draft_customer_reply: string | null;
  guardrails: DomainGuardrails;
  latency_ms: number;
  created_at: string;
}

/**
 * Scenario preset item returned by GET /api/scenarios (backend/app/main.py & seed_data.py).
 */
export interface ScenarioPreset {
  scenario_id: string;
  name: string;
  category: string;
  description: string;
  expected_focus: string[];
  ticket: TicketInput;
}

export interface IntakePanelProps {
  /** Base URL for API calls; defaults to relative paths. */
  apiBaseUrl?: string;
  /** Optional externally-controlled triage result; falls back to internal state when omitted. */
  triageResult?: TriageResponse | null;
  /** Callback invoked when POST /api/triage completes successfully. */
  onTriageSuccess?: (response: TriageResponse, submittedTicket: TicketInput) => void;
  /** Callback invoked when POST /api/triage starts. */
  onTriageStart?: (ticket: TicketInput) => void;
  /** Callback invoked when POST /api/triage fails. */
  onTriageError?: (errorMessage: string) => void;
  /** Callback invoked when a preset scenario button is clicked. */
  onScenarioSelect?: (scenario: ScenarioPreset) => void;
  /** Optional initial scenarios to avoid refetching if parent already loaded them. */
  initialScenarios?: ScenarioPreset[];
  /** Optional className applied to the root intake container. */
  className?: string;
}

interface FormState {
  ticket_id: string;
  subject: string;
  description: string;
  product_area: string;
  product_version: string;
  environment: string;
  error_logs: string;
  error_codes_text: string;
  customer_tier: string;
  reported_severity: SeverityLevel | "";
  tags: string[];
  top_k: number;
  include_sources: SourceType[];
}

const EMPTY_FORM_STATE: FormState = {
  ticket_id: "",
  subject: "",
  description: "",
  product_area: "",
  product_version: "",
  environment: "",
  error_logs: "",
  error_codes_text: "",
  customer_tier: "",
  reported_severity: "",
  tags: [],
  top_k: 5,
  include_sources: [...SOURCE_TYPES],
};

function buildApiUrl(baseUrl: string | undefined, path: string): string {
  if (!baseUrl) {
    return path;
  }
  return `${baseUrl.replace(/\/+$/, "")}${path}`;
}

function ticketToFormState(ticket: TicketInput): FormState {
  return {
    ticket_id: ticket.ticket_id ?? "",
    subject: ticket.subject ?? "",
    description: ticket.description ?? "",
    product_area: ticket.product_area ?? "",
    product_version: ticket.product_version ?? "",
    environment: ticket.environment ?? "",
    error_logs: ticket.error_logs ?? "",
    error_codes_text: (ticket.error_codes ?? []).join(", "),
    customer_tier: ticket.customer_tier ?? "",
    reported_severity: ticket.reported_severity ?? "",
    tags: [...(ticket.tags ?? [])],
    top_k: ticket.top_k ?? 5,
    include_sources:
      ticket.include_sources && ticket.include_sources.length > 0
        ? [...ticket.include_sources]
        : [...SOURCE_TYPES],
  };
}

function deriveSubjectFromDescription(description: string): string {
  const firstLine = description
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find((line) => line.length > 0);
  if (!firstLine) {
    return "";
  }
  return firstLine.slice(0, 140);
}

function parseErrorCodes(raw: string): string[] {
  return raw
    .split(/[,\n]+/)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

function extractRecentChangesFromSignals(signals: ExtractedSignals): string[] {
  const changes: string[] = [];
  const segments = signals.summary.split("|").map((part) => part.trim());
  for (const segment of segments) {
    if (segment.toLowerCase().startsWith("recent change:")) {
      const value = segment.slice("recent change:".length).trim();
      if (value) {
        changes.push(value);
      }
    }
  }
  if (
    changes.length === 0 &&
    signals.keywords.some((kw) => kw.toLowerCase() === "recent_change")
  ) {
    changes.push("recent_change detected");
  }
  return changes;
}

function formatErrorDetail(payload: unknown, fallbackStatus: number): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const messages = detail
        .map((item) => {
          if (item && typeof item === "object" && "msg" in item) {
            const loc =
              "loc" in item && Array.isArray((item as { loc: unknown }).loc)
                ? (item as { loc: unknown[] }).loc.join(".")
                : "";
            return loc
              ? `${loc}: ${String((item as { msg: unknown }).msg)}`
              : String((item as { msg: unknown }).msg);
          }
          return JSON.stringify(item);
        })
        .filter(Boolean);
      if (messages.length > 0) {
        return messages.join("; ");
      }
    }
  }
  return `Request failed with status ${fallbackStatus}.`;
}

const styles: Record<string, CSSProperties> = {
  panel: {
    display: "flex",
    flexDirection: "column",
    gap: "16px",
    padding: "20px",
    backgroundColor: "#ffffff",
    border: "1px solid #e2e8f0",
    borderRadius: "12px",
    color: "#0f172a",
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    boxSizing: "border-box",
  },
  headerRow: {
    display: "flex",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: "12px",
    flexWrap: "wrap",
  },
  heading: {
    margin: 0,
    fontSize: "18px",
    fontWeight: 700,
    color: "#0f172a",
  },
  subHeading: {
    margin: "4px 0 0",
    fontSize: "13px",
    color: "#475569",
  },
  modeBadgeBase: {
    display: "inline-flex",
    alignItems: "center",
    gap: "6px",
    padding: "5px 10px",
    borderRadius: "9999px",
    fontSize: "12px",
    fontWeight: 600,
    border: "1px solid transparent",
    whiteSpace: "nowrap",
  },
  modeLive: {
    backgroundColor: "#ecfdf5",
    color: "#065f46",
    borderColor: "#a7f3d0",
  },
  modeFallback: {
    backgroundColor: "#fffbeb",
    color: "#92400e",
    borderColor: "#fde68a",
  },
  modeIdle: {
    backgroundColor: "#f8fafc",
    color: "#475569",
    borderColor: "#cbd5e1",
  },
  modeDot: {
    width: "8px",
    height: "8px",
    borderRadius: "9999px",
    display: "inline-block",
  },
  modeBanner: {
    padding: "10px 12px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
    fontSize: "12px",
    color: "#334155",
    lineHeight: 1.45,
  },
  section: {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
  },
  sectionHeader: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
  },
  sectionLabel: {
    fontSize: "12px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#475569",
  },
  scenarioGrid: {
    display: "flex",
    flexDirection: "column",
    gap: "6px",
  },
  scenarioButton: {
    display: "flex",
    flexDirection: "column",
    alignItems: "flex-start",
    gap: "3px",
    width: "100%",
    padding: "9px 11px",
    borderRadius: "8px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#f8fafc",
    color: "#0f172a",
    textAlign: "left",
    cursor: "pointer",
    transition: "background-color 120ms ease, border-color 120ms ease",
  },
  scenarioButtonActive: {
    borderColor: "#2563eb",
    backgroundColor: "#eff6ff",
  },
  scenarioTitle: {
    fontSize: "13px",
    fontWeight: 600,
    color: "#0f172a",
  },
  scenarioCategory: {
    fontSize: "11px",
    fontWeight: 600,
    color: "#2563eb",
  },
  scenarioDescription: {
    fontSize: "12px",
    color: "#475569",
    lineHeight: 1.35,
  },
  form: {
    display: "flex",
    flexDirection: "column",
    gap: "12px",
  },
  fieldGroup: {
    display: "flex",
    flexDirection: "column",
    gap: "5px",
  },
  label: {
    fontSize: "13px",
    fontWeight: 600,
    color: "#1e293b",
  },
  input: {
    width: "100%",
    padding: "8px 10px",
    borderRadius: "8px",
    border: "1px solid #cbd5e1",
    fontSize: "13px",
    color: "#0f172a",
    backgroundColor: "#ffffff",
    boxSizing: "border-box",
  },
  textarea: {
    width: "100%",
    minHeight: "128px",
    padding: "10px",
    borderRadius: "8px",
    border: "1px solid #cbd5e1",
    fontSize: "13px",
    lineHeight: 1.5,
    color: "#0f172a",
    backgroundColor: "#ffffff",
    resize: "vertical",
    fontFamily: "inherit",
    boxSizing: "border-box",
  },
  twoColRow: {
    display: "grid",
    gridTemplateColumns: "1fr 1fr",
    gap: "10px",
  },
  detailsToggle: {
    alignSelf: "flex-start",
    padding: 0,
    border: "none",
    background: "none",
    color: "#2563eb",
    fontSize: "12px",
    fontWeight: 600,
    cursor: "pointer",
  },
  secondaryBox: {
    display: "flex",
    flexDirection: "column",
    gap: "10px",
    padding: "12px",
    borderRadius: "8px",
    border: "1px solid #e2e8f0",
    backgroundColor: "#f8fafc",
  },
  actionsRow: {
    display: "flex",
    alignItems: "center",
    gap: "10px",
  },
  submitButton: {
    flex: 1,
    padding: "10px 14px",
    borderRadius: "8px",
    border: "none",
    backgroundColor: "#2563eb",
    color: "#ffffff",
    fontSize: "14px",
    fontWeight: 600,
    cursor: "pointer",
  },
  submitButtonDisabled: {
    opacity: 0.6,
    cursor: "not-allowed",
  },
  resetButton: {
    padding: "10px 12px",
    borderRadius: "8px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#334155",
    fontSize: "13px",
    fontWeight: 500,
    cursor: "pointer",
  },
  errorAlert: {
    padding: "10px 12px",
    borderRadius: "8px",
    backgroundColor: "#fef2f2",
    border: "1px solid #fecaca",
    color: "#991b1b",
    fontSize: "12px",
    lineHeight: 1.4,
  },
  signalsCard: {
    display: "flex",
    flexDirection: "column",
    gap: "10px",
    padding: "14px",
    borderRadius: "10px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
  },
  signalGroup: {
    display: "flex",
    flexDirection: "column",
    gap: "5px",
  },
  signalGroupLabel: {
    fontSize: "11px",
    fontWeight: 700,
    color: "#475569",
    textTransform: "uppercase",
    letterSpacing: "0.03em",
  },
  chipRow: {
    display: "flex",
    flexWrap: "wrap",
    gap: "6px",
  },
  chip: {
    display: "inline-flex",
    alignItems: "center",
    padding: "3px 8px",
    borderRadius: "6px",
    fontSize: "12px",
    fontWeight: 500,
    backgroundColor: "#e2e8f0",
    color: "#1e293b",
  },
  chipPrimary: {
    backgroundColor: "#dbeafe",
    color: "#1e40af",
  },
  chipError: {
    backgroundColor: "#fee2e2",
    color: "#991b1b",
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
  },
  chipWarn: {
    backgroundColor: "#fef3c7",
    color: "#92400e",
  },
  chipSuccess: {
    backgroundColor: "#d1fae5",
    color: "#065f46",
  },
  chipMuted: {
    backgroundColor: "#f1f5f9",
    color: "#64748b",
  },
  guardrailNote: {
    fontSize: "11px",
    color: "#475569",
    lineHeight: 1.4,
    borderTop: "1px solid #e2e8f0",
    paddingTop: "8px",
  },
};

/**
 * Left-hand ticket intake pane for Precedent Finder.
 * Loads preset scenarios from GET /api/scenarios, submits TicketInput to POST /api/triage,
 * and renders execution mode plus ExtractedSignals chips.
 */
export function IntakePanel({
  apiBaseUrl,
  triageResult: controlledTriageResult,
  onTriageSuccess,
  onTriageStart,
  onTriageError,
  onScenarioSelect,
  initialScenarios,
  className,
}: IntakePanelProps) {
  const subjectInputId = useId();
  const descriptionInputId = useId();
  const severityInputId = useId();
  const versionInputId = useId();
  const environmentInputId = useId();
  const productAreaInputId = useId();
  const errorCodesInputId = useId();
  const errorLogsInputId = useId();

  const [scenarios, setScenarios] = useState<ScenarioPreset[]>(
    initialScenarios ?? [],
  );
  const [scenariosLoading, setScenariosLoading] = useState<boolean>(
    !initialScenarios,
  );
  const [scenariosError, setScenariosError] = useState<string | null>(null);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string | null>(
    null,
  );

  const [formState, setFormState] = useState<FormState>(EMPTY_FORM_STATE);
  const [showExtraContext, setShowExtraContext] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [internalTriageResult, setInternalTriageResult] =
    useState<TriageResponse | null>(null);

  const activeTriageResult =
    controlledTriageResult !== undefined
      ? controlledTriageResult
      : internalTriageResult;

  const loadScenarios = async (signal?: AbortSignal) => {
    setScenariosLoading(true);
    setScenariosError(null);
    try {
      const response = await fetch(buildApiUrl(apiBaseUrl, "/api/scenarios"), {
        method: "GET",
        headers: { Accept: "application/json" },
        signal,
      });
      if (!response.ok) {
        const body: unknown = await response.json().catch(() => null);
        throw new Error(formatErrorDetail(body, response.status));
      }
      const data = (await response.json()) as ScenarioPreset[];
      setScenarios(Array.isArray(data) ? data : []);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      const message =
        err instanceof Error ? err.message : "Failed to load demo scenarios.";
      setScenariosError(message);
    } finally {
      setScenariosLoading(false);
    }
  };

  useEffect(() => {
    if (initialScenarios) {
      return;
    }
    const controller = new AbortController();
    void loadScenarios(controller.signal);
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [apiBaseUrl]);

  const handleSelectScenario = (scenario: ScenarioPreset) => {
    setSelectedScenarioId(scenario.scenario_id);
    setFormState(ticketToFormState(scenario.ticket));
    setSubmitError(null);
    onScenarioSelect?.(scenario);
  };

  const handleReset = () => {
    setSelectedScenarioId(null);
    setFormState(EMPTY_FORM_STATE);
    setSubmitError(null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedDescription = formState.description.trim();
    if (!trimmedDescription) {
      const msg = "Please enter a ticket problem statement before triaging.";
      setSubmitError(msg);
      onTriageError?.(msg);
      return;
    }

    const resolvedSubject =
      formState.subject.trim() || deriveSubjectFromDescription(trimmedDescription);
    if (!resolvedSubject) {
      const msg = "Please provide a ticket subject or problem statement.";
      setSubmitError(msg);
      onTriageError?.(msg);
      return;
    }

    const payload: TicketInput = {
      ticket_id: formState.ticket_id.trim() || null,
      subject: resolvedSubject.slice(0, 300),
      description: trimmedDescription.slice(0, 10000),
      product_area: formState.product_area.trim() || null,
      product_version: formState.product_version.trim() || null,
      environment: formState.environment.trim() || null,
      error_logs: formState.error_logs.trim() || null,
      error_codes: parseErrorCodes(formState.error_codes_text),
      customer_tier: formState.customer_tier.trim() || null,
      reported_severity:
        formState.reported_severity === "" ? null : formState.reported_severity,
      tags: formState.tags,
      top_k: formState.top_k,
      include_sources:
        formState.include_sources.length > 0
          ? formState.include_sources
          : [...SOURCE_TYPES],
    };

    setIsSubmitting(true);
    setSubmitError(null);
    onTriageStart?.(payload);

    try {
      const response = await fetch(buildApiUrl(apiBaseUrl, "/api/triage"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const body: unknown = await response.json().catch(() => null);
        throw new Error(formatErrorDetail(body, response.status));
      }

      const result = (await response.json()) as TriageResponse;
      setInternalTriageResult(result);
      onTriageSuccess?.(result, payload);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to triage ticket.";
      setSubmitError(message);
      onTriageError?.(message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const recentChanges = useMemo(() => {
    if (!activeTriageResult) {
      return [];
    }
    return extractRecentChangesFromSignals(activeTriageResult.extracted_signals);
  }, [activeTriageResult]);

  const isNovelOrAmbiguous = useMemo(() => {
    if (!activeTriageResult) {
      return false;
    }
    return (
      activeTriageResult.novel_issue_guardrail.is_novel_issue ||
      activeTriageResult.extracted_signals.keywords.some(
        (kw) => kw.toLowerCase() === "novel_or_ambiguous",
      )
    );
  }, [activeTriageResult]);

  const executionMode: ExecutionMode | null = activeTriageResult
    ? activeTriageResult.mode
    : null;

  const modeBadgeStyle: CSSProperties = {
    ...styles.modeBadgeBase,
    ...(executionMode === "live_llm"
      ? styles.modeLive
      : executionMode === "fallback"
        ? styles.modeFallback
        : styles.modeIdle),
  };

  const modeDotColor =
    executionMode === "live_llm"
      ? "#10b981"
      : executionMode === "fallback"
        ? "#f59e0b"
        : "#94a3b8";

  return (
    <aside
      aria-label="Ticket Intake Pane"
      className={className}
      style={styles.panel}
    >
      <div style={styles.headerRow}>
        <div>
          <h2 style={styles.heading}>Ticket Intake</h2>
          <p style={styles.subHeading}>
            Load a demo scenario or paste a customer problem statement to extract
            signals and search precedents.
          </p>
        </div>

        <div
          role="status"
          aria-live="polite"
          data-execution-mode={executionMode ?? "idle"}
          style={modeBadgeStyle}
          title={
            activeTriageResult?.fallback_reason ??
            "Execution mode reported by POST /api/triage"
          }
        >
          <span
            style={{ ...styles.modeDot, backgroundColor: modeDotColor }}
            aria-hidden="true"
          />
          <span>
            Mode:{" "}
            {executionMode === "live_llm"
              ? "live_llm"
              : executionMode === "fallback"
                ? "fallback"
                : "awaiting triage"}
          </span>
        </div>
      </div>

      {activeTriageResult && (
        <div style={styles.modeBanner}>
          <strong>
            {activeTriageResult.mode === "live_llm"
              ? "Live LLM pipeline active"
              : "Deterministic fallback active"}
          </strong>
          {" · "}
          Extraction:{" "}
          <code>{activeTriageResult.extracted_signals.extraction_mode}</code>
          {" · "}
          Latency: <code>{activeTriageResult.latency_ms} ms</code>
          {activeTriageResult.fallback_reason && (
            <div style={{ marginTop: "4px", color: "#92400e" }}>
              {activeTriageResult.fallback_reason}
            </div>
          )}
        </div>
      )}

      <section aria-label="Preset Scenarios" style={styles.section}>
        <div style={styles.sectionHeader}>
          <span style={styles.sectionLabel}>Preset Scenarios</span>
          {scenariosError && (
            <button
              type="button"
              onClick={() => void loadScenarios()}
              style={styles.detailsToggle}
            >
              Retry
            </button>
          )}
        </div>

        {scenariosLoading && (
          <div style={{ fontSize: "12px", color: "#64748b" }}>
            Loading preset scenarios...
          </div>
        )}

        {scenariosError && (
          <div role="alert" style={styles.errorAlert}>
            Could not load scenarios: {scenariosError}
          </div>
        )}

        {!scenariosLoading && !scenariosError && scenarios.length === 0 && (
          <div style={{ fontSize: "12px", color: "#64748b" }}>
            No preset scenarios available.
          </div>
        )}

        {scenarios.length > 0 && (
          <div style={styles.scenarioGrid}>
            {scenarios.map((scenario) => {
              const isSelected = selectedScenarioId === scenario.scenario_id;
              return (
                <button
                  key={scenario.scenario_id}
                  type="button"
                  onClick={() => handleSelectScenario(scenario)}
                  aria-pressed={isSelected}
                  style={{
                    ...styles.scenarioButton,
                    ...(isSelected ? styles.scenarioButtonActive : undefined),
                  }}
                >
                  <span style={styles.scenarioCategory}>
                    {scenario.category}
                  </span>
                  <span style={styles.scenarioTitle}>{scenario.name}</span>
                  <span style={styles.scenarioDescription}>
                    {scenario.description}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </section>

      <form onSubmit={handleSubmit} style={styles.form} noValidate>
        <div style={styles.fieldGroup}>
          <label htmlFor={subjectInputId} style={styles.label}>
            Ticket Subject
          </label>
          <input
            id={subjectInputId}
            name="subject"
            type="text"
            maxLength={300}
            value={formState.subject}
            onChange={(e) =>
              setFormState((prev) => ({ ...prev, subject: e.target.value }))
            }
            placeholder="Brief summary (auto-derived from first line if left blank)"
            style={styles.input}
          />
        </div>

        <div style={styles.fieldGroup}>
          <label htmlFor={descriptionInputId} style={styles.label}>
            Ticket Problem Statement *
          </label>
          <textarea
            id={descriptionInputId}
            name="description"
            required
            maxLength={10000}
            value={formState.description}
            onChange={(e) =>
              setFormState((prev) => ({ ...prev, description: e.target.value }))
            }
            placeholder="Describe customer symptoms, timeline, recent upgrades/changes, and observed error behavior..."
            style={styles.textarea}
          />
        </div>

        <div style={styles.twoColRow}>
          <div style={styles.fieldGroup}>
            <label htmlFor={severityInputId} style={styles.label}>
              Severity
            </label>
            <select
              id={severityInputId}
              name="reported_severity"
              value={formState.reported_severity}
              onChange={(e) =>
                setFormState((prev) => ({
                  ...prev,
                  reported_severity: e.target.value as SeverityLevel | "",
                }))
              }
              style={styles.input}
            >
              <option value="">Auto-infer severity</option>
              {SEVERITY_LEVELS.map((level) => (
                <option key={level} value={level}>
                  {level}
                </option>
              ))}
            </select>
          </div>

          <div style={styles.fieldGroup}>
            <label htmlFor={versionInputId} style={styles.label}>
              Product Version
            </label>
            <input
              id={versionInputId}
              name="product_version"
              type="text"
              maxLength={64}
              value={formState.product_version}
              onChange={(e) =>
                setFormState((prev) => ({
                  ...prev,
                  product_version: e.target.value,
                }))
              }
              placeholder="e.g. v4.2.1 or v4.3"
              style={styles.input}
            />
          </div>
        </div>

        <button
          type="button"
          onClick={() => setShowExtraContext((prev) => !prev)}
          aria-expanded={showExtraContext}
          style={styles.detailsToggle}
        >
          {showExtraContext
            ? "Hide optional diagnostic context"
            : "Show optional diagnostic context (area, environment, error logs)"}
        </button>

        {showExtraContext && (
          <div style={styles.secondaryBox}>
            <div style={styles.twoColRow}>
              <div style={styles.fieldGroup}>
                <label htmlFor={productAreaInputId} style={styles.label}>
                  Product Area
                </label>
                <input
                  id={productAreaInputId}
                  name="product_area"
                  type="text"
                  maxLength={120}
                  value={formState.product_area}
                  onChange={(e) =>
                    setFormState((prev) => ({
                      ...prev,
                      product_area: e.target.value,
                    }))
                  }
                  placeholder="e.g. async-batch-worker"
                  style={styles.input}
                />
              </div>

              <div style={styles.fieldGroup}>
                <label htmlFor={environmentInputId} style={styles.label}>
                  Environment
                </label>
                <input
                  id={environmentInputId}
                  name="environment"
                  type="text"
                  maxLength={120}
                  value={formState.environment}
                  onChange={(e) =>
                    setFormState((prev) => ({
                      ...prev,
                      environment: e.target.value,
                    }))
                  }
                  placeholder="e.g. kubernetes / aws-eks"
                  style={styles.input}
                />
              </div>
            </div>

            <div style={styles.fieldGroup}>
              <label htmlFor={errorCodesInputId} style={styles.label}>
                Error Codes
              </label>
              <input
                id={errorCodesInputId}
                name="error_codes"
                type="text"
                value={formState.error_codes_text}
                onChange={(e) =>
                  setFormState((prev) => ({
                    ...prev,
                    error_codes_text: e.target.value,
                  }))
                }
                placeholder="Comma-separated, e.g. ERR_POOL_EXHAUSTED, PG_TIMEOUT_503"
                style={styles.input}
              />
            </div>

            <div style={styles.fieldGroup}>
              <label htmlFor={errorLogsInputId} style={styles.label}>
                Error Logs
              </label>
              <textarea
                id={errorLogsInputId}
                name="error_logs"
                maxLength={20000}
                value={formState.error_logs}
                onChange={(e) =>
                  setFormState((prev) => ({
                    ...prev,
                    error_logs: e.target.value,
                  }))
                }
                placeholder="Optional stack trace or log snippet..."
                style={{ ...styles.textarea, minHeight: "76px" }}
              />
            </div>
          </div>
        )}

        {submitError && (
          <div role="alert" style={styles.errorAlert}>
            {submitError}
          </div>
        )}

        <div style={styles.actionsRow}>
          <button
            type="submit"
            disabled={isSubmitting || !formState.description.trim()}
            style={{
              ...styles.submitButton,
              ...(isSubmitting || !formState.description.trim()
                ? styles.submitButtonDisabled
                : undefined),
            }}
          >
            {isSubmitting ? "Triaging Ticket..." : "Triage Ticket"}
          </button>
          <button
            type="button"
            onClick={handleReset}
            disabled={isSubmitting}
            style={styles.resetButton}
          >
            Clear
          </button>
        </div>
      </form>

      <section aria-label="Extracted Signals" style={styles.signalsCard}>
        <div style={styles.sectionHeader}>
          <span style={styles.sectionLabel}>Extracted Signals</span>
          {activeTriageResult && (
            <span style={{ ...styles.chip, ...styles.chipPrimary }}>
              suspected_severity:{" "}
              {activeTriageResult.extracted_signals.suspected_severity}
            </span>
          )}
        </div>

        {!activeTriageResult ? (
          <div style={{ fontSize: "12px", color: "#64748b" }}>
            Submit a ticket to view extracted component, version, symptom, error
            signature, environment, recent change, and novelty chips.
          </div>
        ) : (
          <>
            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>
                Component &amp; Product Area
              </span>
              <div style={styles.chipRow}>
                {activeTriageResult.extracted_signals.product_area && (
                  <span style={{ ...styles.chip, ...styles.chipPrimary }}>
                    area: {activeTriageResult.extracted_signals.product_area}
                  </span>
                )}
                {activeTriageResult.extracted_signals.components.map((comp) => (
                  <span
                    key={comp}
                    style={{ ...styles.chip, ...styles.chipPrimary }}
                  >
                    {comp}
                  </span>
                ))}
                {!activeTriageResult.extracted_signals.product_area &&
                  activeTriageResult.extracted_signals.components.length ===
                    0 && (
                    <span style={{ ...styles.chip, ...styles.chipMuted }}>
                      none detected
                    </span>
                  )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>Version</span>
              <div style={styles.chipRow}>
                {activeTriageResult.extracted_signals.detected_version ? (
                  <span style={{ ...styles.chip, ...styles.chipPrimary }}>
                    {activeTriageResult.extracted_signals.detected_version}
                  </span>
                ) : (
                  <span style={{ ...styles.chip, ...styles.chipMuted }}>
                    not specified
                  </span>
                )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>Symptoms</span>
              <div style={styles.chipRow}>
                {activeTriageResult.extracted_signals.symptoms.length > 0 ? (
                  activeTriageResult.extracted_signals.symptoms.map(
                    (symptom) => (
                      <span key={symptom} style={styles.chip}>
                        {symptom}
                      </span>
                    ),
                  )
                ) : (
                  <span style={{ ...styles.chip, ...styles.chipMuted }}>
                    none extracted
                  </span>
                )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>
                Error Signatures (error_codes)
              </span>
              <div style={styles.chipRow}>
                {activeTriageResult.extracted_signals.error_codes.length > 0 ? (
                  activeTriageResult.extracted_signals.error_codes.map(
                    (code) => (
                      <span
                        key={code}
                        style={{ ...styles.chip, ...styles.chipError }}
                      >
                        {code}
                      </span>
                    ),
                  )
                ) : (
                  <span style={{ ...styles.chip, ...styles.chipMuted }}>
                    none detected
                  </span>
                )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>Environment</span>
              <div style={styles.chipRow}>
                {activeTriageResult.extracted_signals.environment ? (
                  <span style={styles.chip}>
                    {activeTriageResult.extracted_signals.environment}
                  </span>
                ) : (
                  <span style={{ ...styles.chip, ...styles.chipMuted }}>
                    not detected
                  </span>
                )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>Recent Changes</span>
              <div style={styles.chipRow}>
                {recentChanges.length > 0 ? (
                  recentChanges.map((change) => (
                    <span
                      key={change}
                      style={{ ...styles.chip, ...styles.chipWarn }}
                    >
                      {change}
                    </span>
                  ))
                ) : (
                  <span style={{ ...styles.chip, ...styles.chipMuted }}>
                    none detected
                  </span>
                )}
              </div>
            </div>

            <div style={styles.signalGroup}>
              <span style={styles.signalGroupLabel}>
                Novel / Ambiguous Guardrail
              </span>
              <div style={styles.chipRow}>
                <span
                  style={{
                    ...styles.chip,
                    ...(isNovelOrAmbiguous
                      ? styles.chipWarn
                      : styles.chipSuccess),
                  }}
                >
                  is_novel_or_ambiguous: {String(isNovelOrAmbiguous)}
                </span>
                <span style={styles.chip}>
                  confidence:{" "}
                  {activeTriageResult.novel_issue_guardrail.confidence_level}
                </span>
              </div>
            </div>

            <div style={styles.guardrailNote}>
              Human review required (
              <code>
                auto_reply_allowed={String(
                  activeTriageResult.guardrails.auto_reply_allowed,
                )}
              </code>
              ,{" "}
              <code>
                auto_bug_close_allowed=
                {String(activeTriageResult.guardrails.auto_bug_close_allowed)}
              </code>
              ).
            </div>
          </>
        )}
      </section>
    </aside>
  );
}

export default IntakePanel;
