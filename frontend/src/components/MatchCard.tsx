import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import type {
  PrecedentMatch,
  ScoreBreakdown,
  SourceType,
  VerificationStatus,
} from "./IntakePanel";
import { FeedbackBar } from "./FeedbackBar";
import type { FeedbackDecisionAlias, FeedbackReceipt } from "./FeedbackBar";

export interface MatchCardProps {
  /** Ranked precedent match from TriageResponse.matches. */
  match: PrecedentMatch;
  /** Parent triage_id required when submitting feedback to POST /api/feedback. */
  triageId: string;
  /** Optional ticket_id associated with the triage run. */
  ticketId?: string | null;
  /** Optional base URL for API requests passed to the embedded FeedbackBar. */
  apiBaseUrl?: string;
  /** Optional reviewer_id passed to the embedded FeedbackBar. */
  reviewerId?: string | null;
  /** Whether the transparent score breakdown starts expanded. */
  defaultShowBreakdown?: boolean;
  /** Callback invoked when embedded FeedbackBar records feedback. */
  onFeedbackSuccess?: (
    receipt: FeedbackReceipt,
    submittedAction: FeedbackDecisionAlias,
    match: PrecedentMatch,
  ) => void;
  /** Callback invoked when embedded FeedbackBar fails to record feedback. */
  onFeedbackError?: (errorMessage: string) => void;
  /** Optional CSS class name for the card root element. */
  className?: string;
}

const SOURCE_TYPE_META: Record<
  SourceType,
  { label: string; bg: string; fg: string; border: string }
> = {
  known_bug: {
    label: "known_bug",
    bg: "#fef2f2",
    fg: "#991b1b",
    border: "#fecaca",
  },
  playbook: {
    label: "playbook",
    bg: "#eef2ff",
    fg: "#3730a3",
    border: "#c7d2fe",
  },
  active_case: {
    label: "active_case",
    bg: "#ecfeff",
    fg: "#155e75",
    border: "#a5f3fc",
  },
  historical_case: {
    label: "historical_case",
    bg: "#f1f5f9",
    fg: "#334155",
    border: "#cbd5e1",
  },
};

const SCORE_BREAKDOWN_FIELDS: readonly {
  key: keyof ScoreBreakdown;
  label: string;
}[] = [
  { key: "error_code_score", label: "error_code_score" },
  { key: "semantic_score", label: "semantic_score" },
  { key: "keyword_score", label: "keyword_score" },
  { key: "symptom_score", label: "symptom_score" },
  { key: "product_area_score", label: "product_area_score" },
  { key: "version_compatibility_score", label: "version_compatibility_score" },
  { key: "recency_or_verification_score", label: "recency_or_verification_score" },
  { key: "total_score", label: "total_score" },
] as const;

function getScoreBadgeColors(score: number): {
  bg: string;
  fg: string;
  border: string;
  tier: string;
} {
  if (score >= 0.7) {
    return {
      bg: "#ecfdf5",
      fg: "#065f46",
      border: "#a7f3d0",
      tier: "High Confidence",
    };
  }
  if (score >= 0.45) {
    return {
      bg: "#eff6ff",
      fg: "#1e40af",
      border: "#bfdbfe",
      tier: "Medium Confidence",
    };
  }
  return {
    bg: "#fffbeb",
    fg: "#92400e",
    border: "#fde68a",
    tier: "Low Confidence",
  };
}

function getVerificationBadgeColors(
  status: VerificationStatus,
  isVerified: boolean,
  isNoResponse: boolean,
): { bg: string; fg: string; border: string; label: string } {
  if (isNoResponse) {
    return {
      bg: "#fef2f2",
      fg: "#991b1b",
      border: "#fecaca",
      label: "unverified / closed_no_response",
    };
  }
  if (status === "stale_version") {
    return {
      bg: "#fffbeb",
      fg: "#92400e",
      border: "#fde68a",
      label: "stale_version",
    };
  }
  if (status === "unverified") {
    return {
      bg: "#fef2f2",
      fg: "#991b1b",
      border: "#fecaca",
      label: "unverified",
    };
  }
  if (status === "workaround_only") {
    return {
      bg: "#fffbeb",
      fg: "#92400e",
      border: "#fde68a",
      label: "workaround_only",
    };
  }
  return isVerified
    ? {
        bg: "#ecfdf5",
        fg: "#065f46",
        border: "#a7f3d0",
        label: "verified",
      }
    : {
        bg: "#fffbeb",
        fg: "#92400e",
        border: "#fde68a",
        label: "needs_verification",
      };
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  if (
    typeof navigator !== "undefined" &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall through to legacy textarea copy fallback.
    }
  }

  if (typeof document === "undefined") {
    return false;
  }

  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  textarea.style.pointerEvents = "none";
  document.body.appendChild(textarea);
  textarea.select();

  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  } finally {
    document.body.removeChild(textarea);
  }
  return copied;
}

