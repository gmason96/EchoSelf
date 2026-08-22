import { api } from "@continuity/api";
import { useEffect, useState } from "react";

export default function Landing() {
  const [buying, setBuying] = useState(false);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => { api.funnel({ type: "page_view", path: "/" }); }, []);

  async function checkout(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    api.funnel({ type: "checkout_start", path: "/" });
    try {
      const { checkout_url } = await api.checkout(email, name);
      window.location.href = checkout_url;
    } catch {
      setErr("Something hiccuped on our side — nothing was charged. Try once more?");
    }
  }

  return (
    <div className="wrap">
      <header style={{ padding: "28px 0 0" }}>
        <span style={{ fontVariant: "small-caps", letterSpacing: "0.18em" }}
              className="soft">Continuity</span>
      </header>

      <div style={{ padding: "64px 0 40px" }}>
        <h1>While you still can.</h1>
        <p className="soft emotional"
           style={{ marginTop: 20, fontSize: "1.3125rem" }}>
          Four guided phone conversations with your mom or dad — recorded,
          transcribed, and kept in a private family archive, forever.
        </p>
        {!buying ? (
          <button style={{ marginTop: 32 }} onClick={() => setBuying(true)}>
            Give the interviews — $149
          </button>
        ) : (
          <form onSubmit={checkout} className="card"
                style={{ marginTop: 32, maxWidth: 420 }}>
            <label htmlFor="name">Your name</label>
            <input id="name" value={name} required
                   onChange={(e) => setName(e.target.value)} />
            <label htmlFor="email">Your email</label>
            <input id="email" type="email" value={email} required
                   onChange={(e) => setEmail(e.target.value)} />
            <button style={{ marginTop: 20 }}>Continue to payment</button>
            {err && <p className="error">{err}</p>}
          </form>
        )}
        <p className="soft small" style={{ marginTop: 14 }}>
          Scheduled within 48 hours · first call within 7 days · full refund
          any time before the second call
        </p>
      </div>

      <section>
        <h2>How it works</h2>
        {[
          ["You tell us about your parent",
           "After checkout, a short form: who they are, the stories you hope surface, the questions you've always wanted to ask, anything to leave alone."],
          ["You make the introduction",
           "We draft a short note for you to send your mom or dad, so our first call is expected and welcome — never a stranger calling out of the blue."],
          ["Four real conversations",
           "We call your parent on an ordinary phone — no apps, nothing to install. About forty-five minutes each: their early life, the turning points, the people and places that mattered, and the things they want the family to carry forward."],
          ["Your family keeps everything",
           "Every recording and a full transcript, in a private archive. Within a day of each call, a short highlight — a minute or two of their voice — that your whole family will actually listen to."],
        ].map(([t, d], i) => (
          <div className="step" key={t}>
            <b>{i + 1}</b>
            <div><h3>{t}</h3><p className="soft">{d}</p></div>
          </div>
        ))}
      </section>

      <section>
        <h2>Our promise, in plain English</h2>
        {["The recordings belong to your family. Not to us.",
          "Export everything, any time, as ordinary audio and text files — free, forever, whatever happens to your account.",
          "Delete everything, any time. Gone means gone, within seven days.",
          "Never used to train AI. Never sold. Never advertised against.",
          "Stored encrypted, and every listen is logged where your family can see it.",
        ].map((p) => (
          <p key={p} style={{ padding: "8px 0 8px 28px", position: "relative" }}>
            <span style={{ position: "absolute", left: 0, color: "var(--accent)" }}>—</span>
            {p}
          </p>
        ))}
        <p style={{ marginTop: 18 }}>
          <b>Refunds:</b> change your mind any time before the second call and
          we refund every cent, no questions asked. After that, any unused
          sessions are refunded in full on request.
        </p>
      </section>

      <section>
        <h2>Questions</h2>
        <details>
          <summary>My mom will say she has nothing interesting to tell.</summary>
          <p>Almost every one of them says that, and almost every one of them is
          wrong. We don't open with "tell me about your life" — we start small
          and concrete, and the first call is designed for someone who's nervous
          about the whole idea. She can stop at any time, and anything she'd
          rather not keep, we erase — from the recording and the transcript both.</p>
        </details>
        <details>
          <summary>Is this an AI thing?</summary>
          <p>We'll answer plainly, because your mother deserves the same answer:
          the interviewer is built by us and guided by a real person who reviews
          every conversation. If your parent asks "is this a robot?" on a call,
          they get the truth, and the option of a human interviewer instead.
          Your recordings are never used to train anything.</p>
        </details>
        <details>
          <summary>What if she says no to being recorded?</summary>
          <p>Then nothing is recorded — the system literally cannot store audio
          without her spoken yes, asked on every single call. If she'd rather
          not do it at all, you get a full refund.</p>
        </details>
        <details>
          <summary>My dad only has a landline / is hard of hearing.</summary>
          <p>It's just a phone call — any phone. We go at his pace. Tell us in
          the intake form and the interviewer plans for it.</p>
        </details>
      </section>

      <footer style={{ padding: "48px 0 64px" }} className="soft small">
        <p>We answer within a day, and we'd rather talk you out of it than sell
        you something your family isn't ready for.</p>
      </footer>
    </div>
  );
}
