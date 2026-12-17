import { useState } from "react";
import { Play, TrendingUp } from "lucide-react";
import {
  api,
  originLabel,
  systemLabel,
  type Evaluation,
  type LearningCurveReport,
  type Outcomes,
  type Ratio,
  type SystemName,
} from "./api";

const systems: SystemName[] = ["no_memory", "keyword_rag", "hindsight"];

const metrics: [string, string, string][] = [
  ["right_cause_first", "Right cause ranked #1 (confirmed or not)", "higher"],
  ["top_cause", "Confirmed exact cause (answered, not escalated)", "higher"],
  ["recall_at_3", "Right past incident in the top 3", "higher"],
  ["family", "Right failure family", "higher"],
  ["confident_wrong", "Confidently wrong (not escalated, wrong answer)", "lower"],
];

// Each case is in exactly one bucket; the counts sum to the set size.
const buckets: [keyof Outcomes, string][] = [
  ["confirmed_correct", "Confirmed correct"],
  ["escalated_right_surfaced", "Escalated, right cause surfaced in the top candidates"],
  ["correctly_escalated", "Correctly escalated (case expects escalation: novel, conflict, look-alike)"],
  ["escalated_not_surfaced", "Escalated without the right cause surfaced"],
  ["confident_wrong", "Confidently wrong"],
];

const outcomeText = {
  correct: "Correct",
  abstained_correctly: "Escalated (right)",
  abstained: "Escalated (missed)",
  confident_wrong: "Confidently wrong",
};

function cell(r: Ratio) {
  return (
    <>
      {r.passed} / {r.total}
      {r.ci95 && (
        <small>
          95% CI {r.ci95[0]}–{r.ci95[1]}%
        </small>
      )}
    </>
  );
}

const curveSeries: [SystemName, string][] = [
  ["hindsight", "Hindsight"],
  ["keyword_rag", "Keyword RAG (BM25)"],
  ["no_memory", "No memory"],
];