const styles: Record<string, CSSProperties> = {
  card: {
    display: "flex",
    flexDirection: "column",
    gap: "12px",
    padding: "16px",
    borderRadius: "12px",
    backgroundColor: "#ffffff",
    border: "1px solid #e2e8f0",
    color: "#0f172a",
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    boxSizing: "border-box",
  },
  cardWarningBorder: {
    borderColor: "#fcd34d",
  },
  header: {
    display: "flex",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: "12px",
    flexWrap: "wrap",
  },
  headerLeft: {
    display: "flex",
    flexDirection: "column",
    gap: "6px",
    flex: "1 1 260px",
    minWidth: 0,
  },
  badgeRow: {
    display: "flex",
    alignItems: "center",
    gap: "6px",
    flexWrap: "wrap",
  },
  rankBadge: {
    display: "inline-flex",
    alignItems: "center",
    padding: "2px 7px",
    borderRadius: "6px",
    fontSize: "11px",
    fontWeight: 700,
    backgroundColor: "#0f172a",
    color: "#ffffff",
  },
  badge: {
    display: "inline-flex",
    alignItems: "center",
    padding: "2px 8px",
    borderRadius: "9999px",
    fontSize: "11px",
    fontWeight: 600,
    border: "1px solid transparent",
  },
  recordIdCode: {
    fontSize: "12px",
    fontWeight: 700,
    color: "#334155",
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
  },
  externalRef: {
    fontSize: "11px",
    color: "#64748b",
  },
  title: {
    margin: 0,
    fontSize: "15px",
    fontWeight: 700,
    color: "#0f172a",
    lineHeight: 1.35,
  },
  scoreBox: {
    display: "flex",
    flexDirection: "column",
    alignItems: "flex-end",
    gap: "4px",
    padding: "8px 10px",
    borderRadius: "10px",
    border: "1px solid transparent",
    minWidth: "124px",
  },
  scoreValue: {
    fontSize: "18px",
    fontWeight: 800,
    lineHeight: 1.1,
  },
  scoreMeta: {
    fontSize: "11px",
    fontWeight: 600,
  },
  scoreTrack: {
    width: "100%",
    height: "5px",
    borderRadius: "9999px",
    backgroundColor: "rgba(15, 23, 42, 0.12)",
    overflow: "hidden",
  },
  scoreFill: {
    height: "100%",
    borderRadius: "9999px",
  },
  noteBannerBase: {
    display: "flex",
    flexDirection: "column",
    gap: "4px",
    padding: "9px 11px",
    borderRadius: "8px",
    border: "1px solid transparent",
    fontSize: "12px",
    lineHeight: 1.45,
  },
  noteBannerDanger: {
    backgroundColor: "#fef2f2",
    borderColor: "#fecaca",
    color: "#991b1b",
  },
  noteBannerWarning: {
    backgroundColor: "#fffbeb",
    borderColor: "#fde68a",
    color: "#92400e",
  },
  noteBannerOk: {
    backgroundColor: "#ecfdf5",
    borderColor: "#a7f3d0",
    color: "#065f46",
  },
  noteBannerNeutral: {
    backgroundColor: "#f8fafc",
    borderColor: "#e2e8f0",
    color: "#334155",
  },
  noteHeader: {
    fontSize: "11px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.03em",
  },
  summary: {
    margin: 0,
    fontSize: "13px",
    lineHeight: 1.5,
    color: "#334155",
  },
  metaGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
    gap: "8px",
    padding: "10px 12px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
    fontSize: "12px",
  },
  metaItem: {
    display: "flex",
    flexDirection: "column",
    gap: "2px",
  },
  metaLabel: {
    fontSize: "10px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#64748b",
  },
  section: {
    display: "flex",
    flexDirection: "column",
    gap: "6px",
  },
  sectionHeader: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
  },
  sectionTitle: {
    fontSize: "11px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#475569",
  },
  whyList: {
    margin: 0,
    paddingLeft: "18px",
    display: "flex",
    flexDirection: "column",
    gap: "3px",
    fontSize: "12px",
    color: "#1e293b",
    lineHeight: 1.45,
  },
  toggleButton: {
    padding: "4px 9px",
    borderRadius: "6px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#f8fafc",
    color: "#334155",
    fontSize: "11px",
    fontWeight: 600,
    cursor: "pointer",
  },
  breakdownGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))",
    gap: "8px",
    padding: "10px 12px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
  },
  breakdownRow: {
    display: "flex",
    flexDirection: "column",
    gap: "4px",
  },
  breakdownLabelRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "6px",
    fontSize: "11px",
    color: "#334155",
  },
  breakdownTrack: {
    width: "100%",
    height: "6px",
    borderRadius: "9999px",
    backgroundColor: "#e2e8f0",
    overflow: "hidden",
  },
  breakdownFill: {
    height: "100%",
    borderRadius: "9999px",
    backgroundColor: "#2563eb",
  },
  stepsList: {
    margin: 0,
    paddingLeft: "18px",
    display: "flex",
    flexDirection: "column",
    gap: "6px",
  },
  stepItem: {
    fontSize: "12px",
    lineHeight: 1.45,
    color: "#0f172a",
  },
  stepRow: {
    display: "flex",
    alignItems: "flex-start",
    justifyContent: "space-between",
    gap: "8px",
  },
  copyMiniButton: {
    flexShrink: 0,
    padding: "2px 7px",
    borderRadius: "5px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#334155",
    fontSize: "11px",
    fontWeight: 600,
    cursor: "pointer",
  },
  actionChipsRow: {
    display: "flex",
    flexWrap: "wrap",
    gap: "6px",
  },
  actionChip: {
    display: "inline-flex",
    alignItems: "center",
    padding: "2px 8px",
    borderRadius: "6px",
    backgroundColor: "#f1f5f9",
    color: "#334155",
    fontSize: "11px",
    fontWeight: 600,
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
  },
};

