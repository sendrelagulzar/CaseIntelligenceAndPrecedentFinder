import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import type { PrecedentMatch, SourceType, TriageResponse } from "./IntakePanel";
import { MatchCard } from "./MatchCard";
import { FeedbackBar } from "./FeedbackBar";
import type { FeedbackDecisionAlias, FeedbackReceipt } from "./FeedbackBar";

/**
 * Source breakdown statistics mirrored from backend/app/models.py (SourceBreakdownMetrics).
 */
export interface SourceBreakdownMetrics {
  source_type: SourceType;
  match_count: number;
  helpful_count: number;
  not_helpful_count: number;
  avg_score: number;
}

/**
 * Execution mode breakdown mirrored from backend/app/models.py (ModeBreakdownMetrics).
 */
export interface ModeBreakdownMetrics {
  live_llm_count: number;
  fallback_count: number;
}

/**
 * Aggregated metrics summary mirrored from backend/app/models.py (MetricsSummary).
 */
export interface MetricsSummary {
  total_triages: number;
  total_feedback_events: number;
  helpful_rate: number;
  novel_issue_rate: number;
  avg_top_score: number;
  avg_latency_ms: number;
  mode_breakdown: ModeBreakdownMetrics;
  source_breakdown: SourceBreakdownMetrics[];
  guardrail_blocks_enforced: number;
  auto_replies_sent: 0;
  auto_bugs_closed: 0;
  updated_at: string;
}

export interface TriageWorkspaceProps {
  /** Base URL for API calls (e.g. http://localhost:8000). */
  apiBaseUrl?: string;
  /** Current triage response from POST /api/triage, or null when idle. */
  triageResult: TriageResponse | null;
  /** Whether a POST /api/triage request is currently in flight. */
  isTriaging?: boolean;
  /** Error message from the latest triage attempt, if any. */
  triageError?: string | null;
  /** Incrementing key from parent to trigger a GET /api/metrics refresh. */
  metricsRefreshKey?: number;
  /** Optional reviewer identifier forwarded to FeedbackBar. */
  reviewerId?: string | null;
  /** Optional callback invoked after feedback succeeds and metrics refresh triggers. */
  onFeedbackRecorded?: (
    receipt: FeedbackReceipt,
    action: FeedbackDecisionAlias,
  ) => void;
  /** Optional CSS class name for the workspace container. */
  className?: string;
}

const SOURCE_CATEGORY_GROUPS: readonly {
  source_type: SourceType;
  title: string;
  subtitle: string;
}[] = [
  {
    source_type: "known_bug",
    title: "Known Bugs",
    subtitle: "Verified or active engineering defect records (read-only)",
  },
  {
    source_type: "playbook",
    title: "Recommended Playbooks",
    subtitle: "Approved diagnostic and mitigation procedures",
  },
  {
    source_type: "historical_case",
    title: "Past Resolved Cases",
    subtitle: "Prior support tickets with resolution or verification context",
  },
  {
    source_type: "active_case",
    title: "Active Current Cases",
    subtitle: "Live peer support incidents for duplicate correlation",
  },
] as const;

function buildMetricsUrl(baseUrl: string | undefined): string {
  if (!baseUrl) {
    return "/api/metrics";
  }
  return `${baseUrl.replace(/\/+$/, "")}/api/metrics`;
}

function formatMetricsError(payload: unknown, statusCode: number): string {
  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
  }
  return `Failed to load metrics (status ${statusCode}).`;
}

async function copyDraftText(text: string): Promise<boolean> {
  if (
    typeof navigator !== "undefined" &&
    navigator.clipboard &&
    typeof navigator.clipboard.writeText === "function"
  ) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fall through to textarea fallback.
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
  document.body.appendChild(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  } finally {
    document.body.removeChild(textarea);
  }
  return ok;
}

