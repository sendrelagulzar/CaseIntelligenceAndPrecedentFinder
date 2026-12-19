# Precedent Finder Architecture

## End-to-End Pipeline

```mermaid
flowchart TD
    subgraph Ingestion["1. Multi-Source Ingestion & Ticket Intake"]
        UI["Frontend Workspace (frontend/src/App.tsx)"]
        Intake["IntakePanel (frontend/src/components/IntakePanel.tsx)\nLoads GET /api/scenarios & submits POST /api/triage"]
        Seed["Seed Knowledge Store (backend/app/seed_data.py)\n40 PrecedentRecord items: 10 known_bug, 8 playbook,\n8 active_case, 14 historical_case"]
        Schema["Strict Schemas (backend/app/models.py)\nTicketInput -> TriageResponse"]
        UI --> Intake
        Intake -->|"POST /api/triage (TicketInput)"| Schema
    end

    subgraph Extraction["2. Signal Extraction (backend/app/extractor.py)"]
        ExtGate{"GEMINI_API_KEY / GOOGLE_API_KEY\npresent & within 8.0s timeout?"}
        ExtLLM["Gemini Extraction (gemini-2.5-flash)\nextraction_mode = live_llm"]
        ExtFallback["Deterministic Rules & Regex Fallback\nextraction_mode = fallback"]
        Signals["ExtractedSignals\nsummary, product_area, detected_version,\nenvironment, error_codes, symptoms,\nkeywords, components, suspected_severity"]
        Schema --> ExtGate
        ExtGate -->|"Yes (success)"| ExtLLM --> Signals
        ExtGate -->|"No key / timeout / error"| ExtFallback --> Signals
    end

    subgraph Retrieval["3. Parallel Retrieval & Metadata Filtering (backend/app/retriever.py)"]
        Filter["Filter by include_sources (4 SourceType buckets)\nand optional component / version / status filters"]
        RetGate{"GEMINI_API_KEY / GOOGLE_API_KEY\npresent & embed_content succeeds?"}
        RetLLM["Gemini Embeddings (gemini-embedding-001)\nCosine similarity + _EMBEDDING_CACHE\nmode = live_llm"]
        RetFallback["TF-IDF Cosine Similarity Fallback\nmode = fallback"]
        CandScore["Per-Source Candidate Scoring & Top-K Bucketing\nRetrievedPrecedent with ScoreBreakdown"]
        Seed --> Filter
        Signals --> Filter
        Filter --> RetGate
        RetGate -->|"Yes (success)"| RetLLM --> CandScore
        RetGate -->|"No key / timeout / error"| RetFallback --> CandScore
    end

    subgraph Ranking["4. Hybrid Ranking & Version/Novelty Guardrails (backend/app/ranker.py)"]
        Rank["Hybrid Scoring & Priority Weighting\n0.74*evidence + 0.14*version + 0.12*verification\ntimes _SOURCE_PRIORITY"]
        VerCheck["Version & Verification Penalties\nUnverified / no_response: x0.55\nversion_mismatch / stale_version: x0.70"]
        NovelAssess{"NovelIssueGuardrail\nbest_evidence < 0.35 or\nunmatched codes/unverified?"}
        PromotePB["Promote PB-204 to Rank #1\nSet escalation_recommended = true\nconfidence_level = low or none"]
        RankedOut["Ranked PrecedentMatch List (top_k)\n+ NovelIssueGuardrail"]
        CandScore --> Rank --> VerCheck --> NovelAssess
        NovelAssess -->|"is_novel_issue = true"| PromotePB --> RankedOut
        NovelAssess -->|"is_novel_issue = false"| RankedOut
    end

    subgraph Synthesis["5. Grounded TSR Synthesis & Feedback Loop"]
        SynGate{"GEMINI_API_KEY / GOOGLE_API_KEY\n& grounded citation/safety checks pass?"}
        SynLLM["Gemini Grounded Synthesis (gemini-2.5-flash)\nVerified allowed_ids & no fabricated root cause\nmode = live_llm"]
        SynFallback["Deterministic Template Synthesis\nmode = fallback"]
        Resp["TriageResponse + DomainGuardrails\nrecommended_next_steps, draft_internal_note,\ndraft_customer_reply (draft-only)"]
        Workspace["TriageWorkspace & MatchCard\n(frontend/src/components/TriageWorkspace.tsx,\nMatchCard.tsx)"]
        Feedback["FeedbackBar -> POST /api/feedback\nconfirmed_fix, linked_duplicate, flagged_gap"]
        Metrics["Runtime Metrics Store (backend/app/main.py)\nGET /api/metrics + time-saved & alias headers"]
        RankedOut --> SynGate
        SynGate -->|"Yes (grounded & safe)"| SynLLM --> Resp
        SynGate -->|"No key / error / ungrounded"| SynFallback --> Resp
        Resp --> Workspace --> Feedback --> Metrics
        Metrics -->|"Refresh metrics strip"| Workspace
    end
```

