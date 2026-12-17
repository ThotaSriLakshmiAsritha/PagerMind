export type AlertInput = { alert: string; logs: string };
export type Preset = AlertInput & { severity: string };
export type Incident = AlertInput & {
  incident_id: string;
  date: string;
  root_cause: string;
  resolution: string;
  failed_fix: string | null;
  source: string;
  cause_key?: string | null;
  supersedes?: string | null;
  cause_signature?: string[];
  similarity?: number | null;
};
export type Origin = {
  engine: "groq" | "fallback" | "safety";
  model: string | null;
  fallback_reason: string | null;
};
export function originLabel(result: Origin) {
  if (result.engine === "groq") return "Groq · " + result.model;
  if (result.engine === "safety") return "Safety rules · Groq skipped";
  return "Rules fallback · " + (result.fallback_reason || "Groq unavailable");
}
export type Result = Origin & {
  log_signal: string | null;
  confirmed_by?: string | null;
  // NLI verifier mode only (PAGERMIND_VERIFIER_MODE=nli).
  verification?: {
    status: "CONFIRMED" | "REFUTED" | "UNCONFIRMED";
    incident_id: string;
    line: string | null;
    entailment: number;
    contradiction: number;
    neutral: number;
    reason: string;
  } | null;
  instruction_lines?: number;
  reflect_summary?: string | null;
  hypotheses: string[];
  next_steps: string[];
  uncertainty: string;
  escalation: boolean;
  evidence_tier:
    | "generic"
    | "verified_repeat"
    | "similar_precedent"
    | "unconfirmed"
    | "novel"
    | "conflict";
  families: string[];
  failed_fix_warnings: string[];
  warnings: string[];
  unverified_hypotheses?: {
    hypothesis: string;
    log_line: string;
    check: string;
    model: string;
  }[];
  evidence: Incident[];
};
export const tierLabel: Record<Result["evidence_tier"], string> = {
  generic: "Generic · no memory",
  verified_repeat: "Verified repeat",
  similar_precedent: "Similar precedent",
  unconfirmed: "Similar past incident: not confirmed",
  novel: "Novel · escalated",
  conflict: "Conflicting history · escalated",
};
export type Comparison = {
  baseline: Result;
  memory: Result | null;
  error: string | null;
};
export type Health = {
  available: boolean;
  records: Incident[];
  bank_id: string;
  error?: string;
};
export type PostMortemDraft = AlertInput & {
  draft_id: string;
  cause_signature?: string[];
  service: string;
  summary: string;
  root_cause: string;
  contributing_factors: string[];
  what_worked: string[];
  failed_fix: string | null;
  resolution: string;
  detection_gap_minutes: number;
  prevention_actions: string[];
  generated_by: "groq" | "rules";
  status: "pending" | "approved" | "edited" | "rejected";
  retained_incident_id: string | null;
  created_at: string;
};
export type MentalModelPattern = {
  pattern: string;
  frequency: number;
  proven_fixes: string[];
  failed_fixes: string[];
  incident_ids: string[];
};
export type MentalModelSummary = {
  model_id: string;
  name: string;
  scope: string;
  source: "hindsight_reflect" | "groq_synthesis" | "rules_consolidation";
  version: number;
  summary: string;
  fragile_components: string[];
  patterns: MentalModelPattern[];
  avoid_actions: string[];
  evidence_ids: string[];
  updated_at: string;
};
export type MentalModelsResponse = {
  available: boolean;
  bank_id: string;
  models: MentalModelSummary[];
  error?: string;
};
export type StreamAlert = AlertInput & {
  stream_id: string;
  severity: "SEV-1" | "SEV-2" | "SEV-3";
  novel: boolean;
  timestamp: string;
  service: string;
};
export type SystemName = "no_memory" | "keyword_rag" | "hindsight";
export const systemLabel: Record<SystemName, string> = {
  no_memory: "No memory",
  keyword_rag: "Keyword RAG (BM25)",
  hindsight: "Hindsight",
};
export type Ratio = { passed: number; total: number; ci95: number[] | null };
export type Outcomes = {
  confirmed_correct: number;
  escalated_right_surfaced: number;
  correctly_escalated: number;
  escalated_not_surfaced: number;
  confident_wrong: number;
  total: number;
};
export type SystemSummary = {
  top_cause: Ratio;
  right_cause_first?: Ratio;
  recall_at_3: Ratio;
  family: Ratio;
  confident_wrong: Ratio;
  outcomes?: Outcomes;
  latency_ms: { p50: number | null; p95: number | null };
};
export type Measurement = Origin & {
  top: string | null;
  tier: Result["evidence_tier"];
  escalated: boolean;
  evidence: string[];
  outcome: "correct" | "abstained_correctly" | "abstained" | "confident_wrong";
  ms: number;
};
export type Evaluation = {
  set: "main" | "heldout" | "lookalikes_v2";
  label?: string | null;
  bank_id: string | null;
  error: string | null;
  kinds: Record<string, number>;
  systems: Record<SystemName, SystemSummary> | null;
  denominators?: Record<string, string>;
  cases: ({
    kind: string;
    alert: string;
    expected: string | null;
  } & Partial<Record<SystemName, Measurement>>)[];
};
export type CurveStep = {
  step: number;
  alert: string;
  seen_before: boolean;
} & Record<
  SystemName,
  { outcome: Measurement["outcome"]; top: string | null; evidence: string[]; accuracy: number }
>;
export type LearningCurveReport = {
  error: string | null;
  total_incidents: number;
  note: string;
  systems: Record<
    SystemName,
    {
      correct: number;
      abstained_correctly: number;
      abstained: number;
      confident_wrong: number;
      final_accuracy: number;
      right: number;
      total: number;
      ci95: number[] | null;
      confident_wrong_ci95: number[] | null;
    }
  >;
  steps: CurveStep[];
};

export type MemoryDiff = {
  changed: boolean;
  previous_top: string | null;
  new_top: string | null;
  previous_escalation: boolean;
  new_escalation: boolean;
  previous_tier: Result["evidence_tier"];
  new_tier: Result["evidence_tier"];
  new_evidence: {
    incident_id: string;
    root_cause: string;
    similarity: number | null;
    reviewed: boolean;
    failed_fix: string | null;
  }[];
  dropped_evidence: string[];
  explanation: string;
};

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await response.json().catch(() => null);
  if (!response.ok || !data)
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : response.status === 422
          ? "Check the alert and log lengths. Blank text is invalid."
          : "Unable to reach PagerMind. Check the API on port 8000.",
    );
  return data;
}
