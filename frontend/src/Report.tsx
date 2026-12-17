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
import { originLabel, tierLabel, type Incident, type Result } from "./api";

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
          {item.similarity != null &&
            ` · similarity ${item.similarity.toFixed(2)}`}
          {item.supersedes && ` · supersedes ${item.supersedes}`}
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
          {(result.failed_fix_warnings ?? []).length > 0 && (
            <div className="deadEnd" role="alert">
              <TriangleAlert size={18} />
              <div>
                <b>Don't repeat this: it failed before</b>
                {(result.failed_fix_warnings ?? []).map((w) => (
                  <span key={w}>{w}</span>
                ))}
              </div>
            </div>
          )}
          {memory && result.evidence[0] && (
            <p className="bestMatch">
              Best match <code>{result.evidence[0].incident_id}</code>
              {result.evidence[0].similarity != null && (
                <>
                  {" "}
                  · similarity{" "}
                  <b>{result.evidence[0].similarity.toFixed(2)}</b>
                </>
              )}{" "}
              ·{" "}
              {result.evidence[0].source === "review"
                ? "engineer reviewed"
                : "seed incident"}
            </p>
          )}
          {(result.instruction_lines ?? 0) > 0 && (
            <p className="injectionBadge" role="status" data-testid="injection-badge">
              <ShieldAlert size={15} /> Instruction-like text in logs ignored
              <small>
                {result.instruction_lines} line
                {result.instruction_lines === 1 ? "" : "s"} treated as data,
                not instructions. The diagnosis does not change.
              </small>
            </p>
          )}
          <div className="badgeRow">
            {result.evidence_tier && (
              <span className={"tier " + result.evidence_tier}>
                {tierLabel[result.evidence_tier]}
              </span>
            )}
            {(result.families ?? []).map((f) => (
              <span className="tier family" key={f}>
                {f.replace("_", " ")}
              </span>
            ))}
          </div>
          <small className={"origin " + result.engine}>
            {originLabel(result)}
          </small>
          {(result.warnings ?? []).map((w) => (
            <small className="origin fallback" key={w}>
              {w}
            </small>
          ))}
          {memory && result.confirmed_by && !result.verification && (
            <small className="confirmed">
              Cause confirmed in these logs · <code>{result.confirmed_by}</code>
            </small>
          )}
          {memory && result.verification?.status === "CONFIRMED" && (
            <small className="confirmed" data-testid="nli-confirmed">
              Cause confirmed by this log line (entailment{" "}
              {result.verification.entailment.toFixed(2)}) ·{" "}
              <code>{result.verification.line}</code>
            </small>
          )}
          {memory && result.verification?.status === "REFUTED" && (
            <p className="unconfirmed" role="note" data-testid="nli-refuted">
              Matches {result.verification.incident_id}'s symptom, but this line
              contradicts it: <code>{result.verification.line}</code>
            </p>
          )}
          {memory && result.verification?.status === "UNCONFIRMED" && result.evidence_tier === "unconfirmed" && (
            <p className="unconfirmed" role="note">
              Same symptoms as {result.verification.incident_id}, but no log line
              entails its cause. Shown as a candidate only.
            </p>
          )}
          {memory && !result.verification && result.evidence_tier === "unconfirmed" && (
            <p className="unconfirmed" role="note">
              Same symptoms as {result.evidence[0]?.incident_id}, but its cause
              signature is not in these logs. Shown as a candidate only.
            </p>
          )}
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
          {(result.unverified_hypotheses ?? []).length > 0 && (
            <div className="unverified" aria-label="Unverified hypotheses">
              <b>UNVERIFIED: no past incident</b>
              <small>
                Model guesses for a human to check. Escalation stays on.
              </small>
              {result.unverified_hypotheses!.map((g) => (
                <div key={g.hypothesis}>
                  <span>{g.hypothesis}</span>
                  <small>
                    Cites <code>{g.log_line}</code> · check: {g.check} ·{" "}
                    {g.model}
                  </small>
                </div>
              ))}
            </div>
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