/**
 * Scannable precedent match card displaying source badge, score/confidence,
 * version/verification alerts, score breakdown, copyable action steps, and embedded FeedbackBar.
 */
export function MatchCard({
  match,
  triageId,
  ticketId = null,
  apiBaseUrl,
  reviewerId = null,
  defaultShowBreakdown = false,
  onFeedbackSuccess,
  onFeedbackError,
  className,
}: MatchCardProps) {
  const [showBreakdown, setShowBreakdown] = useState<boolean>(
    defaultShowBreakdown,
  );
  const [copyStatus, setCopyStatus] = useState<string | null>(null);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null && typeof window !== "undefined") {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const { record } = match;
  const sourceMeta = SOURCE_TYPE_META[record.source_type];
  const scoreColors = getScoreBadgeColors(match.score);

  const statusLower = (record.status ?? "").trim().toLowerCase();
  const isNoResponse =
    statusLower.includes("no_response") ||
    record.keywords.some((kw) => kw.toLowerCase() === "no_response");
  const isUnverified =
    match.verification_status === "unverified" ||
    match.needs_verification ||
    isNoResponse;
  const isVersionMismatch =
    match.version_mismatch || match.verification_status === "stale_version";

  const verificationMeta = getVerificationBadgeColors(
    match.verification_status,
    match.is_verified,
    isNoResponse,
  );

  const noteBannerStyle: CSSProperties = {
    ...styles.noteBannerBase,
    ...(isNoResponse || match.verification_status === "unverified"
      ? styles.noteBannerDanger
      : isVersionMismatch || match.needs_verification
        ? styles.noteBannerWarning
        : match.is_verified && match.version_matched
          ? styles.noteBannerOk
          : styles.noteBannerNeutral),
  };

  const triggerCopiedFeedback = (label: string) => {
    setCopyStatus(label);
    if (typeof window !== "undefined") {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => {
        setCopyStatus(null);
      }, 2200);
    }
  };

  const handleCopyAllSteps = async () => {
    if (match.action_steps.length === 0) {
      return;
    }
    const formatted = match.action_steps
      .map((step, index) => `${index + 1}. ${step}`)
      .join("\n");
    const ok = await copyTextToClipboard(formatted);
    triggerCopiedFeedback(ok ? "Copied all steps" : "Clipboard unavailable");
  };

  const handleCopySingleStep = async (step: string, index: number) => {
    const ok = await copyTextToClipboard(step);
    triggerCopiedFeedback(
      ok ? `Copied step ${index + 1}` : "Clipboard unavailable",
    );
  };

  const scorePct = Math.round(Math.max(0, Math.min(1, match.score)) * 100);

  return (
    <article
      aria-label={`Precedent Match ${record.record_id}`}
      data-record-id={record.record_id}
      data-source-type={record.source_type}
      data-version-mismatch={String(isVersionMismatch)}
      data-unverified={String(isUnverified)}
      className={className}
      style={{
        ...styles.card,
        ...(isVersionMismatch || isUnverified
          ? styles.cardWarningBorder
          : undefined),
      }}
    >
      <div style={styles.header}>
        <div style={styles.headerLeft}>
          <div style={styles.badgeRow}>
            <span style={styles.rankBadge}>#{match.rank}</span>
            <span
              style={{
                ...styles.badge,
                backgroundColor: sourceMeta.bg,
                color: sourceMeta.fg,
                borderColor: sourceMeta.border,
              }}
            >
              {sourceMeta.label}
            </span>
            <span
              style={{
                ...styles.badge,
                backgroundColor: verificationMeta.bg,
                color: verificationMeta.fg,
                borderColor: verificationMeta.border,
              }}
            >
              {verificationMeta.label}
            </span>
            {isVersionMismatch && (
              <span
                style={{
                  ...styles.badge,
                  backgroundColor: "#fffbeb",
                  color: "#92400e",
                  borderColor: "#fcd34d",
                }}
              >
                version_mismatch
              </span>
            )}
            <code style={styles.recordIdCode}>{record.record_id}</code>
            {record.external_ref && (
              <span style={styles.externalRef}>({record.external_ref})</span>
            )}
          </div>

          <h3 style={styles.title}>{record.title}</h3>
        </div>

        <div
          aria-label={`Match score ${scorePct} percent (${scoreColors.tier})`}
          style={{
            ...styles.scoreBox,
            backgroundColor: scoreColors.bg,
            color: scoreColors.fg,
            borderColor: scoreColors.border,
          }}
        >
          <span style={styles.scoreValue}>{scorePct}%</span>
          <span style={styles.scoreMeta}>
            {scoreColors.tier} ({match.score.toFixed(2)})
          </span>
          <div style={styles.scoreTrack} aria-hidden="true">
            <div
              style={{
                ...styles.scoreFill,
                width: `${scorePct}%`,
                backgroundColor: scoreColors.fg,
              }}
            />
          </div>
        </div>
      </div>

      <div role="note" style={noteBannerStyle}>
        <span style={styles.noteHeader}>
          {isNoResponse
            ? "Warning: Unverified / closed_no_response Record"
            : isVersionMismatch
              ? "Warning: Version Mismatch / Stale Precedent"
              : isUnverified
                ? "Caution: Needs Verification"
                : match.is_verified && match.version_matched
                  ? "Verified & Version Aligned"
                  : "Version & Verification Status"}
        </span>
        <span>{match.version_or_verification_note}</span>
      </div>

      <p style={styles.summary}>{record.summary}</p>

      <div style={styles.metaGrid}>
        <div style={styles.metaItem}>
          <span style={styles.metaLabel}>Affected Versions</span>
          <span>
            {record.affected_versions.length > 0
              ? record.affected_versions.join(", ")
              : "Unspecified"}
          </span>
        </div>
        <div style={styles.metaItem}>
          <span style={styles.metaLabel}>Fixed In Version</span>
          <span>{record.fixed_in_version ?? "Not specified"}</span>
        </div>
        <div style={styles.metaItem}>
          <span style={styles.metaLabel}>Status / Owner</span>
          <span>
            {[record.status, record.owner_team].filter(Boolean).join(" · ") ||
              "Unspecified"}
          </span>
        </div>
        {record.resolution_or_workaround && (
          <div style={{ ...styles.metaItem, gridColumn: "1 / -1" }}>
            <span style={styles.metaLabel}>Resolution / Workaround</span>
            <span>{record.resolution_or_workaround}</span>
          </div>
        )}
      </div>

      <section aria-label="Why Matched" style={styles.section}>
        <div style={styles.sectionHeader}>
          <span style={styles.sectionTitle}>Why Matched</span>
          <button
            type="button"
            onClick={() => setShowBreakdown((prev) => !prev)}
            aria-expanded={showBreakdown}
            style={styles.toggleButton}
          >
            {showBreakdown ? "Hide Score Breakdown" : "Show Score Breakdown"}
          </button>
        </div>

        {match.why_matched.length > 0 ? (
          <ul style={styles.whyList}>
            {match.why_matched.map((reason, idx) => (
              <li key={`${record.record_id}-why-${idx}`}>{reason}</li>
            ))}
          </ul>
        ) : (
          <div style={{ fontSize: "12px", color: "#64748b" }}>
            No match explanations provided.
          </div>
        )}

        {showBreakdown && (
          <div
            aria-label="Transparent Score Breakdown"
            style={styles.breakdownGrid}
          >
            {SCORE_BREAKDOWN_FIELDS.map(({ key, label }) => {
              const rawValue = match.score_breakdown[key];
              const clamped = Math.max(0, Math.min(1, rawValue));
              const pct = Math.round(clamped * 100);
              return (
                <div key={key} style={styles.breakdownRow}>
                  <div style={styles.breakdownLabelRow}>
                    <code>{label}</code>
                    <strong>{rawValue.toFixed(2)}</strong>
                  </div>
                  <div style={styles.breakdownTrack} aria-hidden="true">
                    <div
                      style={{
                        ...styles.breakdownFill,
                        width: `${pct}%`,
                        backgroundColor:
                          key === "total_score" ? "#0f172a" : "#2563eb",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section aria-label="Action Steps" style={styles.section}>
        <div style={styles.sectionHeader}>
          <span style={styles.sectionTitle}>Action Steps (Human Review)</span>
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            {copyStatus && (
              <span
                role="status"
                aria-live="polite"
                style={{ fontSize: "11px", fontWeight: 600, color: "#065f46" }}
              >
                {copyStatus}
              </span>
            )}
            <button
              type="button"
              disabled={match.action_steps.length === 0}
              onClick={() => void handleCopyAllSteps()}
              style={styles.toggleButton}
            >
              Copy All Steps
            </button>
          </div>
        </div>

        {match.action_steps.length > 0 ? (
          <ol style={styles.stepsList}>
            {match.action_steps.map((step, index) => (
              <li key={`${record.record_id}-step-${index}`} style={styles.stepItem}>
                <div style={styles.stepRow}>
                  <span>{step}</span>
                  <button
                    type="button"
                    onClick={() => void handleCopySingleStep(step, index)}
                    aria-label={`Copy action step ${index + 1}`}
                    style={styles.copyMiniButton}
                  >
                    Copy
                  </button>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <div style={{ fontSize: "12px", color: "#64748b" }}>
            No action steps listed on this precedent.
          </div>
        )}

        {match.recommended_actions.length > 0 && (
          <div style={styles.actionChipsRow} aria-label="Recommended Actions">
            {match.recommended_actions.map((action) => (
              <span key={action} style={styles.actionChip}>
                {action}
              </span>
            ))}
          </div>
        )}
      </section>

      <FeedbackBar
        triageId={triageId}
        ticketId={ticketId}
        recordId={record.record_id}
        sourceType={record.source_type}
        apiBaseUrl={apiBaseUrl}
        reviewerId={reviewerId}
        onFeedbackSuccess={(receipt, submittedAction) =>
          onFeedbackSuccess?.(receipt, submittedAction, match)
        }
        onFeedbackError={onFeedbackError}
      />
    </article>
  );
}

export default MatchCard;
