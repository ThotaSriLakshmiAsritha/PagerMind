import { useEffect, useRef, useState } from "react";
import { X, ShieldCheck } from "lucide-react";
import { api, type AlertInput } from "./api";

export function Review({
  input,
  close,
  done,
  draft,
}: {
  input: AlertInput;
  close: () => void;
  done: (id: string) => void;
  draft?: { root_cause: string; failed_fix: string; resolution: string };
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [approved, setApproved] = useState(false);
  const [signature, setSignature] = useState("");
  const [sigTouched, setSigTouched] = useState(false);
  async function suggest(root_cause: string) {
    if (sigTouched || root_cause.trim().length < 3) return;
    try {
      const s = await api<{ cause_signature: string[] }>("signature/suggest", {
        root_cause,
        logs: input.logs,
      });
      setSignature(s.cause_signature.join("\n"));
    } catch {
      /* the reviewer can still type one */
    }
  }
  useEffect(() => {
    dialog.current?.showModal();
    if (draft?.root_cause) suggest(draft.root_cause);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <dialog
      ref={dialog}
      onCancel={(e) => (busy ? e.preventDefault() : close())}
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const fields = Object.fromEntries(new FormData(e.currentTarget));
          setBusy(true);
          try {
            const result = await api<{ incident_id: string }>("resolutions", {
              ...input,
              ...fields,
              failed_fix: fields.failed_fix || null,
              cause_key: fields.cause_key || null,
              supersedes: fields.supersedes || null,
              cause_signature: signature
                .split("\n")
                .map((l) => l.trim())
                .filter(Boolean),
              approved,
            });
            done(result.incident_id);
          } catch (e) {
            setError(String(e));
            setBusy(false);
          }
        }}
      >
        <div className="bar">
          <h2>Record resolution</h2>
          <button
            type="button"
            disabled={busy}
            aria-label="Close"
            onClick={close}
          >
            <X size={18} />
          </button>
        </div>
        <p>{input.alert}</p>
        {draft && (
          <small>
            Sample findings for this simulation. Review or edit before
            approving.
          </small>
        )}
        <label>
          Confirmed fictional cause
          <input
            name="root_cause"
            defaultValue={draft?.root_cause}
            required
            minLength={3}
            maxLength={140}
            onBlur={(e) => suggest(e.currentTarget.value)}
          />
        </label>
        <label>
          Cause signatures (log patterns that would confirm this cause, one per line; any one confirms)
          <textarea
            aria-label="Cause signature"
            value={signature}
            rows={2}
            placeholder="e.g. settlement lease"
            onChange={(e) => {
              setSigTouched(true);
              setSignature(e.target.value);
            }}
          />
          <small>
            Next time, memory answers with confidence only if every word of a
            pattern appears in one log line. Leave empty and it will never
            confirm.
          </small>
        </label>
        <label>
          Cause key (optional, groups reworded causes)
          <input
            name="cause_key"
            placeholder="e.g. settlement_idle_connections"
            pattern="[a-z0-9_]{3,60}"
            maxLength={60}
          />
        </label>
        <label>
          Supersedes (optional, retires an older record)
          <input
            name="supersedes"
            placeholder="INC-…"
            pattern="INC-[A-Z0-9]{3,12}"
            maxLength={16}
          />
        </label>
        <label>
          Failed attempt (optional)
          <input
            name="failed_fix"
            defaultValue={draft?.failed_fix}
            minLength={4}
            maxLength={500}
          />
        </label>
        <label>
          What resolved the incident?
          <textarea
            name="resolution"
            defaultValue={draft?.resolution}
            required
            minLength={4}
            maxLength={500}
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={approved}
            onChange={(e) => setApproved(e.target.checked)}
            required
          />
          I reviewed and approve this fictional outcome for simulation only.
        </label>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy || !approved}>
          <ShieldCheck size={17} />
          {busy ? "Saving…" : "Approve and save to Hindsight"}
        </button>
        <small>No remediation will run.</small>
      </form>
    </dialog>
  );
}