const styles: Record<string, CSSProperties> = {
  workspace: {
    display: "flex",
    flexDirection: "column",
    gap: "16px",
    minWidth: 0,
    color: "#0f172a",
    fontFamily:
      'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  },
  metricsStrip: {
    display: "flex",
    flexDirection: "column",
    gap: "10px",
    padding: "14px 16px",
    borderRadius: "12px",
    backgroundColor: "#ffffff",
    border: "1px solid #e2e8f0",
  },
  metricsHeader: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
  },
  sectionLabel: {
    fontSize: "12px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#475569",
  },
  refreshButton: {
    padding: "4px 10px",
    borderRadius: "6px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#f8fafc",
    color: "#334155",
    fontSize: "11px",
    fontWeight: 600,
    cursor: "pointer",
  },
  metricsGrid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
    gap: "8px",
  },
  metricTile: {
    display: "flex",
    flexDirection: "column",
    gap: "2px",
    padding: "8px 10px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
  },
  metricLabel: {
    fontSize: "10px",
    fontWeight: 700,
    textTransform: "uppercase",
    letterSpacing: "0.03em",
    color: "#64748b",
  },
  metricValue: {
    fontSize: "16px",
    fontWeight: 800,
    color: "#0f172a",
  },
  metricSub: {
    fontSize: "11px",
    color: "#475569",
  },
  bannerNovel: {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
    padding: "16px",
    borderRadius: "12px",
    backgroundColor: "#fffbeb",
    border: "2px solid #f59e0b",
    color: "#78350f",
  },
  bannerActiveCases: {
    display: "flex",
    flexDirection: "column",
    gap: "8px",
    padding: "14px 16px",
    borderRadius: "12px",
    backgroundColor: "#ecfeff",
    border: "2px solid #06b6d4",
    color: "#164e63",
  },
  bannerGuardrailOk: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "10px",
    flexWrap: "wrap",
    padding: "10px 14px",
    borderRadius: "10px",
    backgroundColor: "#ecfdf5",
    border: "1px solid #a7f3d0",
    color: "#065f46",
    fontSize: "12px",
  },
  bannerTitleRow: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
  },
  bannerTitle: {
    margin: 0,
    fontSize: "15px",
    fontWeight: 800,
  },
  bannerBadge: {
    display: "inline-flex",
    alignItems: "center",
    padding: "3px 9px",
    borderRadius: "9999px",
    fontSize: "11px",
    fontWeight: 700,
    backgroundColor: "rgba(255, 255, 255, 0.75)",
    border: "1px solid currentColor",
  },
  bannerList: {
    margin: 0,
    paddingLeft: "18px",
    display: "flex",
    flexDirection: "column",
    gap: "4px",
    fontSize: "13px",
    lineHeight: 1.45,
  },
  loadingBox: {
    padding: "24px",
    borderRadius: "12px",
    backgroundColor: "#eff6ff",
    border: "1px solid #bfdbfe",
    color: "#1e40af",
    fontSize: "14px",
    fontWeight: 600,
  },
  errorBox: {
    padding: "14px 16px",
    borderRadius: "10px",
    backgroundColor: "#fef2f2",
    border: "1px solid #fecaca",
    color: "#991b1b",
    fontSize: "13px",
    lineHeight: 1.45,
  },
  emptyBox: {
    padding: "28px 22px",
    borderRadius: "12px",
    backgroundColor: "#ffffff",
    border: "1px dashed #cbd5e1",
    color: "#475569",
    display: "flex",
    flexDirection: "column",
    gap: "8px",
  },
  filterBar: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    flexWrap: "wrap",
  },
  filterButton: {
    padding: "6px 11px",
    borderRadius: "9999px",
    border: "1px solid #cbd5e1",
    backgroundColor: "#ffffff",
    color: "#334155",
    fontSize: "12px",
    fontWeight: 600,
    cursor: "pointer",
  },
  filterButtonActive: {
    backgroundColor: "#0f172a",
    borderColor: "#0f172a",
    color: "#ffffff",
  },
  categorySection: {
    display: "flex",
    flexDirection: "column",
    gap: "10px",
    padding: "14px 16px",
    borderRadius: "12px",
    backgroundColor: "#ffffff",
    border: "1px solid #e2e8f0",
  },
  categoryHeader: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    flexWrap: "wrap",
    borderBottom: "1px solid #f1f5f9",
    paddingBottom: "8px",
  },
  categoryTitle: {
    margin: 0,
    fontSize: "15px",
    fontWeight: 700,
    color: "#0f172a",
  },
  categorySubtitle: {
    margin: "2px 0 0",
    fontSize: "12px",
    color: "#64748b",
  },
  countPill: {
    display: "inline-flex",
    alignItems: "center",
    padding: "2px 9px",
    borderRadius: "9999px",
    fontSize: "12px",
    fontWeight: 700,
    backgroundColor: "#f1f5f9",
    color: "#334155",
  },
  matchesStack: {
    display: "flex",
    flexDirection: "column",
    gap: "12px",
  },
  guidanceCard: {
    display: "flex",
    flexDirection: "column",
    gap: "12px",
    padding: "16px",
    borderRadius: "12px",
    backgroundColor: "#ffffff",
    border: "1px solid #e2e8f0",
  },
  draftBlock: {
    display: "flex",
    flexDirection: "column",
    gap: "6px",
    padding: "12px",
    borderRadius: "8px",
    backgroundColor: "#f8fafc",
    border: "1px solid #e2e8f0",
  },
  draftText: {
    margin: 0,
    whiteSpace: "pre-wrap",
    fontSize: "12px",
    lineHeight: 1.5,
    color: "#1e293b",
    fontFamily: "inherit",
  },
};

