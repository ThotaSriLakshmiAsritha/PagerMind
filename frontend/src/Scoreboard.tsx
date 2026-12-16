import { useState } from "react";
import { Play, TrendingUp } from "lucide-react";
import {
  api,
  originLabel,
  systemLabel,
  type Evaluation,
  type LearningCurveReport,
  type Ratio,
  type SystemName,
} from "./api";

const systems: SystemName[] = ["no_memory", "keyword_rag", "hindsight"];

const metrics: [string, string, string][] = [
  ["top_cause", "Exact cause on cases with a known answer", "higher"],
  ["recall_at_3", "Right past incident in the top 3", "higher"],
  ["family", "Right failure family", "higher"],
  ["escalation", "Right call on whether to escalate", "higher"],
  ["confident_wrong", "Confidently wrong (not escalated, wrong answer)", "lower"],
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

function Curve({ curve }: { curve: LearningCurveReport }) {
  return (
    <div className="curveWrap">
      <div className="kpiRow">
        {systems.map((s) => (
          <div className={"kpiCard " + (s === "hindsight" ? "accentKpi" : "")} key={s}>
            <small>{systemLabel[s]}</small>
            <strong>{curve.systems[s].final_accuracy}%</strong>
            <small>
              {curve.systems[s].correct} correct ·{" "}
              {curve.systems[s].abstained_correctly} right escalations ·{" "}
              {curve.systems[s].confident_wrong} confidently wrong
            </small>
          </div>
        ))}
      </div>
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

export function Scoreboard() {
  const [report, setReport] = useState<Evaluation>();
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
  const total = report ? report.cases.length : 0;
  return (
    <>
      <div className="bar">
        <h1>Evaluation</h1>
        <div className="streamActions">
          <button onClick={() => void runCurve()} disabled={curveBusy}>
            <TrendingUp size={15} />
            {curveBusy ? "Running 20…" : "Run 20-incident curve"}
          </button>
          <button className="primary" onClick={run} disabled={busy}>
            <Play size={15} />
            {busy ? "Evaluating…" : "Run evaluation"}
          </button>
        </div>
      </div>
      {(error || report?.error || curve?.error) && (
        <p className="warning">{error || report?.error || curve?.error}</p>
      )}

      <section className="panel block">
        <h3>Three systems, one variable</h3>
        <p>
          Every run creates a fresh Hindsight bank, loads the same approved
          incidents, and deletes the bank afterwards. All three systems share
          the policy, the Groq ranking and the safety rules. Only the retriever
          differs: none, BM25 keyword search, or Hindsight semantic recall.
          Cases cover repeats, paraphrases, cascades, decoys, conflicting
          history, novel incidents and a prompt injection.
        </p>
        {report?.systems && (
          <>
            <table>
              <thead>
                <tr>
                  <th>Metric ({total} cases)</th>
                  {systems.map((s) => (
                    <th key={s}>{systemLabel[s]}</th>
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
                      <td key={s}>
                        {cell(report.systems![s][key as "top_cause"])}
                      </td>
                    ))}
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
        )}
        {!report && <small>Run the evaluation to compare the three systems.</small>}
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
