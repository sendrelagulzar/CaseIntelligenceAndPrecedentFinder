import { useId, useState } from "react";
import type { CSSProperties } from "react";
import type { SourceType } from "./IntakePanel";

/**
 * Canonical feedback decision values mirrored from backend/app/models.py (FeedbackDecision).
 */
export type FeedbackDecision =
  | "helpful"
  | "not_helpful"
  | "partial"
  | "false_positive"
  | "escalated_novel";

/**
 * Supported TSR feedback decision aliases normalized by backend/app/main.py (_FEEDBACK_DECISION_ALIASES).
 */
export type FeedbackDecisionAlias =
  | "confirmed_fix"
  | "linked_duplicate"
  | "flagged_gap";

const TSR_FEEDBACK_ACTIONS: readonly {
  decision: FeedbackDecisionAlias;
  label: string;
  description: string;
}[] = [
  {
    decision: "confirmed_fix",
    label: "Confirmed Fix",
    description: "Precedent resolved or accurately explains this ticket.",
  },
  {
    decision: "linked_duplicate",
    label: "Linked Duplicate",
    description: "Ticket matches this active or historical duplicate case.",
  },
  {
    decision: "flagged_gap",
    label: "Flagged Gap",
    description: "Precedent is missing coverage or needs engineering escalation.",
  },
] as const;

/**
 * Request payload for POST /api/feedback mirrored from backend/app/models.py (FeedbackEvent)
 * and backend/app/main.py (_normalize_feedback_payload).
 */
export interface FeedbackEventPayload {
  feedback_id?: string | null;
  triage_id: string;
  ticket_id?: string | null;
  record_id?: string | null;
  source_type?: SourceType | null;
  decision: FeedbackDecision | FeedbackDecisionAlias;
  was_version_accurate?: boolean | null;
  notes?: string | null;
  reviewer_id?: string | null;
}

/**
 * Acknowledgement returned by POST /api/feedback mirrored from backend/app/models.py (FeedbackReceipt).
 */
export interface FeedbackReceipt {
  feedback_id: string;
  recorded: true;
  triage_id: string;
  decision: FeedbackDecision;
  created_at: string;
}

export interface FeedbackBarProps {
  /** Required triage identifier returned by POST /api/triage. */
  triageId: string;
  /** Optional ticket identifier associated with the triage run. */
  ticketId?: string | null;
  /** Optional precedent record identifier (when feedback targets a specific match card). */
  recordId?: string | null;
  /** Optional precedent source type (known_bug, playbook, historical_case, active_case). */
  sourceType?: SourceType | null;
  /** Optional base URL for API requests; defaults to relative /api/feedback. */
  apiBaseUrl?: string;
  /** Optional reviewer identifier recorded on FeedbackEvent.reviewer_id. */
  reviewerId?: string | null;
  /** Optional callback invoked when POST /api/feedback succeeds. */
  onFeedbackSuccess?: (
    receipt: FeedbackReceipt,
    submittedAction: FeedbackDecisionAlias,
  ) => void;
  /** Optional callback invoked when POST /api/feedback fails. */
  onFeedbackError?: (errorMessage: string) => void;
  /** Optional CSS class name for the feedback bar container. */
  className?: string;
}

function buildFeedbackUrl(baseUrl: string | undefined): string {
  if (!baseUrl) {
    return "/api/feedback";
  }
  return `${baseUrl.replace(/\/+$/, "")}/api/feedback`;
}

function formatFeedbackError(payload: unknown, statusCode: number): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const parts = detail
        .map((entry) => {
          if (entry && typeof entry === "object" && "msg" in entry) {
            const loc =
              "loc" in entry && Array.isArray((entry as { loc: unknown }).loc)
                ? (entry as { loc: unknown[] }).loc.join(".")
                : "";
            const msg = String((entry as { msg: unknown }).msg);
            return loc ? `${loc}: ${msg}` : msg;
          }
          return JSON.stringify(entry);
        })
        .filter(Boolean);
      if (parts.length > 0) {
        return parts.join("; ");
      }
    }
  }
  return `Feedback request failed with status ${statusCode}.`;
}

