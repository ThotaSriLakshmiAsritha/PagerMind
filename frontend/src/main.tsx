import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  BarChart3,
  ChevronDown,
  CircleCheck,
  CirclePlus,
  Copy,
  Database,
  CirclePlay,
  RotateCcw,
  X,
  GitCompareArrows,
  PencilLine,
  Radio,
  RefreshCw,
  ShieldCheck,
  Terminal,
  TriangleAlert,
} from "lucide-react";
import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./style.css";
import {
  api,
  type AlertInput,
  type Comparison,
  type Health,
  type PostMortemDraft,
  type Preset,
} from "./api";
import { Report } from "./Report";
import { MemoryDiffPanel } from "./MemoryDiff";

// One-click rewordings of seeded incidents (checked against live recall).
const REWORDINGS = [
  {
    label: "Reworded: DB pool (INC-097)",
    alert: "Card payments stuck behind nightly settlement",
    logs: "settlement batch keeps idle database connections open; checkout waits for a free connection",
  },
  {
    label: "Reworded: webhook lag (INC-081)",
    alert: "Merchant callbacks arriving late",
    logs: "callback events piling up, one consumer partition is not moving",
  },
];
import { AlertStream } from "./AlertStream";
import { MemoryKnowledge } from "./MemoryKnowledge";
import {
  ChangeSummary,
  DemoSteps,
  Timeline,
  demoResolution,
  newDemo,
  type Replay,
} from "./Learning";
import { Review } from "./Review";
import { Scoreboard } from "./Scoreboard";

