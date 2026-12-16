import { useState } from "react";
import { Play } from "lucide-react";
import { api, originLabel, type Evaluation } from "./api";

const names = {
  correct: "Top cause",
  hit: "Evidence hit",
  routing: "Escalation decision",
};
export function Scoreboard() {
  const [report, setReport] = useState<Evaluation>();
  const [busy, setBusy] = useState(false);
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
  return (
    <>
      <div className="bar">
        <h1>Evaluation</h1>
        <button className="primary" onClick={run} disabled={busy}>
          <Play size={15} />
          {busy ? "Evaluating…" : "Run 8 cases"}
        </button>
      </div>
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