const styles: Record<string, CSSProperties> = {
  container: {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
    padding: "10px 12px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  },
  topRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
  },
  label: {
    fontSize: "11px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#475569",
  },
  controlsRow: {
    display: "flex",
    alignItems: "center",
    gap: "6px",
    flexWrap: "wrap",
  },
  button: {
    display: "inline-flex",
    alignItems: "center",
    gap: "5px",
    padding: "6px 10px",
    borderRadius: "7px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#1e293b",
    fontSize: "12px",
    fontWeight: 600,
    cursor: "pointer",
    transition: "background-color 120ms ease, border-color 120ms ease",
  },
  buttonConfirmedFixActive: {
    backgroundColor: "#ecfdf5",
    borderColor: "#10b981",
    color: "#065f46",
  },
  buttonLinkedDuplicateActive: {
    backgroundColor: "#eff6ff",
    borderColor: "#3b82f6",
    color: "#1e40af",
  },
  buttonFlaggedGapActive: {
    backgroundColor: "#fffbeb",
    borderColor: "#f59e0b",
    color: "#92400e",
  },
  buttonDisabled: {
    opacity: 0.6,
    cursor: "not-allowed",
  },
  linkToggle: {
    padding: 0,
    border: "none",
    background: "none",
    color: "#2563eb",
    fontSize: "11px",
    fontWeight: 600,
    cursor: "pointer",
  },
  detailsPanel: {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
    paddingTop: "6px",
    borderTop: "1px solid #e2e8f0",
  },
  versionCheckRow: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    flexWrap: "wrap",
    fontSize: "12px",
    color: "#334155",
  },
  select: {
    padding: "4px 8px",
    borderRadius: "6px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#0f172a",
    fontSize: "12px",
  },
  notesInput: {
    width: "100%",
    padding: "6px 8px",
    borderRadius: "6px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#0f172a",
    fontSize: "12px",
    boxSizing: "border-box",
  },
  confirmationBanner: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
    padding: "7px 10px",
    borderRadius: "7px",
    backgroundColor: "#ecfdf5",
    border: "1px solid #a7f3d0",
    color: "#065f46",
    fontSize: "12px",
    lineHeight: 1.4,
  },
  errorBanner: {
    padding: "7px 10px",
    borderRadius: "7px",
    backgroundColor: "#fef2f2",
    border: "1px solid #fecaca",
    color: "#991b1b",
    fontSize: "12px",
    lineHeight: 1.4,
  },
  guardrailHint: {
    fontSize: "11px",
    color: "#64748b",
  },
};

function getActiveButtonStyle(action: FeedbackDecisionAlias): CSSProperties {
  switch (action) {
    case "confirmed_fix":
      return styles.buttonConfirmedFixActive;
    case "linked_duplicate":
      return styles.buttonLinkedDuplicateActive;
    case "flagged_gap":
      return styles.buttonFlaggedGapActive;
  }
}

/**
 * Support engineer (TSR) feedback action bar wired to POST /api/feedback.
 * Supports confirmed_fix, linked_duplicate, and flagged_gap without auto-reply or bug mutation controls.
 */