const tabs = [
  ["Investigation", Radio],
  ["Memory bank", Database],
  ["Evaluation", BarChart3],
] as const;
function App() {
  const [page, setPage] = useState(0);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [selected, setSelected] = useState(0);
  const [custom, setCustom] = useState({ alert: "", logs: "" });
  const [health, setHealth] = useState<Health>();
  const [comparison, setComparison] = useState<Comparison>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState(false);
  const [replay, setReplay] = useState<Replay>();
  const [demo, setDemo] = useState<AlertInput>();
  const [knowledgeKey, setKnowledgeKey] = useState(0);
  const [draftNotice, setDraftNotice] = useState("");
  const refreshId = useRef(0);
  const [copied, setCopied] = useState(false);
  const preset = presets[selected];
  const input = demo || preset || custom;
  const needsReview = demo && comparison?.memory && !replay;
  const recalled =
    replay &&
    comparison?.memory?.evidence.some((r) => r.incident_id === replay.id);
  const step = recalled ? 3 : replay ? 2 : comparison?.memory ? 1 : 0;

  async function refresh() {
    const id = ++refreshId.current;
    try {
      const next = await api<Health>("health");
      if (id === refreshId.current) setHealth(next);
    } catch {
      if (id !== refreshId.current) return;
      setHealth({
        available: false,
        records: [],
        bank_id: "",
        error: "Check the PagerMind API on port 8000.",
      });
    }
  }
  async function compare({ alert, logs }: AlertInput) {
    setBusy(true);
    setError("");
    setComparison(undefined);
    try {
      const result = await api<Comparison>("analyze", { alert, logs });
      setComparison(result);
      // Reflect is slow and optional: fill it in after the cards render.
      if (result.memory?.evidence.length && !result.memory.escalation) {
        void api<{ reflect_summary: string | null; warning: string | null }>(
          "analyze/reflect",
          { alert, logs },
        )
          .then((r) =>
            setComparison((current) =>
              current === result && current.memory
                ? {
                    ...current,
                    memory: {
                      ...current.memory,
                      reflect_summary: r.reflect_summary,
                      warnings: r.warning
                        ? [...(current.memory.warnings ?? []), r.warning]
                        : current.memory.warnings,
                    },
                  }
                : current,
            ),
          )
          .catch(() => undefined);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    void refresh();
    api<Preset[]>("alerts")
      .then(setPresets)
      .catch((e) => setError(String(e)));
  }, []);
  function change(index: number) {
    setSelected(index);
    setDemo(undefined);
    setComparison(undefined);
    setReplay(undefined);
    setDraftNotice("");
    setError("");
    setCopied(false);
  }
  async function resolveAndDraft() {
    setError("");
    setDraftNotice("");
    try {
      const draft = await api<PostMortemDraft>("incidents/resolve", {
        alert: input.alert,
        logs: input.logs,
      });
      setKnowledgeKey((k) => k + 1);
      setDraftNotice(
        `Auto-generated post-mortem ${draft.draft_id} (${draft.generated_by}). Review it in Memory bank to retain.`,
      );
    } catch (e) {
      setError(String(e));
    }
  }
  function load({ alert, logs }: AlertInput) {
    change(-1);
    setCustom({ alert, logs });
    setPage(0);
    window.scrollTo(0, 0);
  }
  function startDemo() {
    change(0);
    setDemo(newDemo());
  }
  const cited = comparison?.memory?.evidence.map((r) => r.incident_id);
  const unavailable = health?.error || comparison?.error;
  return (
    <div className="shell">
      <header className="side">
        <div className="top">
          <div className="logo">
            <span>
              <Activity size={23} strokeWidth={2.6} />
            </span>
            PagerMind
          </div>
          <nav>
            {tabs.map(([label, Icon], i) => (
              <button
                key={label}
                aria-current={page === i ? "page" : undefined}
                onClick={() => {
                  setPage(i);
                  if (i === 1) void refresh();
                }}
              >
                <Icon size={16} />
                {label}
              </button>
            ))}
          </nav>
          <div className="status">
            <i className={health?.available ? "online" : ""} />
            Hindsight{" "}
            {health?.available ? "online" : health ? "offline" : "connecting"}
          </div>
        </div>
      </header>
      <main className="wrap">
        {page === 2 ? (
          <Scoreboard />
        ) : page === 1 ? (
          <>
            <div className="bar">
              <h1>Memory bank</h1>
              <button
                onClick={() => {
                  void refresh();
                  setKnowledgeKey((k) => k + 1);
                }}
              >
                <RefreshCw size={15} />
                Refresh
              </button>
            </div>
            <p>Hindsight · {health?.bank_id}</p>
            {health?.error && (
              <p role="alert" className="warning">
                {health.error}
              </p>
            )}
            <MemoryKnowledge
              refreshKey={knowledgeKey}
              onRetained={() => void refresh()}
            />
            <Timeline
              health={health}
              load={load}
              busy={busy}
              selectedIds={cited}
            />
          </>
        ) : (
          <>
            <div className="bar title">
              <div>
                <h1>{demo ? "Learning demo" : "Incident triage"}</h1>
                <p>
                  {demo
                    ? "Follow a new payment incident from escalation to recall."
                    : "Compare the same alert with and without incident memory."}
                </p>
              </div>
              <button
                className="demoButton"
                disabled={busy}
                onClick={demo ? () => change(0) : startDemo}
              >
                {demo ? (
                  <>
                    <X size={16} />
                    Exit demo
                  </>
                ) : (
                  <>
                    <CirclePlay size={17} />
                    Try learning demo
                  </>
                )}
              </button>
            </div>
            {demo && <DemoSteps step={step} />}
            <section className="panel composer">
              <div className="setup">
                {demo ? (
                  <>
                    <div className="bar">
                      <b>Fictional incident</b>
                      <button
                        className="text"
                        disabled={busy}
                        onClick={startDemo}
                      >
                        <RotateCcw size={14} />
                        New trace
                      </button>
                    </div>
                    <div className="demoTitle">{demo.alert}</div>
                  </>
                ) : (
                  <>
                    <div className="bar">
                      <label htmlFor="preset">Alert scenario</label>
                      <button
                        className="text"
                        disabled={busy}
                        onClick={() => change(preset ? -1 : 0)}
                      >
                        <PencilLine size={14} />
                        {preset ? "Custom alert" : "Use preset"}
                      </button>
                    </div>
                    {selected !== -1 ? (
                      <div className="select">
                        {preset && (
                          <span className={"severity s" + selected}>
                            {preset.severity}
                          </span>
                        )}
                        <select
                          id="preset"
                          value={selected}
                          disabled={busy}
                          onChange={(e) => change(Number(e.target.value))}
                        >
                          {presets.map((p, i) => (
                            <option key={p.alert} value={i}>
                              {p.alert}
                            </option>
                          ))}
                          <option value={-1}>Custom alert</option>
                        </select>
                        <ChevronDown size={16} />
                      </div>
                    ) : (
                      <input
                        id="preset"
                        placeholder="Fictional alert title"
                        value={custom.alert}
                        maxLength={140}
                        disabled={busy}
                        onChange={(e) => {
                          change(-1);
                          setCustom({ ...custom, alert: e.target.value });
                        }}
                      />
                    )}
                  </>
                )}
                <button
                  className="primary run"
                  disabled={
                    busy ||
                    input.alert.trim().length < 3 ||
                    input.logs.trim().length < 4
                  }
                  onClick={() => {
                    if (needsReview) {
                      setReview(true);
                      return;
                    }
                    void refresh();
                    void compare(input);
                  }}
                >
                  {needsReview ? (
                    <CirclePlus size={18} />
                  ) : replay ? (
                    <RotateCcw size={18} />
                  ) : (
                    <GitCompareArrows size={18} />
                  )}
                  {busy
                    ? "Analyzing…"
                    : needsReview
                      ? "Review resolution"
                      : replay
                        ? "Replay same alert"
                        : "Run comparison"}
                </button>
              </div>
              <div className="console">
                <div className="bar">
                  <span>
                    <Terminal size={15} />
                    Log excerpt <em>/</em> payment-service
                  </span>
                  <button
                    aria-label="Copy logs"
                    title="Copy logs"
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(input.logs);
                        setCopied(true);
                        setTimeout(() => setCopied(false), 1800);
                      } catch {
                        setError("Select the log text to copy it manually.");
                      }
                    }}
                  >
                    {copied ? <CircleCheck size={15} /> : <Copy size={15} />}
                  </button>
                </div>
                {selected === -1 ? (
                  <textarea
                    aria-label="Synthetic log excerpt"
                    disabled={busy}
                    maxLength={1500}
                    placeholder="Enter synthetic logs only"
                    value={custom.logs}
                    onChange={(e) => {
                      change(-1);
                      setCustom({ ...custom, logs: e.target.value });
                    }}
                  />
                ) : (
                  <pre>
                    {input.logs.split("\n").map((l, i) => (
                      <div key={i}>
                        <time>{l.slice(0, 8)}</time>{" "}
                        <b className={l.slice(9, 13)}>{l.slice(9, 14)}</b>
                        {l.slice(14)}
                      </div>
                    ))}
                  </pre>
                )}
              </div>
            </section>
            {!demo && (
              <section className="panel reword" aria-label="Try a reworded alert">
                <div>
                  <b>Try a reworded alert</b>
                  <small>
                    Describe a known incident in your own words. Memory should
                    still cite the past incident; keywords alone often fail.
                  </small>
                </div>
                <div className="streamActions">
                  {REWORDINGS.map((r) => (
                    <button
                      key={r.alert}
                      disabled={busy}
                      onClick={() => {
                        change(-1);
                        setCustom({ alert: r.alert, logs: r.logs });
                      }}
                    >
                      {r.label}
                    </button>
                  ))}
                  <button
                    disabled={busy}
                    onClick={() => {
                      change(-1);
                      setCustom({ alert: "", logs: "" });
                      setTimeout(
                        () => document.getElementById("preset")?.focus(),
                        0,
                      );
                    }}
                  >
                    <PencilLine size={14} />
                    Write my own
                  </button>
                </div>
              </section>
            )}
            {replay && !comparison?.memory && (
              <p className="notice" role="status">
                Saved {replay.id} to Hindsight.{" "}
                {busy
                  ? "Checking recall…"
                  : "Replay the alert to verify recall."}
              </p>
            )}
            {(error || unavailable) && (
              <p className="warning" role="alert">
                <TriangleAlert size={17} />
                {error || unavailable}
              </p>
            )}
            {demo && health?.available && !health.records.length && (
              <p className="warning">
                No records recalled. Preload with python -m backend.seed_memory.
              </p>
            )}
            {(comparison || busy) && (
              <>
                {comparison && (
                  <ChangeSummary comparison={comparison} replay={replay} />
                )}
                {replay && comparison?.memory && (
                  <MemoryDiffPanel before={replay.before} after={comparison.memory} />
                )}
                <div className="bar results">
                  <h2>Response comparison</h2>
                  {!demo && (
                    <div className="streamActions">
                      <button
                        disabled={!comparison?.memory}
                        onClick={() => void resolveAndDraft()}
                      >
                        <CircleCheck size={16} />
                        Resolve & auto post-mortem
                      </button>
                      <button
                        disabled={!comparison?.memory}
                        onClick={() => setReview(true)}
                      >
                        <CirclePlus size={16} />
                        Record resolution
                      </button>
                    </div>
                  )}
                </div>
                {draftNotice && (
                  <p className="notice" role="status">
                    {draftNotice}
                  </p>
                )}
                <div className="grid" aria-live="polite">
                  <Report result={comparison?.baseline} busy={busy} />
                  <Report
                    memory
                    result={comparison?.memory}
                    busy={busy}
                    error={comparison?.error}
                  />
                </div>
              </>
            )}
            {!demo && (
              <AlertStream
                busy={busy}
                onSelect={(next) => {
                  load(next);
                  void compare(next);
                }}
              />
            )}
            {!demo && (
              <Timeline
                health={health}
                selectedIds={cited}
                busy={busy}
                load={load}
                openBank={() => {
                  setPage(1);
                  void refresh();
                  window.scrollTo(0, 0);
                }}
              />
            )}
            <footer>
              <ShieldCheck size={16} />
              Simulation only · Groq receives synthetic inputs and matching
              records when enabled. No remediation runs.
            </footer>
            {review && (
              <Review
                draft={demo ? demoResolution : undefined}
                input={{ alert: input.alert, logs: input.logs }}
                close={() => setReview(false)}
                done={(id) => {
                  setReview(false);
                  if (comparison?.memory)
                    setReplay({ id, before: comparison.memory });
                  setComparison(undefined);
                  void refresh();
                }}
              />
            )}
          </>
        )}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
