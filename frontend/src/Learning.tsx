import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  CircleCheck,
  Clock3,
  Database,
  History,
  RotateCcw,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import {
  originLabel,
  type Comparison,
  type Health,
  type Incident,
  type Result,
} from "./api";
import { Evidence } from "./Report";

export type Replay = { id: string; before: Result };

export function newDemo() {
  const trace = crypto.randomUUID().slice(0, 8);
  return {
    alert: "Receipt export delayed",
    logs: `16:42:01 WARN  receipt renderer waiting for font bundle
16:42:02 ERROR export stalled • trace=${trace}
16:42:03 INFO  receipt delivery pending`,
  };
}

export const demoResolution = {
  root_cause: "Missing font bundle in the receipt renderer",
  failed_fix: "Retrying the export left the renderer waiting.",
  resolution:
    "The engineer restored the missing font bundle and verified receipt delivery.",
};

export function DemoSteps({ step }: { step: number }) {
  const labels = ["Investigate", "Review & save", "Replay alert"];
  const hints = [
    "Run the new receipt alert to check for a previous resolution.",
    "Review the fictional engineer’s findings before saving to Hindsight.",
    "Replay the identical alert and look for the saved incident ID.",
    "Compare the first investigation with the replay below.",
  ];
  return (
    <div className="demoSteps">
      <ol>
        {labels.map((name, i) => (
          <li
            key={name}
            className={i < step ? "complete" : ""}
            aria-current={step === i ? "step" : undefined}
          >
            <span>{i < step ? <Check size={13} /> : i + 1}</span>
            {name}
          </li>
        ))}
      </ol>
      <p>{hints[step]}</p>
    </div>
  );
}

function Finding({ label, result }: { label: string; result: Result }) {
  return (
    <div className="finding">
      <small>
        {label} · {result.escalation ? "Escalate" : "Review"}
      </small>
      <strong>{result.hypotheses[0] || "Insufficient evidence"}</strong>
      <small>{originLabel(result)}</small>
    </div>
  );
}

export function ChangeSummary({
  comparison,
  replay,
}: {
  comparison: Comparison;
  replay?: Replay;
}) {
  const { memory, baseline } = comparison;
  if (!memory) return null;
  const prior = replay?.before ?? baseline;
  const matches = memory.evidence;
  const supporting = matches.filter(
    (r) => r.root_cause === memory.hypotheses[0],
  );
  const recalled = replay && matches.some((r) => r.incident_id === replay.id);
  const repeated =
    replay && prior.evidence.some((r) => r.incident_id === replay.id);
  const changed = prior.hypotheses[0] !== memory.hypotheses[0];
  const conflicts = new Set(matches.map((r) => r.root_cause)).size > 1;
  const title = replay
    ? !recalled
      ? "Saved record not recalled"
      : repeated
        ? "Existing record recalled"
        : "New resolution recalled"
    : !matches.length
      ? "No matching precedent"
      : conflicts
        ? "Conflicting incident reports"
        : changed
          ? "What changed with memory"
          : "Leading hypothesis unchanged";
  const reason = conflicts
    ? "The records point to different causes. Escalate for human review."
    : !matches.length
      ? "No prior incident qualified as evidence. A human investigation is required."
      : supporting.length
        ? `${supporting.map((r) => r.incident_id).join(" and ")} recorded the same cause as the leading hypothesis.`
        : "Previous incidents supplied context, but their causes did not rank first.";
  const differentEngine =
    prior.engine !== memory.engine &&
    ![prior.engine, memory.engine].includes("safety");
  return (
    <section
      className="delta panel"
      aria-label="Comparison highlights"
      aria-live="polite"
    >
      <h3>
        {replay ? (
          recalled ? (
            <CircleCheck size={18} />
          ) : (
            <TriangleAlert size={18} />
          )
        ) : (
          <History size={18} />
        )}
        {title}
      </h3>
      <div className="pair">
        <Finding label={replay ? "Before saving" : "Baseline"} result={prior} />
        <ArrowRight size={20} />
        <Finding
          label={replay ? "After replay" : "With Hindsight"}
          result={memory}
        />
      </div>
      <p>
        {replay && !recalled
          ? `Hindsight saved ${replay.id}, but this response did not cite it. `
          : ""}
        {reason}
      </p>
      {differentEngine && (
        <small>
          One response used fallback rules. The difference may also reflect the
          change of engine.
        </small>
      )}
    </section>
  );
}

const displayDate = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : displayDate.format(date);
}

export function Timeline({
  health,
  openBank,
  load,
  selectedIds = [],
  busy = false,
}: {
  health?: Health;
  openBank?: () => void;
  load: (record: Incident) => void;
  selectedIds?: string[];
  busy?: boolean;
}) {
  const [expanded, setExpanded] = useState("");
  const records = [...(health?.records ?? [])].sort(
    (a, b) =>
      b.date.localeCompare(a.date) ||
      b.incident_id.localeCompare(a.incident_id),
  );
  const items = openBank ? records.slice(0, 4) : records;
  const current = items.find((r) => r.incident_id === expanded);
  return (
    <section className="timeline" aria-label="Hindsight memory timeline">
      <div className="bar">
        <h2>
          Memory timeline <span>{records.length}</span>
        </h2>
        {openBank && (
          <button className="text" onClick={openBank}>
            View bank <ArrowUpRight size={15} />
          </button>
        )}
      </div>
      <p>
        {openBank
          ? "Recent incidents recalled from Hindsight"
          : "Recalled incidents · newest date first"}
      </p>
      {!health ? (
        <p role="status">Reading Hindsight…</p>
      ) : health.available && !items.length ? (
        <p>
          Preload with <code>python -m backend.seed_memory</code>.
        </p>
      ) : null}
      <ol className="events">
        {items.map((r) => {
          const cited = selectedIds.includes(r.incident_id);
          const Icon = cited
            ? Check
            : r.source === "review"
              ? ShieldCheck
              : Database;
          return (
            <li key={r.incident_id} className={cited ? "cited" : ""}>
              <button
                className="event"
                aria-expanded={expanded === r.incident_id}
                onClick={() =>
                  setExpanded(expanded === r.incident_id ? "" : r.incident_id)
                }
              >
                <span className="date">
                  <span>
                    <Icon size={15} />
                  </span>
                  <time dateTime={r.date}>{dateLabel(r.date)}</time>
                </span>
                <span className="eventBody">
                  <span className="eventId">
                    <code>{r.incident_id}</code>
                    <ChevronDown size={15} />
                  </span>
                  <strong>{r.alert}</strong>
                  <span className="cause">{r.root_cause}</span>
                  <span className="badgeRow">
                    <CircleCheck size={14} />
                    {cited
                      ? "Cited in comparison"
                      : r.source === "review"
                        ? "Engineer review"
                        : "Resolved"}
                    {r.failed_fix && <span>Failed fix</span>}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      {current && (
        <div className="panel expanded">
          <div className="bar">
            <h3>
              <Clock3 size={17} /> {current.incident_id}
            </h3>
            <button disabled={busy} onClick={() => load(current)}>
              <RotateCcw size={14} />
              Load this alert
            </button>
          </div>
          <Evidence item={current} expanded />
        </div>
      )}
    </section>
  );
}