export function FeedbackBar({
  triageId,
  ticketId = null,
  recordId = null,
  sourceType = null,
  apiBaseUrl,
  reviewerId = null,
  onFeedbackSuccess,
  onFeedbackError,
  className,
}: FeedbackBarProps) {
  const versionSelectId = useId();
  const notesInputId = useId();

  const [showDetails, setShowDetails] = useState<boolean>(false);
  const [versionAccuracy, setVersionAccuracy] = useState<
    "unspecified" | "accurate" | "inaccurate"
  >("unspecified");
  const [notes, setNotes] = useState<string>("");

  const [submittingAction, setSubmittingAction] =
    useState<FeedbackDecisionAlias | null>(null);
  const [lastSubmittedAction, setLastSubmittedAction] =
    useState<FeedbackDecisionAlias | null>(null);
  const [receipt, setReceipt] = useState<FeedbackReceipt | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const submitFeedback = async (action: FeedbackDecisionAlias) => {
    const trimmedTriageId = triageId.trim();
    if (!trimmedTriageId) {
      const msg = "Cannot submit feedback without a valid triage_id.";
      setErrorMessage(msg);
      onFeedbackError?.(msg);
      return;
    }

    const wasVersionAccurate =
      versionAccuracy === "accurate"
        ? true
        : versionAccuracy === "inaccurate"
          ? false
          : null;

    const payload: FeedbackEventPayload = {
      triage_id: trimmedTriageId,
      ticket_id: ticketId?.trim() || null,
      record_id: recordId?.trim() || null,
      source_type: sourceType ?? null,
      decision: action,
      was_version_accurate: wasVersionAccurate,
      notes: notes.trim() ? notes.trim().slice(0, 2000) : null,
      reviewer_id: reviewerId?.trim() || null,
    };

    setSubmittingAction(action);
    setErrorMessage(null);

    try {
      const response = await fetch(buildFeedbackUrl(apiBaseUrl), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        const body: unknown = await response.json().catch(() => null);
        throw new Error(formatFeedbackError(body, response.status));
      }

      const data = (await response.json()) as FeedbackReceipt;
      setReceipt(data);
      setLastSubmittedAction(action);
      onFeedbackSuccess?.(data, action);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to record feedback.";
      setErrorMessage(message);
      onFeedbackError?.(message);
    } finally {
      setSubmittingAction(null);
    }
  };

  const isBusy = submittingAction !== null;

  return (
    <div
      aria-label={
        recordId ? `TSR Feedback for ${recordId}` : "TSR Triage Feedback"
      }
      className={className}
      style={styles.container}
    >
      <div style={styles.topRow}>
        <span style={styles.label}>TSR Feedback</span>
        <button
          type="button"
          onClick={() => setShowDetails((prev) => !prev)}
          aria-expanded={showDetails}
          style={styles.linkToggle}
        >
          {showDetails ? "Hide note & version check" : "Add note / version check"}
        </button>
      </div>

      <div style={styles.controlsRow} role="group" aria-label="Feedback Actions">
        {TSR_FEEDBACK_ACTIONS.map((item) => {
          const isSelected = lastSubmittedAction === item.decision;
          const isCurrentlySubmitting = submittingAction === item.decision;
          return (
            <button
              key={item.decision}
              type="button"
              disabled={isBusy}
              aria-pressed={isSelected}
              title={item.description}
              data-feedback-decision={item.decision}
              onClick={() => void submitFeedback(item.decision)}
              style={{
                ...styles.button,
                ...(isSelected ? getActiveButtonStyle(item.decision) : undefined),
                ...(isBusy ? styles.buttonDisabled : undefined),
              }}
            >
              <span>
                {isCurrentlySubmitting ? `Saving ${item.label}...` : item.label}
              </span>
            </button>
          );
        })}
      </div>

      {showDetails && (
        <div style={styles.detailsPanel}>
          <div style={styles.versionCheckRow}>
            <label htmlFor={versionSelectId} style={{ fontWeight: 600 }}>
              Version match accurate?
            </label>
            <select
              id={versionSelectId}
              value={versionAccuracy}
              onChange={(e) =>
                setVersionAccuracy(
                  e.target.value as "unspecified" | "accurate" | "inaccurate",
                )
              }
              style={styles.select}
            >
              <option value="unspecified">Not specified</option>
              <option value="accurate">Yes — version accurate</option>
              <option value="inaccurate">No — version inaccurate</option>
            </select>
          </div>

          <input
            id={notesInputId}
            type="text"
            maxLength={2000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Optional TSR feedback note (e.g. confirmed workaround or gap details)..."
            aria-label="Feedback notes"
            style={styles.notesInput}
          />
        </div>
      )}

      {receipt && (
        <div role="status" aria-live="polite" style={styles.confirmationBanner}>
          <span>
            Recorded <strong>{lastSubmittedAction}</strong> (mapped decision:{" "}
            <code>{receipt.decision}</code>)
          </span>
          <code>{receipt.feedback_id}</code>
        </div>
      )}

      {errorMessage && (
        <div role="alert" style={styles.errorBanner}>
          {errorMessage}
        </div>
      )}

      <div style={styles.guardrailHint}>
        Human-only feedback: records triage metrics without sending customer
        replies or mutating engineering bugs.
      </div>
    </div>
  );
}

export default FeedbackBar;
