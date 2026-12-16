import { useEffect, useState } from "react";
import { GitCompareArrows, TriangleAlert } from "lucide-react";
import { api, tierLabel, type MemoryDiff, type Result } from "./api";

/** What a newly approved incident changed. Computed server-side (/api/memory/diff). */
export function MemoryDiffPanel({ before, after }: { before: Result; after: Result }) {
  const [diff, setDiff] = useState<MemoryDiff>();
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    api<MemoryDiff>("memory/diff", { before, after })
      .then((d) => live && setDiff(d))
      .catch((e) => live && setError(String(e)));
    return () => {
      live = false;
    };
  }, [before, after]);
  if (error) return <p className="warning">{error}</p>;
  if (!diff) return null;
  return (
    <section className="panel memoryDiff" aria-label="Memory diff">
      <h3>
        <GitCompareArrows size={17} /> Memory diff
      </h3>
      <p>{diff.explanation}</p>
      <div className="diffGrid">
        <div>
          <small>Before approval</small>
          <b>{diff.previous_top || "No diagnosis"}</b>
          <span className={"tier " + diff.previous_tier}>
            {tierLabel[diff.previous_tier]}
          </span>
        </div>
        <div>
          <small>After approval</small>
          <b>{diff.new_top || "No diagnosis"}</b>
          <span className={"tier " + diff.new_tier}>{tierLabel[diff.new_tier]}</span>
        </div>
      </div>
      {diff.new_evidence.map((r) => (
        <div className="diffIncident" key={r.incident_id}>
          <code>{r.incident_id}</code> {r.root_cause}
          <small>
            {r.similarity != null ? `similarity ${r.similarity.toFixed(2)} · ` : ""}
            {r.reviewed ? "human-reviewed" : "seed incident"}
          </small>
          {r.failed_fix && (
            <small className="failedFix">
              <TriangleAlert size={13} /> Failed before: {r.failed_fix}
            </small>
          )}
        </div>
      ))}
    </section>
  );
}
