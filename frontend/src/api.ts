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