---

## Component & Endpoint Map

| Layer | File(s) | Key Symbols / Endpoints |
| :--- | :--- | :--- |
| **Schemas & Guardrail Contracts** | `backend/app/models.py` | `TicketInput`, `ExtractedSignals`, `PrecedentRecord`, `ScoreBreakdown`, `PrecedentMatch`, `NovelIssueGuardrail`, `DomainGuardrails`, `TriageResponse`, `FeedbackEvent`, `FeedbackReceipt`, `MetricsSummary`, `_validate_safe_action_steps` |
| **API & Metrics Loop** | `backend/app/main.py` | `GET /api/scenarios`, `POST /api/triage`, `POST /api/feedback`, `GET /api/metrics`, `_normalize_feedback_payload`, `compute_estimated_triage_time_saved_minutes` |
| **Immutable Seed Corpus** | `backend/app/seed_data.py` | `RECORDS` (40 items across `known_bug`, `playbook`, `active_case`, `historical_case`), `SCENARIOS` (5 presets), `get_records`, `get_scenarios` |
| **Signal Extraction** | `backend/app/extractor.py` | `extract_signals`, `_extract_deterministic_signals`, `_PRODUCT_AREA_RULES`, `_ERROR_SIGNATURE_PATTERN` |
| **Multi-Source Retrieval** | `backend/app/retriever.py` | `retrieve_precedents`, `retrieve_by_source`, `_compute_embedding_similarities`, `_compute_tfidf_similarities`, `_matches_explicit_filters` |
| **Ranking & Novelty Guardrail** | `backend/app/ranker.py` | `rank_precedents`, `_evaluate_version_alignment`, `_compute_recency_and_verification_score`, `_assess_novel_issue`, `_promote_diagnostic_playbook` (`NOVEL_DIAGNOSTIC_PLAYBOOK_ID = "PB-204"`) |
| **Grounded Synthesis** | `backend/app/synthesizer.py` | `synthesize_guidance`, `_synthesize_fallback`, `_citations_are_grounded`, `_is_step_safe` |
| **Frontend Workspace** | `frontend/src/App.tsx`, `IntakePanel.tsx`, `TriageWorkspace.tsx`, `MatchCard.tsx`, `FeedbackBar.tsx` | Preset scenario intake, `ExtractedSignals` chips, categorized match cards with `ScoreBreakdown`, copy-only drafts, and TSR feedback submission |

---

## Deterministic Fallback Behavior

Every external Gemini API call (`google-genai`) is isolated inside a `try/except` block with an `8.0` second timeout (`DEFAULT_TIMEOUT_SECONDS = 8.0`) and automatically falls back without crashing when `GEMINI_API_KEY` / `GOOGLE_API_KEY` is missing, rate-limited, timed out, or returns invalid/ungrounded output:

