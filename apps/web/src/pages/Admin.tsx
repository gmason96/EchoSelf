import { api } from "@continuity/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

/* Ops console (M7): scorecard front and center, QA queues, consent audit,
   refunds. Staff-only; deliberately utilitarian — the heirloom aesthetics
   belong to families, the operator gets density and truth. */

type Scorecard = {
  purchases: number; families_intaken: number; session1_completed: number;
  session1_completion_rate: number; families_reached_session2: number;
  gates: { g1_demand: boolean; g2_completion: boolean; g3_momentum: boolean };
};
type QaQueues = {
  transcripts: { id: string; family: string; status: string }[];
  artifacts: { id: string; family: string; kind: string; status: string }[];
  stories: { id: string; family: string; title: string; status: string }[];
  flagged_calls: { id: string; family: string; robot_suspicion: boolean;
                   quality_flag: string; disposition: string | null }[];
};
type ConsentRow = { call_id: string; family: string; kind: string;
                    words: string | null; at: string };

async function j<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, init);
  if (!r.ok) throw new Error(String(r.status));
  return r.json();
}

export default function Admin() {
  const [authed, setAuthed] = useState(false);
  return authed ? <Console /> : <Login onOk={() => setAuthed(true)} />;
}

function Login({ onOk }: { onOk: () => void }) {
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  return (
    <div className="wrap" style={{ maxWidth: 380, padding: "80px 0" }}>
      <h2>Operator console</h2>
      <form onSubmit={(e) => {
        e.preventDefault();
        api.staffLogin(email, pw).then(onOk).catch(() => setErr("No."));
      }}>
        <label>Email
          <input value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>Passphrase
          <input type="password" value={pw} onChange={(e) => setPw(e.target.value)} />
        </label>
        <button style={{ marginTop: 16 }}>Sign in</button>
        {err && <p className="error">{err}</p>}
      </form>
    </div>
  );
}

function Console() {
  const qc = useQueryClient();
  const scorecard = useQuery({ queryKey: ["scorecard"],
    queryFn: () => j<Scorecard>("/api/admin/scorecard") });
  const queues = useQuery({ queryKey: ["queues"],
    queryFn: () => j<QaQueues>("/api/admin/qa-queues") });
  const consent = useQuery({ queryKey: ["consent"],
    queryFn: () => j<ConsentRow[]>("/api/admin/consent-audit") });
  const act = (path: string, body?: unknown) =>
    j(path, { method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(body ?? {}) })
      .then(() => qc.invalidateQueries());

  const s = scorecard.data;
  return (
    <div className="wrap" style={{ paddingBottom: 60 }}>
      <header style={{ padding: "28px 0" }}>
        <span className="soft" style={{ fontVariant: "small-caps",
              letterSpacing: "0.18em" }}>Continuity · operations</span>
      </header>

      <section style={{ borderTop: "none", paddingTop: 0 }}>
        <h2>The number that decides everything</h2>
        {s && (
          <div style={{ display: "flex", gap: 32, flexWrap: "wrap" }}>
            <Stat label="Session-1 completion"
                  value={`${Math.round(s.session1_completion_rate * 100)}%`}
                  ok={s.gates.g2_completion} big />
            <Stat label="Paid families" value={String(s.purchases)}
                  ok={s.gates.g1_demand} />
            <Stat label="Reached session 2"
                  value={String(s.families_reached_session2)}
                  ok={s.gates.g3_momentum} />
            <Stat label="Intakes done" value={String(s.families_intaken)} ok />
          </div>
        )}
        <p className="soft small" style={{ marginTop: 10 }}>
          Yellow is red. 55% does not round up. (SCORECARD.md)
        </p>
      </section>

      <section>
        <h2>Needs a human</h2>
        {queues.data?.flagged_calls.map((c) => (
          <p key={c.id} className="small">
            ⚑ {c.family}: {c.robot_suspicion && "asked if we're a robot · "}
            {c.quality_flag !== "ok" && `${c.quality_flag} · `}
            {c.disposition}
          </p>
        ))}
        {queues.data && queues.data.flagged_calls.length === 0 &&
          <p className="soft">Nothing flagged.</p>}
      </section>

      <section>
        <h2>QA queues</h2>
        {queues.data?.transcripts.map((t) => (
          <Row key={t.id} label={`Transcript · ${t.family}`}>
            <button className="quiet" onClick={() =>
              act(`/api/admin/transcripts/${t.id}/qa`, { approve: true })}>
              Approve</button>
          </Row>
        ))}
        {queues.data?.stories.map((t) => (
          <Row key={t.id} label={`Story · ${t.family} · “${t.title}”`}>
            <button className="quiet" onClick={() =>
              act(`/api/admin/stories/${t.id}/publish`, { approve: true })}>
              Publish</button>
          </Row>
        ))}
        {queues.data?.artifacts.map((a) => (
          <Row key={a.id} label={`${a.kind} · ${a.family} · ${a.status}`}>
            {a.status === "qa_pending" && <>
              <button className="quiet" onClick={() =>
                act(`/api/admin/artifacts/${a.id}/qa`, { approve: true })}>
                Approve</button>
              <button className="danger" onClick={() =>
                act(`/api/admin/artifacts/${a.id}/qa`, { approve: false })}>
                Reject</button>
            </>}
            {a.status === "approved" &&
              <button className="quiet" onClick={() =>
                act(`/api/admin/artifacts/${a.id}/deliver`)}>Deliver</button>}
          </Row>
        ))}
      </section>

      <section>
        <h2>Consent ledger</h2>
        {consent.data?.slice(0, 20).map((c, i) => (
          <p key={i} className="small">
            <span className={c.kind === "granted" ? "consent-badge" : "soft"}>
              {c.kind}
            </span>{" "}
            · {c.family} · “{c.words ?? ""}” ·{" "}
            {new Date(c.at).toLocaleString()}
          </p>
        ))}
      </section>
    </div>
  );
}

function Stat({ label, value, ok, big }: { label: string; value: string;
                ok: boolean; big?: boolean }) {
  return (
    <div>
      <p style={{ fontSize: big ? "var(--fs-display)" : "var(--fs-h1)",
                  color: ok ? "var(--leaf)" : "var(--claret)" }}>{value}</p>
      <p className="soft small">{label}</p>
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="qa-row"
         style={{ display: "flex", gap: 12, alignItems: "center",
                  padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
      <span style={{ flex: 1 }} className="small">{label}</span>
      {children}
    </div>
  );
}