function CurveChart({ curve }: { curve: LearningCurveReport }) {
  const W = 1000;
  const H = 200;
  const P = 40;
  const n = curve.steps.length;
  const x = (i: number) => P + (i * (W - 2 * P)) / Math.max(1, n - 1);
  const y = (a: number) => H - P - (a / 100) * (H - 2 * P);
  return (
    <figure className="curveChart">
      <svg
        className="curveSvg"
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Cumulative share of right answers after each of the 20 incidents"
      >
        {[0, 50, 100].map((g) => (
          <g key={g}>
            <line className="gridLine" x1={P} x2={W - P} y1={y(g)} y2={y(g)} />
            <text className="axisLabel" x={P - 6} y={y(g) + 3} textAnchor="end">
              {g}%
            </text>
          </g>
        ))}
        {[1, n].map((i) => (
          <text key={i} className="axisLabel" x={x(i - 1)} y={H - 10} textAnchor="middle">
            #{i}
          </text>
        ))}
        {curveSeries.map(([s]) => (
          <polyline
            key={s}
            className={"series " + s}
            points={curve.steps.map((st, i) => `${x(i)},${y(st[s].accuracy)}`).join(" ")}
          />
        ))}
      </svg>
      <figcaption className="legendRow">
        {curveSeries.map(([s, label]) => (
          <span key={s}>
            <i className={"swatch " + s} />
            {label}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

function Curve({ curve }: { curve: LearningCurveReport }) {
  return (
    <div className="curveWrap">
      <div className="kpiRow">
        {systems.map((s) => (
          <div className={"kpiCard " + (s === "hindsight" ? "accentKpi" : "")} key={s}>
            <small>{systemLabel[s]}</small>
            <strong>
              {curve.systems[s].right}/{curve.systems[s].total}
            </strong>
            <small>
              95% CI {curve.systems[s].ci95?.[0]}–{curve.systems[s].ci95?.[1]}%
            </small>
            <small>
              {curve.systems[s].correct} correct ·{" "}
              {curve.systems[s].abstained_correctly} right escalations ·{" "}
              {curve.systems[s].confident_wrong} confidently wrong
            </small>
          </div>
        ))}
      </div>
      <CurveChart curve={curve} />
      <table>
        <thead>
          <tr>
            <th>System</th>
            <th>Incidents 1 → 20 (green right, amber missed, red confidently wrong)</th>
          </tr>
        </thead>
        <tbody>
          {systems.map((s) => (
            <tr key={s}>
              <td>{systemLabel[s]}</td>
              <td>
                <div className="dots">
                  {curve.steps.map((step) => (
                    <i
                      key={step.step}
                      className={step[s].outcome}
                      title={`#${step.step} ${step.alert} (${step.seen_before ? "repeat" : "first sighting"}): ${outcomeText[step[s].outcome]}${step[s].top ? " · " + step[s].top : ""}`}
                    />
                  ))}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <small>{curve.note}</small>
    </div>
  );
}

function SetReport({ report }: { report: Evaluation }) {
  const total = report.cases.length;
  if (!report.systems) return null;
  return (
          <>
            {report.label && (
              <p className="runLabel" data-testid="run-label">
                <b>{report.label}</b>
              </p>
            )}
            <p className="framing" data-testid="framing">
              Memory surfaces the right past incident; it confirms only when
              today's logs prove it, otherwise it escalates with the confirming
              check.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Metric ({total} cases)</th>
                  {systems.map((s) => (
                    <th key={s} className={s === "hindsight" ? "sysMem" : ""}>{systemLabel[s]}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {metrics.map(([key, label, better]) => (
                  <tr key={key}>
                    <td>
                      {label}
                      <small>{better} is better</small>
                    </td>
                    {systems.map((s) => (
                      <td
                        key={s}
                        className={
                          (s === "hindsight" ? "sysMem " : "") +
                          (key === "confident_wrong" && (report.systems![s][key]?.passed ?? 0) > 0 ? "bad" : "")
                        }
                      >
                        {report.systems![s][key as "top_cause"]
                          ? cell(report.systems![s][key as "top_cause"])
                          : "n/a"}
                      </td>
                    ))}
                  </tr>
                ))}
                {buckets.map(([key, label]) => (
                  <tr key={key} data-testid="outcome-row">
                    <td>
                      Outcome: {label}
                      <small>one bucket per case</small>
                    </td>
                    {systems.map((s) => {
                      const o = report.systems![s].outcomes;
                      return (
                        <td
                          key={s}
                          className={
                            (s === "hindsight" ? "sysMem " : "") +
                            (key === "confident_wrong" && o && o[key] > 0 ? "bad" : "")
                          }
                        >
                          {o ? `${o[key]} / ${o.total}` : "n/a"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
                <tr>
                  <td>Latency p50 / p95</td>
                  {systems.map((s) => (
                    <td key={s}>
                      {report.systems![s].latency_ms.p50} /{" "}
                      {report.systems![s].latency_ms.p95} ms
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
            {report.denominators && Object.keys(report.denominators).length > 0 && (
              <div className="denominators" data-testid="denominators">
                <h4>Why the denominators differ</h4>
                <ul>
                  {metrics.map(([key, label]) => (
                    <li key={key}>
                      <strong>{label}:</strong> {report.denominators![key] ?? "n/a"}
                    </li>
                  ))}
                  <li>
                    <strong>Outcome breakdown:</strong> {report.denominators!.outcomes ?? "n/a"}
                  </li>
                </ul>
              </div>
            )}
            <h4>Case breakdown</h4>
            <table>
              <thead>
                <tr>
                  <th>Case</th>
                  {systems.map((s) => (
                    <th key={s}>{systemLabel[s]}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {report.cases.map((row, i) => (
                  <tr key={i}>
                    <td>
                      {row.alert}
                      <small>
                        {row.kind} · expected {row.expected || "escalate"}
                      </small>
                    </td>
                    {systems.map((s) => {
                      const m = row[s];
                      return (
                        <td key={s}>
                          {m && (
                            <>
                              <span className={"outcome " + m.outcome}>
                                {outcomeText[m.outcome]}
                              </span>
                              <small>{m.top || "No diagnosis"}</small>
                              <small className={"origin " + m.engine}>
                                {originLabel(m)}
                              </small>
                              {m.evidence.length > 0 && (
                                <small>{m.evidence.join(", ")}</small>
                              )}
                            </>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </>
          );
}

export function Scoreboard() {
  const [report, setReport] = useState<Evaluation>();
  const [heldout, setHeldout] = useState<Evaluation>();
  const [heldBusy, setHeldBusy] = useState(false);
  const [v3, setV3] = useState<Evaluation>();
  const [v3Busy, setV3Busy] = useState(false);
  const [v2, setV2] = useState<Evaluation>();
  const [v2Busy, setV2Busy] = useState(false);
  const [curve, setCurve] = useState<LearningCurveReport>();
  const [busy, setBusy] = useState(false);
  const [curveBusy, setCurveBusy] = useState(false);
  const [error, setError] = useState("");
  async function run() {
    setBusy(true);
    setError("");
    setReport(undefined);
    try {
      setReport(await api<Evaluation>("evaluation"));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  async function runHeldout() {
    setHeldBusy(true);
    setError("");
    try {
      setHeldout(await api<Evaluation>("evaluation?set=heldout"));
    } catch (e) {
      setError(String(e));
    } finally {
      setHeldBusy(false);
    }
  }
  async function runV3() {
    setV3Busy(true);
    setError("");
    try {
      setV3(await api<Evaluation>("evaluation?set=heldout_v3"));
    } catch (e) {
      setError(String(e));
    } finally {
      setV3Busy(false);
    }
  }
  async function runV2() {
    setV2Busy(true);
    setError("");
    try {
      setV2(await api<Evaluation>("evaluation?set=lookalikes_v2"));
    } catch (e) {
      setError(String(e));
    } finally {
      setV2Busy(false);
    }
  }
  async function runCurve() {
    setCurveBusy(true);
    setError("");
    try {
      setCurve(await api<LearningCurveReport>("evaluation/learning-curve"));
    } catch (e) {
      setError(String(e));
    } finally {
      setCurveBusy(false);
    }
  }
  return (
    <>
      <div className="bar">
        <h1>Evaluation</h1>
        <div className="streamActions">
          <button onClick={() => void runCurve()} disabled={curveBusy}>
            <TrendingUp size={15} />
            {curveBusy ? "Running 20…" : "Run 20-incident curve"}
          </button>
          <button onClick={() => void runV3()} disabled={v3Busy}>
            <Play size={15} />
            {v3Busy ? "Evaluating…" : "Run freshest set (v3)"}
          </button>
          <button onClick={() => void runV2()} disabled={v2Busy}>
            <Play size={15} />
            {v2Busy ? "Evaluating…" : "Run look-alike v2"}
          </button>
          <button onClick={() => void runHeldout()} disabled={heldBusy}>
            <Play size={15} />
            {heldBusy ? "Evaluating…" : "Run held-out set"}
          </button>
          <button className="primary" onClick={run} disabled={busy}>
            <Play size={15} />
            {busy ? "Evaluating…" : "Run evaluation"}
          </button>
        </div>
      </div>
      {(error || report?.error || v3?.error || heldout?.error || v2?.error || curve?.error) && (
        <p className="warning">
          {error || report?.error || v3?.error || heldout?.error || v2?.error || curve?.error}
        </p>
      )}

      <section className="panel block" data-testid="v3-section">
        <h3>Freshest test set: written before the last round of changes, never tuned on</h3>
        <p>
          15 cases: 8 reworded repeats, 4 look-alikes with a different root
          cause and 3 novel incidents (right answer for those 7: escalate).
          Committed before the last round of accuracy changes; those changes
          gave identical results on it and were not merged.{" "}
          <b>
            The intervals are wide (n=8 reworded repeats). The one Hindsight
            confidently-wrong case is a known limitation: "0 connections held"
            was matched to the cause signature by word overlap.
          </b>
        </p>
        {v3 && <SetReport report={v3} />}
        {!v3 && <small>Run the freshest set (v3).</small>}
      </section>

      <section className="panel block">
        <h3>Main set: three systems, one variable</h3>
        <p>
          Every run creates a fresh Hindsight bank, loads the same approved
          incidents, and deletes the bank afterwards. All three systems share
          the policy and the safety rules. Runs here are rules-only to save
          the Groq daily quota; Groq runs are in docs/EVALUATION.md. Only the retriever
          differs: none, BM25 keyword search, or Hindsight semantic recall.
          Cases cover repeats, paraphrases, cascades, decoys, conflicting
          history, novel incidents and a prompt injection.{" "}
          <b>
            The similarity thresholds were tuned on this set, so it flatters
            Hindsight. The held-out set below is the unbiased number.
          </b>
        </p>
        {report && <SetReport report={report} />}
        {!report && <small>Run the evaluation to compare the three systems.</small>}
      </section>

      <section className="panel block">
        <h3>Held-out set (never used for tuning)</h3>
        <p>
          Reworded repeats with new wording, timestamps, IDs and log order,
          plus look-alike alerts with a different root cause (the right
          answer is to escalate). Written and committed before its first run.
          With samples this small, a difference of one or two cases is not
          significant: compare the intervals.
        </p>
        {heldout && <SetReport report={heldout} />}
        {!heldout && <small>Run the held-out set.</small>}
      </section>

      <section className="panel block">
        <h3>Look-alike set v2: the test of the cause-signature fix</h3>
        <p>
          8 alerts with the same symptoms as a past incident but a different
          root cause (right answer: escalate), 3 of them deliberately mention
          the old cause's component, plus 4 true repeats as controls. Written
          and committed before the fix existed. Memory answers with confidence
          only when the matched incident's cause signature is in the logs.
        </p>
        {v2 && <SetReport report={v2} />}
        {!v2 && <small>Run the look-alike set.</small>}
      </section>

      <section className="panel block">
        <h3>20 incidents in order, from an empty bank</h3>
        <small>
          Each system answers before the approved outcome is stored. On a
          first sighting the right answer is to escalate; on a repeat (often
          reworded) it is the approved cause.
        </small>
        {curve && !curve.error ? (
          <Curve curve={curve} />
        ) : (
          <small>
            Click <b>Run 20-incident curve</b>.
          </small>
        )}
      </section>
    </>
  );
}
