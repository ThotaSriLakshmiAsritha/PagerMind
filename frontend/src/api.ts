export type AlertInput = { alert: string; logs: string };
export type Preset = AlertInput & { severity: string };
export type Incident = AlertInput & {
  incident_id: string;
  date: string;
  root_cause: string;
  resolution: string;
  failed_fix: string | null;
  source: string;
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
  reflect_summary?: string | null;
  hypotheses: string[];
  next_steps: string[];
  uncertainty: string;
  escalation: boolean;
  evidence: Incident[];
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
export type LearningCurveStep = {
  step: number;
  alert: string;
  family: string;
  recalled_count: number;
  baseline_correct: boolean;
  memory_correct: boolean;
  baseline_mttr: number;
  memory_mttr: number;
  avoided_failed_fix: boolean;
  baseline_accuracy: number;
  memory_accuracy: number;
  mental_model_observations: number;
};
export type LearningCurveReport = {
  simulated: true;
  total_incidents: number;
  baseline_avg_mttr: number;
  memory_avg_mttr: number;
  mttr_reduction_pct: number;
  baseline_final_accuracy: number;
  memory_final_accuracy: number;
  steps: LearningCurveStep[];
};
type Metrics = Record<
  "correct" | "hit" | "routing",
  { passed: number; total: number }
>;
type Measurement = Origin & {
  top: string | null;
  escalated: boolean;
  evidence: string[];
};
export type Evaluation = {
  baseline: Metrics;
  memory: Metrics | null;
  error: string | null;
  cases: {
    alert: string;
    expected: string | null;
    baseline: Measurement;
    memory?: Measurement;
  }[];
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