/**
 * Right-hand triage workspace displaying live impact metrics (GET /api/metrics),
 * top active-case & novel-issue guardrail banners, four categorized precedent groups,
 * human-only draft notes/replies, and feedback refresh wiring.
 */
export function TriageWorkspace({
  apiBaseUrl,
  triageResult,
  isTriaging = false,
  triageError = null,
  metricsRefreshKey = 0,
  reviewerId = null,
  onFeedbackRecorded,
  className,
}: TriageWorkspaceProps) {
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [estimatedMinutesSaved, setEstimatedMinutesSaved] = useState<
    string | null
  >(null);
  const [metricsLoading, setMetricsLoading] = useState<boolean>(false);
  const [metricsError, setMetricsError] = useState<string | null>(null);
  const [activeCategoryFilter, setActiveCategoryFilter] = useState<
    SourceType | "all"
  >("all");
  const [draftCopyStatus, setDraftCopyStatus] = useState<string | null>(null);
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null && typeof window !== "undefined") {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const fetchMetrics = useCallback(
    async (signal?: AbortSignal) => {
      setMetricsLoading(true);
      setMetricsError(null);
      try {
        const response = await fetch(buildMetricsUrl(apiBaseUrl), {
          method: "GET",
          headers: { Accept: "application/json" },
          signal,
        });
        if (!response.ok) {
          const body: unknown = await response.json().catch(() => null);
          throw new Error(formatMetricsError(body, response.status));
        }
        const savedHeader = response.headers.get(
          "X-Estimated-Triage-Time-Saved-Minutes",
        );
        const data = (await response.json()) as MetricsSummary;
        setMetrics(data);
        setEstimatedMinutesSaved(savedHeader);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setMetricsError(
          err instanceof Error ? err.message : "Failed to load metrics.",
        );
      } finally {
        setMetricsLoading(false);
      }
    },
    [apiBaseUrl],
  );

  useEffect(() => {
    const controller = new AbortController();
    fetch(buildMetricsUrl(apiBaseUrl), {
      method: "GET",
      headers: { Accept: "application/json" },
      signal: controller.signal,
    })
      .then(async (response) => {
        if (!response.ok) {
          const body: unknown = await response.json().catch(() => null);
          throw new Error(formatMetricsError(body, response.status));
        }
        const savedHeader = response.headers.get(
          "X-Estimated-Triage-Time-Saved-Minutes",
        );
        const data = (await response.json()) as MetricsSummary;
        setMetrics(data);
        setEstimatedMinutesSaved(savedHeader);
        setMetricsError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setMetricsError(
          err instanceof Error ? err.message : "Failed to load metrics.",
        );
      });
    return () => controller.abort();
  }, [apiBaseUrl, triageResult?.triage_id, metricsRefreshKey]);

  const groupedMatches = useMemo(() => {
    const map: Record<SourceType, PrecedentMatch[]> = {
      known_bug: [],
      playbook: [],
      historical_case: [],
      active_case: [],
    };
    if (!triageResult) {
      return map;
    }
    for (const match of triageResult.matches) {
      map[match.record.source_type].push(match);
    }
    return map;
  }, [triageResult]);

  const activeCaseMatches = groupedMatches.active_case;
  const hasActiveCases = activeCaseMatches.length > 0;
  const isNovelIssue = Boolean(triageResult?.novel_issue_guardrail.is_novel_issue);

  const handleFeedbackSuccess = (
    receipt: FeedbackReceipt,
    action: FeedbackDecisionAlias,
  ) => {
    void fetchMetrics();
    onFeedbackRecorded?.(receipt, action);
  };

  const handleCopyText = async (label: string, text: string) => {
    const ok = await copyDraftText(text);
    setDraftCopyStatus(ok ? `${label} copied` : "Clipboard unavailable");
    if (typeof window !== "undefined") {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
      copyTimerRef.current = window.setTimeout(() => {
        setDraftCopyStatus(null);
      }, 2200);
    }
  };

  const visibleCategories =
    activeCategoryFilter === "all"
      ? SOURCE_CATEGORY_GROUPS
      : SOURCE_CATEGORY_GROUPS.filter(
          (group) => group.source_type === activeCategoryFilter,
        );

  return (
    <main
      aria-label="Precedent Triage Workspace"
      className={className}
      style={styles.workspace}
    >
      {/* Compact Live Impact & Metrics Strip */}
      <section aria-label="Live Impact Metrics" style={styles.metricsStrip}>
        <div style={styles.metricsHeader}>
          <span style={styles.sectionLabel}>
            Live Triage &amp; Guardrail Metrics
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            {metricsLoading && (
              <span style={{ fontSize: "11px", color: "#64748b" }}>
                Refreshing...
              </span>
            )}
            <button
              type="button"
              onClick={() => void fetchMetrics()}
              disabled={metricsLoading}
              style={styles.refreshButton}
            >
              Refresh Metrics
            </button>
          </div>
        </div>

        {metricsError && (
          <div role="alert" style={styles.errorBox}>
            Metrics unavailable: {metricsError}
          </div>
        )}

        {metrics && (
          <div style={styles.metricsGrid}>
            <div style={styles.metricTile}>
              <span style={styles.metricLabel}>Total Triages</span>
              <span style={styles.metricValue}>{metrics.total_triages}</span>
              <span style={styles.metricSub}>
                live: {metrics.mode_breakdown.live_llm_count} · fallback:{" "}
                {metrics.mode_breakdown.fallback_count}
              </span>
            </div>

            <div style={styles.metricTile}>
              <span style={styles.metricLabel}>Feedback Events</span>
              <span style={styles.metricValue}>
                {metrics.total_feedback_events}
              </span>
              <span style={styles.metricSub}>
                helpful_rate: {Math.round(metrics.helpful_rate * 100)}%
              </span>
            </div>

            <div style={styles.metricTile}>
              <span style={styles.metricLabel}>Avg Top Score</span>
              <span style={styles.metricValue}>
                {metrics.avg_top_score.toFixed(2)}
              </span>
              <span style={styles.metricSub}>
                novel_rate: {Math.round(metrics.novel_issue_rate * 100)}%
              </span>
            </div>

            <div style={styles.metricTile}>
              <span style={styles.metricLabel}>Avg Latency</span>
              <span style={styles.metricValue}>
                {metrics.avg_latency_ms.toFixed(1)} ms
              </span>
              <span style={styles.metricSub}>
                {estimatedMinutesSaved
                  ? `est. saved: ${estimatedMinutesSaved}m`
                  : "real-time execution"}
              </span>
            </div>

            <div style={styles.metricTile}>
              <span style={styles.metricLabel}>Guardrail Blocks</span>
              <span style={styles.metricValue}>
                {metrics.guardrail_blocks_enforced}
              </span>
              <span style={styles.metricSub}>
                auto_replies: {metrics.auto_replies_sent} · bugs_closed:{" "}
                {metrics.auto_bugs_closed}
              </span>
            </div>
          </div>
        )}
      </section>

      {triageError && (
        <div role="alert" style={styles.errorBox}>
          <strong>Triage Error:</strong> {triageError}
        </div>
      )}

      {isTriaging && (
        <div role="status" aria-live="polite" style={styles.loadingBox}>
          Running signal extraction, multi-source precedent retrieval, ranking,
          and guardrail checks...
        </div>
      )}

      {!triageResult && !isTriaging && (
        <section style={styles.emptyBox}>
          <h2 style={{ margin: 0, fontSize: "18px", color: "#0f172a" }}>
            Ready for Support Ticket Triage
          </h2>
          <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.5 }}>
            Select one of the preset scenarios in the left-hand intake pane or
            enter a ticket problem statement and click{" "}
            <strong>Triage Ticket</strong>. Precedent matches will be organized
            across Known Bugs, Recommended Playbooks, Past Resolved Cases, and
            Active Current Cases.
          </p>
        </section>
      )}

      {triageResult && (
        <>
          {/* Prominent Top Alert / Guardrail Banners */}
          {isNovelIssue && (
            <section
              role="alert"
              aria-label="Novel Issue Low-Confidence Guardrail"
              style={styles.bannerNovel}
            >
              <div style={styles.bannerTitleRow}>
                <h2 style={styles.bannerTitle}>
                  Novel / Low-Confidence Issue Guardrail Triggered
                </h2>
                <span style={styles.bannerBadge}>
                  confidence:{" "}
                  {triageResult.novel_issue_guardrail.confidence_level} ·
                  novelty:{" "}
                  {triageResult.novel_issue_guardrail.novelty_score.toFixed(2)}
                </span>
              </div>
              <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.45 }}>
                {triageResult.novel_issue_guardrail.reason}
              </p>

              {triageResult.novel_issue_guardrail.trigger_conditions.length >
                0 && (
                <div>
                  <strong style={{ fontSize: "12px" }}>
                    Trigger Conditions:
                  </strong>
                  <ul style={styles.bannerList}>
                    {triageResult.novel_issue_guardrail.trigger_conditions.map(
                      (cond, idx) => (
                        <li key={`trigger-${idx}`}>{cond}</li>
                      ),
                    )}
                  </ul>
                </div>
              )}

              {triageResult.novel_issue_guardrail.safe_next_steps.length >
                0 && (
                <div>
                  <strong style={{ fontSize: "12px" }}>
                    Diagnostic Data-Collection Steps (No Fabricated Root Cause):
                  </strong>
                  <ul style={styles.bannerList}>
                    {triageResult.novel_issue_guardrail.safe_next_steps.map(
                      (step, idx) => (
                        <li key={`novel-step-${idx}`}>{step}</li>
                      ),
                    )}
                  </ul>
                </div>
              )}
            </section>
          )}

          {hasActiveCases && (
            <section
              role="status"
              aria-label="Active Peer Cases Alert"
              style={styles.bannerActiveCases}
            >
              <div style={styles.bannerTitleRow}>
                <h2 style={styles.bannerTitle}>
                  Active Peer Cases Surfaced ({activeCaseMatches.length})
                </h2>
                <span style={styles.bannerBadge}>Emerging Incident Cluster</span>
              </div>
              <p style={{ margin: 0, fontSize: "13px", lineHeight: 1.45 }}>
                Ongoing peer tickets match this ticket&apos;s signals. Review
                and correlate them read-only before escalating or drafting a
                reply:
              </p>
              <ul style={styles.bannerList}>
                {activeCaseMatches.map((m) => (
                  <li key={m.record.record_id}>
                    <code>{m.record.record_id}</code> — {m.record.title}
                    {m.record.status ? ` (${m.record.status})` : ""}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {!isNovelIssue && !hasActiveCases && (
            <div style={styles.bannerGuardrailOk}>
              <span>
                <strong>Guardrails Active:</strong> Triage{" "}
                <code>{triageResult.triage_id}</code> completed in{" "}
                <code>{triageResult.mode}</code> mode (confidence:{" "}
                <code>
                  {triageResult.novel_issue_guardrail.confidence_level}
                </code>
                ).
              </span>
              <span>
                Human review required ·{" "}
                <code>
                  auto_reply_allowed=
                  {String(triageResult.guardrails.auto_reply_allowed)}
                </code>{" "}
                ·{" "}
                <code>
                  auto_bug_close_allowed=
                  {String(triageResult.guardrails.auto_bug_close_allowed)}
                </code>
              </span>
            </div>
          )}

          {/* Category Filter Bar */}
          <div
            role="tablist"
            aria-label="Filter Precedents by Source Category"
            style={styles.filterBar}
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeCategoryFilter === "all"}
              onClick={() => setActiveCategoryFilter("all")}
              style={{
                ...styles.filterButton,
                ...(activeCategoryFilter === "all"
                  ? styles.filterButtonActive
                  : undefined),
              }}
            >
              All Sources ({triageResult.matches.length})
            </button>
            {SOURCE_CATEGORY_GROUPS.map((group) => {
              const count = groupedMatches[group.source_type].length;
              const isSelected = activeCategoryFilter === group.source_type;
              return (
                <button
                  key={group.source_type}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setActiveCategoryFilter(group.source_type)}
                  style={{
                    ...styles.filterButton,
                    ...(isSelected ? styles.filterButtonActive : undefined),
                  }}
                >
                  {group.title} ({count})
                </button>
              );
            })}
          </div>

          {/* Four Source Categories */}
          {visibleCategories.map((group) => {
            const categoryMatches = groupedMatches[group.source_type];
            return (
              <section
                key={group.source_type}
                aria-label={group.title}
                data-source-category={group.source_type}
                style={styles.categorySection}
              >
                <div style={styles.categoryHeader}>
                  <div>
                    <h3 style={styles.categoryTitle}>{group.title}</h3>
                    <p style={styles.categorySubtitle}>{group.subtitle}</p>
                  </div>
                  <span style={styles.countPill}>
                    {categoryMatches.length}{" "}
                    {categoryMatches.length === 1 ? "match" : "matches"}
                  </span>
                </div>

                {categoryMatches.length === 0 ? (
                  <div style={{ fontSize: "12px", color: "#64748b" }}>
                    No {group.title.toLowerCase()} matched this triage run.
                  </div>
                ) : (
                  <div style={styles.matchesStack}>
                    {categoryMatches.map((match) => (
                      <MatchCard
                        key={`${triageResult.triage_id}-${match.record.record_id}`}
                        match={match}
                        triageId={triageResult.triage_id}
                        ticketId={triageResult.ticket_id}
                        apiBaseUrl={apiBaseUrl}
                        reviewerId={reviewerId}
                        onFeedbackSuccess={(receipt, action) =>
                          handleFeedbackSuccess(receipt, action)
                        }
                      />
                    ))}
                  </div>
                )}
              </section>
            );
          })}

          {/* Human-Only Synthesis Drafts & Triage-Level Feedback */}
          <section
            aria-label="Human-Only Triage Guidance and Drafts"
            style={styles.guidanceCard}
          >
            <div style={styles.metricsHeader}>
              <span style={styles.sectionLabel}>
                Human-Only Triage Guidance &amp; Drafts
              </span>
              {draftCopyStatus && (
                <span
                  role="status"
                  aria-live="polite"
                  style={{
                    fontSize: "12px",
                    fontWeight: 600,
                    color: "#065f46",
                  }}
                >
                  {draftCopyStatus}
                </span>
              )}
            </div>

            {triageResult.recommended_next_steps.length > 0 && (
              <div>
                <strong style={{ fontSize: "12px", color: "#334155" }}>
                  Recommended Next Steps
                </strong>
                <ul style={{ ...styles.bannerList, marginTop: "6px" }}>
                  {triageResult.recommended_next_steps.map((step, idx) => (
                    <li key={`rec-step-${idx}`}>{step}</li>
                  ))}
                </ul>
              </div>
            )}

            {triageResult.draft_internal_note && (
              <div style={styles.draftBlock}>
                <div style={styles.metricsHeader}>
                  <strong style={{ fontSize: "12px" }}>
                    draft_internal_note (Read-Only / Copyable)
                  </strong>
                  <button
                    type="button"
                    onClick={() =>
                      void handleCopyText(
                        "Internal note",
                        triageResult.draft_internal_note ?? "",
                      )
                    }
                    style={styles.refreshButton}
                  >
                    Copy Internal Note
                  </button>
                </div>
                <pre style={styles.draftText}>
                  {triageResult.draft_internal_note}
                </pre>
              </div>
            )}

            {triageResult.draft_customer_reply && (
              <div style={styles.draftBlock}>
                <div style={styles.metricsHeader}>
                  <strong style={{ fontSize: "12px" }}>
                    draft_customer_reply (Human-Editable Draft Only — Never
                    Auto-Sent)
                  </strong>
                  <button
                    type="button"
                    onClick={() =>
                      void handleCopyText(
                        "Customer reply draft",
                        triageResult.draft_customer_reply ?? "",
                      )
                    }
                    style={styles.refreshButton}
                  >
                    Copy Draft Reply
                  </button>
                </div>
                <pre style={styles.draftText}>
                  {triageResult.draft_customer_reply}
                </pre>
              </div>
            )}

            <FeedbackBar
              triageId={triageResult.triage_id}
              ticketId={triageResult.ticket_id}
              apiBaseUrl={apiBaseUrl}
              reviewerId={reviewerId}
              onFeedbackSuccess={handleFeedbackSuccess}
            />
          </section>
        </>
      )}
    </main>
  );
}

export default TriageWorkspace;
