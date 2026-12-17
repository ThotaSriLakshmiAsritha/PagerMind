import { useEffect, useState } from "react";
import {
  BrainCircuit,
  Check,
  PencilLine,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import {
  api,
  type MentalModelSummary,
  type MentalModelsResponse,
  type PostMortemDraft,
} from "./api";

const sourceLabel: Record<MentalModelSummary["source"], string> = {
  hindsight_reflect: "Hindsight reflect",
  groq_synthesis: "Groq synthesis",
  rules_consolidation: "Rules consolidation",
};

export function MemoryKnowledge({
  refreshKey,
  onRetained,
}: {
  refreshKey: number;
  onRetained: () => void;
}) {
  const [models, setModels] = useState<MentalModelSummary[]>([]);
  const [drafts, setDrafts] = useState<PostMortemDraft[]>([]);
  const [editing, setEditing] = useState<string | null>(null);
  const [edits, setEdits] = useState<{
    root_cause: string;
    failed_fix: string;
    resolution: string;
    cause_key: string;
    supersedes: string;
    cause_signature: string;
  }>({ root_cause: "", failed_fix: "", resolution: "", cause_key: "", supersedes: "", cause_signature: "" });
  const [busyId, setBusyId] = useState("");
  const [reflecting, setReflecting] = useState(false);
  const [error, setError] = useState("");

  async function loadAll() {
    setError("");
    try {
      const [mResp, qResp] = await Promise.all([
        api<MentalModelsResponse>("memory/models"),
        api<{ items: PostMortemDraft[] }>("memory/pending"),
      ]);
      setModels(mResp.models);
      setDrafts(qResp.items);
    } catch (e) {
      setError(String(e));
    }
  }

  useEffect(() => {
    void loadAll();
  }, [refreshKey]);

  async function reflectNow() {
    setReflecting(true);
    setError("");
    try {
      const resp = await api<{ models: MentalModelSummary[] }>(
        "memory/reflect",
        {},
      );
      setModels(resp.models);
    } catch (e) {
      setError(String(e));
    } finally {
      setReflecting(false);
    }
  }

  async function approveDraft(draft: PostMortemDraft) {
    setBusyId(draft.draft_id);
    setError("");
    try {
      const body =
        editing === draft.draft_id
          ? {
              root_cause: edits.root_cause,
              resolution: edits.resolution,
              failed_fix: edits.failed_fix || null,
              cause_key: edits.cause_key || null,
              supersedes: edits.supersedes || null,
              cause_signature: edits.cause_signature
                .split("\n")
                .map((l) => l.trim())
                .filter(Boolean),
            }
          : {};
      await api(`memory/${draft.draft_id}/approve`, body);
      setEditing(null);
      await loadAll();
      onRetained();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusyId("");
    }
  }

  async function rejectDraft(draftId: string) {
    setBusyId(draftId);
    setError("");
    try {
      await api(`memory/${draftId}/reject`, {});
      await loadAll();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusyId("");
    }
  }

  const pendingCount = drafts.filter((d) => d.status === "pending").length;

  return (
    <div className="knowledgeStack">
      <section className="panel block" aria-label="Service health mental models">
        <div className="bar">
          <div>
            <h2>
              <BrainCircuit size={18} /> Service Health Knowledge
            </h2>
            <small>
              Consolidated observations and mental models across payment-service
              incidents.
            </small>
          </div>
          <button onClick={() => void reflectNow()} disabled={reflecting}>
            <RefreshCw size={14} />
            {reflecting ? "Reflecting…" : "Refresh reflection"}
          </button>
        </div>
        {error && <p className="warning">{error}</p>}
        <div className="modelGrid">
          {models.map((m) => (
            <article key={m.model_id} className="modelCard">
              <div className="bar">
                <strong>{m.name}</strong>
                <span className="pill purple">
                  v{m.version} · {sourceLabel[m.source]}
                </span>
              </div>
              <p>{m.summary}</p>
              {m.fragile_components.length > 0 && (
                <div className="chipRow">
                  <small>Fragile components:</small>
                  {m.fragile_components.map((c) => (
                    <code key={c}>{c}</code>
                  ))}
                </div>
              )}
              {m.patterns.length > 0 && (
                <div className="patternList">
                  {m.patterns.slice(0, 4).map((p) => (
                    <div key={p.pattern} className="patternItem">
                      <div className="bar">
                        <span>
                          <b>{p.pattern}</b> ({p.frequency}×)
                        </span>
                        <small>{p.incident_ids.join(", ")}</small>
                      </div>
                      <small>Proven: {p.proven_fixes[0]}</small>
                      {p.failed_fixes.length > 0 && (
                        <small className="avoidLine">
                          <ShieldAlert size={13} /> Avoid: {p.failed_fixes[0]}
                        </small>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      </section>

      <section
        className="panel block"
        aria-label="Auto post-mortem review queue"
      >
        <div className="bar">
          <div>
            <h2>
              <Sparkles size={18} /> Auto Post-Mortem Review Queue{" "}
              <span>{pendingCount} pending</span>
            </h2>
            <small>
              Resolved incidents generate structured post-mortems automatically;
              curators approve or reject before Hindsight retention.
            </small>
          </div>
        </div>
        {drafts.length === 0 ? (
          <small>
            No post-mortem drafts queued yet. Resolve an investigation to
            auto-generate one.
          </small>
        ) : (
          <div className="queueList">
            {drafts.map((d) => {
              const isEditing = editing === d.draft_id;
              const isBusy = busyId === d.draft_id;
              return (
                <article key={d.draft_id} className="queueCard">
                  <div className="bar">
                    <div>
                      <code>{d.draft_id}</code> · <strong>{d.alert}</strong>
                    </div>
                    <span
                      className={
                        "pill " +
                        (d.status === "pending"
                          ? "amber"
                          : d.status === "rejected"
                            ? "neutral"
                            : "purple")
                      }
                    >
                      {d.status} · {d.generated_by}
                    </span>
                  </div>
                  <p>{d.summary}</p>
                  {isEditing ? (
                    <div className="editGrid">
                      <label>
                        Root cause
                        <input
                          value={edits.root_cause}
                          onChange={(e) =>
                            setEdits({ ...edits, root_cause: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Cause key (optional)
                        <input
                          placeholder="e.g. settlement_idle_connections"
                          value={edits.cause_key}
                          onChange={(e) =>
                            setEdits({ ...edits, cause_key: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Cause signatures (one log pattern per line; any one confirms)
                        <textarea
                          aria-label="Cause signature"
                          rows={2}
                          value={edits.cause_signature}
                          onChange={(e) =>
                            setEdits({ ...edits, cause_signature: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Supersedes (optional)
                        <input
                          placeholder="INC-…"
                          value={edits.supersedes}
                          onChange={(e) =>
                            setEdits({ ...edits, supersedes: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Failed fix (optional)
                        <input
                          value={edits.failed_fix}
                          onChange={(e) =>
                            setEdits({ ...edits, failed_fix: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Resolution
                        <textarea
                          value={edits.resolution}
                          onChange={(e) =>
                            setEdits({ ...edits, resolution: e.target.value })
                          }
                        />
                      </label>
                    </div>
                  ) : (
                    <div className="draftDetails">
                      <small>
                        <b>Root cause:</b> {d.root_cause}
                      </small>
                      {d.failed_fix && (
                        <small className="avoidLine">
                          <b>Failed attempt:</b> {d.failed_fix}
                        </small>
                      )}
                      <small>
                        <b>Resolution:</b> {d.resolution}
                      </small>
                      <small>
                        <b>Prevention:</b> {d.prevention_actions.join(" · ")}
                      </small>
                    </div>
                  )}
                  {d.retained_incident_id && (
                    <small>
                      Retained in Hindsight as{" "}
                      <code>{d.retained_incident_id}</code>
                    </small>
                  )}
                  {d.status === "pending" && (
                    <div className="queueActions">
                      <button
                        className="primary"
                        disabled={isBusy}
                        onClick={() => void approveDraft(d)}
                      >
                        <Check size={14} />
                        {isEditing
                          ? "Save edits & retain"
                          : "Approve & retain"}
                      </button>
                      <button
                        disabled={isBusy}
                        onClick={() => {
                          if (isEditing) {
                            setEditing(null);
                          } else {
                            setEditing(d.draft_id);
                            setEdits({
                              root_cause: d.root_cause,
                              failed_fix: d.failed_fix ?? "",
                              resolution: d.resolution,
                              cause_key: "",
                              supersedes: "",
                              cause_signature: (d.cause_signature ?? []).join("\n"),
                            });
                          }
                        }}
                      >
                        <PencilLine size={14} />
                        {isEditing ? "Cancel edit" : "Edit"}
                      </button>
                      <button
                        disabled={isBusy}
                        onClick={() => void rejectDraft(d.draft_id)}
                      >
                        <X size={14} />
                        Reject
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
