import { useState } from "react";
import { Play, TrendingDown } from "lucide-react";
import {
  api,
  originLabel,
  type Evaluation,
  type LearningCurveReport,
} from "./api";

const names = {
  correct: "Top cause",
  hit: "Evidence hit",
  routing: "Escalation decision",
};

function LearningCurveChart({ curve }: { curve: LearningCurveReport }) {
  const width = 680;
  const height = 210;
  const padX = 44;
  const padY = 20;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;
  const maxMttr = 36;

  const xFor = (step: number) =>
    padX + ((step - 1) / Math.max(1, curve.steps.length - 1)) * innerW;
  const yForMttr = (mttr: number) =>
    padY + innerH - (mttr / maxMttr) * innerH;
  const yForAcc = (acc: number) => padY + innerH - (acc / 100) * innerH;

  const line = (pts: [number, number][]) =>
    pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

  const baseMttrPath = line(
    curve.steps.map((s) => [xFor(s.step), yForMttr(s.baseline_mttr)]),
  );
  const memMttrPath = line(
    curve.steps.map((s) => [xFor(s.step), yForMttr(s.memory_mttr)]),
  );
  const memAccPath = line(
    curve.steps.map((s) => [xFor(s.step), yForAcc(s.memory_accuracy)]),
  );

  return (
    <div className="curveWrap">
      <div className="kpiRow">
        <div className="kpiCard">
          <small>Baseline avg MTTR</small>
          <strong>{curve.baseline_avg_mttr} min</strong>
        </div>
        <div className="kpiCard accentKpi">
          <small>With Hindsight avg MTTR</small>
          <strong>{curve.memory_avg_mttr} min</strong>
        </div>
        <div className="kpiCard accentKpi">
          <small>MTTR reduction</small>
          <strong>-{curve.mttr_reduction_pct}%</strong>
        </div>
        <div className="kpiCard">
          <small>Accuracy (20th incident)</small>
          <strong>
            {curve.baseline_final_accuracy}% → {curve.memory_final_accuracy}%
          </strong>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="curveSvg"
        role="img"
        aria-label="MTTR and diagnosis accuracy learning curve over 20 sequential incidents"
      >
        {[0, 12, 24, 36].map((tick) => {
          const y = yForMttr(tick);
          return (
            <g key={tick}>
              <line
                x1={padX}
                y1={y}
                x2={width - padX}
                y2={y}
                stroke="#e3e5ed"
                strokeDasharray="3 3"
              />
              <text x={8} y={y + 4} fontSize="10" fill="#636c80">
                {tick}m
              </text>
            </g>
          );
        })}
        <path
          d={baseMttrPath}
          fill="none"
          stroke="#9aa3b8"
          strokeWidth="2"
          strokeDasharray="5 4"
        />
        <path d={memMttrPath} fill="none" stroke="#6245db" strokeWidth="3" />
        <path
          d={memAccPath}
          fill="none"
          stroke="#15803d"
          strokeWidth="2"
          strokeDasharray="2 2"
        />
        {curve.steps.map((s) => (
          <g key={s.step}>
            <circle
              cx={xFor(s.step)}
              cy={yForMttr(s.memory_mttr)}
              r={s.recalled_count > 0 ? 4 : 3}
              fill={s.memory_correct ? "#6245db" : "#d97706"}
            >
              <title>
                {`#${s.step} ${s.alert}: Memory ${s.memory_mttr}m (Baseline ${s.baseline_mttr}m) · Accuracy ${s.memory_accuracy}%`}
              </title>
            </circle>
            {(s.step === 1 || s.step % 5 === 0) && (
              <text
                x={xFor(s.step)}
                y={height - 4}
                textAnchor="middle"
                fontSize="10"
                fill="#636c80"
              >
                #{s.step}
              </text>
            )}
          </g>
        ))}
      </svg>

      <div className="legendRow">
        <span>
          <i className="swatch mem" /> With Hindsight MTTR (min)
        </span>
        <span>
          <i className="swatch base" /> Baseline MTTR (min)
        </span>
        <span>
          <i className="swatch acc" /> Cumulative accuracy (%)
        </span>
      </div>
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
  return (
    <>
      <div className="bar">
        <h1>Evaluation</h1>
        <div className="streamActions">
          <button onClick={() => void runCurve()} disabled={curveBusy}>
            <TrendingDown size={15} />
            {curveBusy ? "Simulating 20…" : "Run 20-incident curve"}
          </button>
          <button className="primary" onClick={run} disabled={busy}>
            <Play size={15} />
            {busy ? "Evaluating…" : "Run 8 cases"}
          </button>
        </div>
      </div>

      <section className="panel block">
        <div className="bar">
          <div>
            <h3>20-Incident MTTR learning curve</h3>
            <small>
              Starts from an empty bank and retains each resolved incident
              sequentially to measure simulated MTTR and diagnosis accuracy
              compounding over time.
            </small>
          </div>
        </div>
        {curve ? (
          <LearningCurveChart curve={curve} />
        ) : (
          <small>
            Click <b>Run 20-incident curve</b> to simulate cold-start learning.
          </small>
        )}
      </section>

      <section className="panel block">
        <h3>Simulated results</h3>
        <p>
          Six repeat incidents and two ambiguous alerts. Top cause requires the
          exact historical label. The baseline has no access to incident
          records. With a key configured, this run sends eligible synthetic
          cases to Groq.
        </p>
        {(error || report?.error) && (
          <p className="warning">{error || report?.error}</p>
        )}
        {report && (
          <>
            <p>
              Scores include every available response.{" "}
              {(["baseline", "memory"] as const).map((side) => {
                const modes = report.cases
                  .map((row) => row[side]?.engine)
                  .filter(Boolean);
                const count = (engine: string) =>
                  modes.filter((value) => value === engine).length;
                return (
                  modes.length > 0 && (
                    <small key={side}>
                      <b>
                        {side === "baseline" ? "Baseline" : "With Hindsight"}
                      </b>{" "}
                      · {count("groq")} Groq · {count("fallback")} rules
                      fallback · {count("safety")} safety rules
                    </small>
                  )
                );
              })}
            </p>
            <table>
              <thead>
                <tr>
                  <th>Metric</th>
                  <th>Baseline</th>
                  <th>With Hindsight</th>
                </tr>
              </thead>
              <tbody>
                {(Object.keys(names) as (keyof typeof names)[]).map((k) => (
                  <tr key={k}>
                    <td>{names[k]}</td>
                    {[report.baseline, report.memory].map((mode, i) => (
                      <td key={i}>
                        {mode
                          ? mode[k].passed + " / " + mode[k].total
                          : "Unavailable"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <h4>Case breakdown</h4>
            <table>
              <thead>
                <tr>
                  <th>Alert</th>
                  <th>Baseline</th>
                  <th>With Hindsight</th>
                </tr>
              </thead>
              <tbody>
                {report.cases.map((row) => (
                  <tr key={row.alert}>
                    <td>
                      {row.alert}
                      <small>Expected · {row.expected || "Escalate"}</small>
                    </td>
                    {[row.baseline, row.memory].map((m, i) => (
                      <td key={i}>
                        {m ? m.top || "No diagnosis" : "—"}
                        {m && (
                          <small className={"origin " + m.engine}>
                            {originLabel(m)}
                          </small>
                        )}
                        <small>
                          {m && (m.escalated ? "Escalate " : "Review ")}
                          {m?.evidence.join(", ")}
                        </small>
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
        {!report && (
          <small>
            Run the cases to measure diagnosis, evidence and escalation.
          </small>
        )}
      </section>
    </>
  );
}