1. **Signal Extraction (`backend/app/extractor.py`)**: Computes `_extract_deterministic_signals` first as a baseline using `_PRODUCT_AREA_RULES`, `_ENVIRONMENT_KEYWORDS`, `_ERROR_SIGNATURE_PATTERN`, `_VERSION_PATTERN`, and `_RECENT_CHANGE_PATTERN`. If `gemini-2.5-flash` fails or no key is set, returns the baseline with `extraction_mode="fallback"`.
2. **Retrieval (`backend/app/retriever.py`)**: Computes TF-IDF cosine similarity (`_compute_tfidf_similarities`) across filtered `PrecedentRecord` entries as a fallback. If `gemini-embedding-001` fails, times out, or lacks an API key, returns TF-IDF scores with `mode="fallback"`.
3. **Synthesis (`backend/app/synthesizer.py`)**: Generates a deterministic template response (`_synthesize_fallback`) first. Even when `gemini-2.5-flash` responds, `synthesize_guidance` rejects the LLM output and falls back if any cited ID is outside `allowed_ids` (`_citations_are_grounded`), if any step violates `_is_step_safe`, or if `guardrail.is_novel_issue` is true and the text matches `_FABRICATED_ROOT_CAUSE_PATTERN` or omits diagnostic collection cues (`diagnostic`, `log`, `bundle`, `reproduc`, `pb-204`).
4. **Pipeline Mode Tracking (`backend/app/main.py`)**: `POST /api/triage` sets `TriageResponse.mode` to `"live_llm"` only when `extractor`, `retriever`, and `synthesizer` all run in `"live_llm"`; otherwise it sets `mode="fallback"` and populates `fallback_reason` naming the fallback stage(s).

---

## Human-in-the-Loop & Domain Guardrail Behavior

Precedent Finder strictly enforces read-only triage assistance with human support engineer (TSR) approval required at every step:

- **Zero Auto-Reply & Zero Bug Mutation (`backend/app/models.py`)**: `DomainGuardrails` locks `auto_reply_allowed=False`, `auto_bug_close_allowed=False`, `bug_mutation_allowed=False`, `human_approval_required=True`, and lists `FORBIDDEN_ACTION_IDENTIFIERS` (`auto_reply`, `auto_send_reply`, `send_customer_reply`, `auto_close_bug`, `close_bug`, `close_engineering_bug`, `mutate_bug`, `update_bug_status`). `MetricsSummary` pins `auto_replies_sent=0` and `auto_bugs_closed=0`.
- **Schema-Level Step Validation (`backend/app/models.py`)**: `PrecedentRecord.action_steps`, `PrecedentMatch.action_steps`, `NovelIssueGuardrail.safe_next_steps`, and `TriageResponse.recommended_next_steps` all run `_validate_safe_action_steps`, raising a Pydantic `ValidationError` if any step attempts to auto-send a customer reply or auto-close/mutate an engineering bug.
- **Version & Verification Demotion (`backend/app/ranker.py`)**: Precedents with `VerificationStatus.UNVERIFIED` or `"no_response"` in `status` are penalized (`* 0.55`) and marked `needs_verification=True`. Records with `version_mismatch=True` or `VerificationStatus.STALE_VERSION` are penalized (`* 0.70`) and prefixed with a version-verification action step. Both restrict `recommended_actions` to `[collect_logs, request_reproduction, investigate]` (no `draft_customer_reply` or `apply_workaround`).
- **Novel / Low-Confidence Guardrail (`backend/app/ranker.py`, `backend/app/synthesizer.py`)**: When `best_evidence < 0.35`, error codes have zero overlap with low product-area overlap, or no verified precedent meets the `0.45` threshold, `NovelIssueGuardrail` activates (`is_novel_issue=True`, `escalation_recommended=True`, `requires_human_review=True`), promotes diagnostic playbook `PB-204` to rank `#1`, and blocks root-cause fabrication in internal notes and customer reply drafts.
- **UI & Feedback Isolation (`frontend/src/components/`)**: `TriageWorkspace.tsx` renders `draft_internal_note` and `draft_customer_reply` strictly as read-only copyable `<pre>` blocks labeled as human-editable drafts, while `FeedbackBar.tsx` records TSR decisions (`confirmed_fix`, `linked_duplicate`, `flagged_gap` normalized via `_FEEDBACK_DECISION_ALIASES` in `backend/app/main.py`) to `POST /api/feedback` without mutating external ticket or bug systems.
