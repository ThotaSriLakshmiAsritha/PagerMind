import { useEffect, useRef, useState } from "react";
import { Radio, Sparkles, Square, Play, Zap } from "lucide-react";
import { api, type AlertInput, type StreamAlert } from "./api";

export function AlertStream({
  busy,
  onSelect,
}: {
  busy: boolean;
  onSelect: (input: AlertInput) => void;
}) {
  const [events, setEvents] = useState<StreamAlert[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState("");
  const sourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!streaming) {
      sourceRef.current?.close();
      sourceRef.current = null;
      return;
    }
    const es = new EventSource("/api/stream/alerts?interval=4&count=25");
    sourceRef.current = es;
    es.addEventListener("alert", (evt) => {
      try {
        const parsed = JSON.parse((evt as MessageEvent).data) as StreamAlert;
        setEvents((prev) => [parsed, ...prev].slice(0, 6));
        setError("");
      } catch {
        setError("Failed to parse streamed alert.");
      }
    });
    es.onerror = () => {
      setStreaming(false);
    };
    return () => {
      es.close();
      sourceRef.current = null;
    };
  }, [streaming]);

  async function emit(novel: boolean) {
    setError("");
    try {
      const next = await api<StreamAlert>(
        `stream/emit?novel=${novel ? "true" : "false"}`,
        {},
      );
      setEvents((prev) => [next, ...prev].slice(0, 6));
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <section className="panel streamPanel" aria-label="Live alert stream">
      <div className="bar">
        <div>
          <h3>
            <Radio size={16} /> Live alert stream
          </h3>
          <small>
            Simulate incoming payment-service alerts. Novel alerts escalate on
            first arrival, then recall after post-mortem approval.
          </small>
        </div>
        <div className="streamActions">
          <button disabled={busy} onClick={() => void emit(false)}>
            <Zap size={14} />
            Fire alert
          </button>
          <button disabled={busy} onClick={() => void emit(true)}>
            <Sparkles size={14} />
            Fire novel alert
          </button>
          <button
            className={streaming ? "primary" : ""}
            disabled={busy}
            onClick={() => setStreaming((v) => !v)}
          >
            {streaming ? <Square size={14} /> : <Play size={14} />}
            {streaming ? "Stop stream" : "Auto-stream"}
          </button>
        </div>
      </div>
      {error && <p className="warning">{error}</p>}
      {events.length > 0 && (
        <div className="streamList">
          {events.map((evt) => (
            <div key={evt.stream_id} className="streamItem">
              <div className="streamMeta">
                <span
                  className={
                    "severity " +
                    (evt.severity === "SEV-1"
                      ? "s0"
                      : evt.severity === "SEV-2"
                        ? "s1"
                        : "s3")
                  }
                >
                  {evt.severity}
                </span>
                {evt.novel && <span className="pill amber">Novel pattern</span>}
                <code>{evt.stream_id}</code>
                <strong>{evt.alert}</strong>
              </div>
              <button
                disabled={busy}
                onClick={() => onSelect({ alert: evt.alert, logs: evt.logs })}
              >
                Investigate
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
