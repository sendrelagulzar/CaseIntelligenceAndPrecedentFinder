import { useState } from "react";
import type { CSSProperties } from "react";
import "./App.css";
import { IntakePanel } from "./components/IntakePanel";
import type { TriageResponse } from "./components/IntakePanel";
import { TriageWorkspace } from "./components/TriageWorkspace";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === "string" && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, "");
  }
  return DEFAULT_API_BASE_URL;
}

const headerStyles: Record<string, CSSProperties> = {
  header: {
    backgroundColor: "#0f172a",
    color: "#f8fafc",
    borderBottom: "1px solid #1e293b",
  },
  headerInner: {
    maxWidth: "1440px",
    margin: "0 auto",
    padding: "14px 24px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "12px",
    flexWrap: "wrap",
    boxSizing: "border-box",
  },
  titleGroup: {
    display: "flex",
    flexDirection: "column",
    gap: "2px",
  },
  title: {
    margin: 0,
    fontSize: "20px",
    fontWeight: 800,
    color: "#ffffff",
    letterSpacing: "-0.01em",
  },
  subtitle: {
    margin: 0,
    fontSize: "12px",
    color: "#cbd5e1",
  },
  badges: {
    display: "flex",
    alignItems: "center",
    gap: "8px",
    flexWrap: "wrap",
  },
  guardrailPill: {
    display: "inline-flex",
    alignItems: "center",
    padding: "4px 10px",
    borderRadius: "9999px",
    backgroundColor: "#064e3b",
    border: "1px solid #10b981",
    color: "#d1fae5",
    fontSize: "11px",
    fontWeight: 700,
  },
  endpointPill: {
    display: "inline-flex",
    alignItems: "center",
    padding: "4px 10px",
    borderRadius: "9999px",
    backgroundColor: "#1e293b",
    border: "1px solid #334155",
    color: "#e2e8f0",
    fontSize: "11px",
    fontWeight: 600,
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace",
  },
};

export function App() {
  const apiBaseUrl = resolveApiBaseUrl();

  const [triageResult, setTriageResult] = useState<TriageResponse | null>(null);
  const [isTriaging, setIsTriaging] = useState<boolean>(false);
  const [triageError, setTriageError] = useState<string | null>(null);
  const [metricsRefreshKey, setMetricsRefreshKey] = useState<number>(0);

  return (
    <div className="pf-app-shell">
      <header style={headerStyles.header}>
        <div style={headerStyles.headerInner}>
          <div style={headerStyles.titleGroup}>
            <h1 style={headerStyles.title}>Precedent Finder</h1>
            <p style={headerStyles.subtitle}>
              Support Triage &amp; Precedent Intelligence Workspace
            </p>
          </div>

          <div style={headerStyles.badges}>
            <span style={headerStyles.guardrailPill}>
              Human-Only TSR Controls · Never Auto-Replies · Never Mutates Bugs
            </span>
            <span style={headerStyles.endpointPill}>API: {apiBaseUrl}</span>
          </div>
        </div>
      </header>

      <div className="pf-workspace-grid">
        <IntakePanel
          apiBaseUrl={apiBaseUrl}
          triageResult={triageResult}
          onScenarioSelect={() => {
            setTriageError(null);
          }}
          onTriageStart={() => {
            setIsTriaging(true);
            setTriageError(null);
          }}
          onTriageSuccess={(response) => {
            setIsTriaging(false);
            setTriageError(null);
            setTriageResult(response);
            setMetricsRefreshKey((prev) => prev + 1);
          }}
          onTriageError={(message) => {
            setIsTriaging(false);
            setTriageError(message);
          }}
        />

        <TriageWorkspace
          apiBaseUrl={apiBaseUrl}
          triageResult={triageResult}
          isTriaging={isTriaging}
          triageError={triageError}
          metricsRefreshKey={metricsRefreshKey}
          onFeedbackRecorded={() => {
            setMetricsRefreshKey((prev) => prev + 1);
          }}
        />
      </div>
    </div>
  );
}

export default App;
