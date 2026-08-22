import { api } from "@continuity/api";
import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

/* Post-purchase welcome. Trust sequence by design (ledger L-005):
   step 1 restates the promise; only step 2 asks for the parent's details. */
export default function Welcome() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const token = params.get("token");
  const [phase, setPhase] = useState<"redeeming" | "promise" | "form" | "bad">(
    token ? "redeeming" : "bad");
  const [err, setErr] = useState("");
  const [f, setF] = useState({
    name: "", preferred_name: "", phone: "", timezone: "America/New_York",
    hearing_notes: "", topics_avoid: "", wish_asked: "",
  });

  // Single-use links must be redeemed exactly once: StrictMode double-runs
  // effects in dev, and a duplicate POST would burn the token (ledger L-015).
  const redeemed = useRef(false);
  useEffect(() => {
    if (!token || redeemed.current) return;
    redeemed.current = true;
    api.redeem(token).then(() => setPhase("promise")).catch(() => setPhase("bad"));
  }, [token]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      await api.intake(f);
      nav("/archive");
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "That didn't save — try again?");
    }
  }
  const set = (k: keyof typeof f) =>
    (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setF({ ...f, [k]: e.target.value });

  if (phase === "redeeming") return <div className="wrap"><p style={{ padding: 60 }}>One moment…</p></div>;
  if (phase === "bad") {
    return (
      <div className="wrap" style={{ padding: "60px 0" }}>
        <h1>That link has expired.</h1>
        <p className="soft" style={{ marginTop: 12 }}>
          Links are good for thirty minutes, for your family's safety. Check
          your email for a fresh one, or write to us and we'll sort it out —
          nothing is lost.
        </p>
      </div>
    );
  }

  if (phase === "promise") {
    return (
      <div className="wrap emotional" style={{ padding: "60px 0" }}>
        <h1>Thank you for trusting us with this.</h1>
        <p style={{ marginTop: 20 }}>
          Before we ask you anything, here's what you can hold us to: we
          schedule within 48 hours, the first call happens within a week, and
          you can get every cent back any time before the second call.
        </p>
        <p style={{ marginTop: 12 }}>
          The recordings will belong to your family — exportable, deletable,
          never training data, never sold. Every promise on the page you bought
          from is enforced in the product, not the fine print.
        </p>
        <button style={{ marginTop: 28 }} onClick={() => setPhase("form")}>
          Now, tell us about your parent
        </button>
      </div>
    );
  }

  return (
    <div className="wrap" style={{ padding: "48px 0 80px", maxWidth: 620 }}>
      <h2>Tell us about your parent</h2>
      <p className="soft">So the first conversation lands the way it should.</p>
      <form onSubmit={submit}>
        <label>Their name <span className="hint">and what they like to be called</span>
          <input value={f.name} onChange={set("name")} required />
        </label>
        <input placeholder="Goes by… (optional)" value={f.preferred_name}
               onChange={set("preferred_name")} style={{ marginTop: 8 }} />
        <label>Their phone number
          <input value={f.phone} onChange={set("phone")} required />
        </label>
        <label>Their timezone
          <select value={f.timezone} onChange={set("timezone")}>
            {["America/New_York", "America/Chicago", "America/Denver",
              "America/Phoenix", "America/Los_Angeles", "America/Anchorage",
              "Pacific/Honolulu"].map((z) => <option key={z}>{z}</option>)}
          </select>
        </label>
        <label>Three things you wish you'd asked them
          <span className="hint"> — we'll make sure they get asked.</span>
          <textarea value={f.wish_asked} onChange={set("wish_asked")} required />
        </label>
        <label>Anything to steer around
          <span className="hint"> — losses, estrangements, topics to leave be. Respected completely.</span>
          <textarea value={f.topics_avoid} onChange={set("topics_avoid")} />
        </label>
        <label>Hearing, health, or phone notes
          <textarea value={f.hearing_notes} onChange={set("hearing_notes")} />
        </label>
        <button style={{ marginTop: 24 }}>Send — we take it from here</button>
        {err && <p className="error">{err}</p>}
      </form>
    </div>
  );
}
