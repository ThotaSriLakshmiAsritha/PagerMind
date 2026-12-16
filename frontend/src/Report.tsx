import {
  ArrowRight,
  BrainCircuit,
  Check,
  ChevronDown,
  FileText,
  Layers,
  ShieldAlert,
  TriangleAlert,
} from "lucide-react";
import { originLabel, type Incident, type Result } from "./api";

export function Evidence({
  item,
  expanded,
}: {
  item: Incident;
  expanded?: boolean;
}) {
  return (
    <details open={expanded}>
      <summary>
        <FileText size={16} />
        <code>{item.incident_id}</code>
        <span>{item.alert}</span>
        <ChevronDown size={16} />
      </summary>
      <div className="source">
        <small>
          {item.date} ·{" "}
          {item.source === "seed" ? "Synthetic seed" : "Engineer review"}
        </small>
        <pre>{item.logs}</pre>
        <p>
          <b>Root cause</b> {item.root_cause}
        </p>
        {item.failed_fix && (
          <p>
            <b>Failed attempt</b> {item.failed_fix}
          </p>
        )}
        <p>
          <b>Resolved</b> {item.resolution}
        </p>
      </div>
    </details>
  );
}

export function Report({
  memory = false,
  result,
  error,
  busy,
}: {
  memory?: boolean;
  result?: Result | null;
  error?: string | null;
  busy: boolean;
}) {
  const Icon = memory ? BrainCircuit : Layers;
  const failed = result?.evidence.filter((r) => r.failed_fix) ?? [];
  return (
    <article className={"panel report " + (memory ? "accent" : "")}>
      <div className="heading">
        <span className="tile">
          <Icon size={21} />
        </span>
        <div>
          <h3>{memory ? "With Hindsight" : "Baseline"}</h3>
          <small>
            {memory
              ? result?.evidence.length
                ? result.evidence
                    .slice(0, 2)
                    .map((r) => r.incident_id)
                    .join(" · ")
                : "Incident memory"
              : "Alert and logs only"}
          </small>
        </div>
        {result && (
          <span
            className={
              "pill " +
              (result.escalation ? "amber" : memory ? "purple" : "neutral")
            }
          >
            {result.escalation
              ? "Escalate"
              : result.uncertainty + " uncertainty"}
          </span>
        )}
      </div>
      {!result ? (
        <div className="empty">
          {busy
            ? "Analyzing alert…"
            : error ||
              (memory
                ? "Run a comparison to recall related incidents."
                : "Run a comparison to see the initial diagnosis.")}
        </div>
      ) : (
        <>
          <small className={"origin " + result.engine}>
            {originLabel(result)}
          </small>
          {result.log_signal && (
            <small>
              Log signal · <code>{result.log_signal}</code>
            </small>
          )}
          {result.reflect_summary && (
            <div className="reflectBox">
              <small>Hindsight reflect</small>
              <p>{result.reflect_summary}</p>
            </div>
          )}
          {result.escalation && (
            <p className="warning">
              <ShieldAlert size={17} /> {result.uncertainty} uncertainty · human
              escalation required
            </p>
          )}
          <h4>Ranked hypotheses</h4>
          {!result.hypotheses.length && (
            <p>Insufficient evidence for a diagnosis.</p>
          )}
          {result.hypotheses.map((h, i) => (
            <div className="line rank" key={h}>
              <span>{i + 1}</span>
              {h}
            </div>
          ))}
          <h4>Suggested next steps</h4>
          {result.next_steps.map((s) => (
            <div className="line" key={s}>
              <ArrowRight size={16} />
              {s}
            </div>
          ))}
          {failed.map((i) => (
            <div className="warning" key={i.incident_id}>
              <TriangleAlert size={16} />
              <span>
                <b>{i.incident_id}</b> · {i.failed_fix}
              </span>
            </div>
          ))}
          <div className="evidence">
            <h4>
              Incident evidence <span>{result.evidence.length}</span>
            </h4>
            {result.evidence.map((item) => (
              <Evidence key={item.incident_id} item={item} />
            ))}
            {!result.evidence.length && (
              <small>
                {memory
                  ? "No matching incidents recalled."
                  : "Memory disabled for this response."}
              </small>
            )}
          </div>
          <small className="foot">
            <Check size={14} />
            {result.escalation
              ? "Escalation advised"
              : "No escalation advised"}{" "}
            · Human approval required
          </small>
        </>
      )}
    </article>
  );
}
