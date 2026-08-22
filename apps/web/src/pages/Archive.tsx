import { api, type Overview, type Stories } from "@continuity/api";
import { scheduleCardDate } from "@continuity/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

const CHAPTER_NAMES: Record<string, string> = {
  life_map: "The Life Map",
  turning_points: "Turning Points",
  people_places: "People & Places",
  messages_forward: "Messages Forward",
};

export default function Archive() {
  const qc = useQueryClient();
  const overview = useQuery({ queryKey: ["overview"], queryFn: api.overview });
  const stories = useQuery({ queryKey: ["stories"], queryFn: api.stories,
                             enabled: !!overview.data });
  const memorial = overview.data?.family_status === "memorial";

  useEffect(() => {
    document.body.classList.toggle("memorial", !!memorial);
    return () => document.body.classList.remove("memorial");
  }, [memorial]);

  if (overview.isLoading) return <div className="wrap"><p style={{ padding: 60 }}>Opening the archive…</p></div>;
  if (overview.isError) {
    return (
      <div className="wrap" style={{ padding: "60px 0" }}>
        <h1>Sign in to your family's archive</h1>
        <RequestLink />
      </div>
    );
  }
  const data = overview.data!;
  const storyteller = data.people.find((p) => p.role === "storyteller");
  const name = storyteller?.preferred_name || storyteller?.display_name || "";

  return (
    <div className="wrap" style={{ paddingBottom: 40 }}>
      <header style={{ padding: "28px 0" }}>
        <span style={{ fontVariant: "small-caps", letterSpacing: "0.18em" }}
              className="soft">Continuity · {data.family_name}</span>
      </header>

      {memorial && (
        <div className="memorial-name">
          <h1>{storyteller?.display_name}</h1>
          <p className="dates">in memoriam</p>
          <p className="soft emotional" style={{ margin: "16px auto 0" }}>
            This archive is complete, kept, and yours. Nothing here expires.
          </p>
        </div>
      )}

      {!storyteller && <IntakeNudge />}
      {storyteller && !memorial && <NextCall data={data} name={name} />}

      <StoriesList stories={stories.data} name={name} />

      {!memorial && data.order_status && <HandoffBlock data={data} qc={qc} />}

      <FamilyTools memorial={!!memorial} name={name} />

      <footer className="vow">
        <span>This archive belongs to the {data.family_name}. </span>
        <ExportButton />
        <DeleteControls />
      </footer>
    </div>
  );
}

function RequestLink() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  if (sent) return <p className="notice">If that address belongs to a family archive, a sign-in link is on its way. It's good for thirty minutes.</p>;
  return (
    <form onSubmit={(e) => { e.preventDefault(); api.requestLink(email).then(() => setSent(true)); }}
          style={{ maxWidth: 420, marginTop: 20 }}>
      <label htmlFor="em">Your email</label>
      <input id="em" type="email" value={email} required
             onChange={(e) => setEmail(e.target.value)} />
      <button style={{ marginTop: 16 }}>Email me a sign-in link</button>
    </form>
  );
}

function IntakeNudge() {
  return (
    <div className="card emotional" style={{ margin: "24px auto" }}>
      <h3>One step before the first conversation</h3>
      <p className="soft">Tell us about your parent — check your email for the
      welcome link, or sign in again to pick up where you left off.</p>
    </div>
  );
}

function NextCall({ data, name }: { data: Overview; name: string }) {
  const next = data.interviews.find((i) =>
    ["scheduled", "reminded"].includes(i.state));
  if (!next?.scheduled_for || !next.timezone) return null;
  return (
    <div className="schedule-card">
      <p className="who">The next conversation · session {next.n}</p>
      <p className="when">{name} &amp; the interviewer</p>
      <p className="when">{scheduleCardDate(next.scheduled_for, next.timezone)}</p>
      <p className="soft small" style={{ marginTop: 10 }}>
        their time · an ordinary phone call · nothing to prepare
      </p>
    </div>
  );
}

function HandoffBlock({ data, qc }: { data: Overview; qc: ReturnType<typeof useQueryClient> }) {
  const first = data.interviews.find((i) => i.n === 1);
  const draft = useQuery({ queryKey: ["handoff"], queryFn: api.handoffDraft,
                           enabled: first?.state === "created" });
  const [when, setWhen] = useState({ date: "", time: "10:00" });
  const [err, setErr] = useState("");
  const invalidate = () => qc.invalidateQueries({ queryKey: ["overview"] });

  if (!first) return null;
  if (first.state === "created" && draft.data) {
    return (
      <section>
        <h2>First: the introduction</h2>
        <p className="soft emotional">The first call goes best when it comes
        from you. Send {draft.data.storyteller_name} this — your words, your
        thread — then tell us it's done.</p>
        <div className="card" style={{ margin: "18px 0", fontStyle: "italic" }}>
          {draft.data.sms}
        </div>
        <p className="soft small">{draft.data.coaching}</p>
        <div style={{ display: "flex", gap: 12, marginTop: 16 }}>
          <button className="quiet"
                  onClick={() => navigator.clipboard.writeText(draft.data.sms)}>
            Copy the note
          </button>
          <button onClick={() => api.handoffSent(first.id).then(invalidate)}>
            I've sent it
          </button>
        </div>
      </section>
    );
  }
  if (first.state === "handoff_sent") {
    return (
      <section>
        <h2>Did it land?</h2>
        <p className="soft emotional">Once your parent knows to expect the
        call, confirm here and we'll pick a time.</p>
        <button style={{ marginTop: 12 }}
                onClick={() => api.handoffConfirmed(first.id).then(invalidate)}>
          They're expecting us
        </button>
      </section>
    );
  }
  if (first.state === "handoff_confirmed") {
    return (
      <section>
        <h2>Pick the first time</h2>
        <p className="soft">In your parent's own timezone — mornings tend to be
        golden.</p>
        <form onSubmit={(e) => {
          e.preventDefault();
          setErr("");
          api.schedule(first.id, when.date, when.time)
            .then(invalidate)
            .catch((ex) => setErr(ex.message));
        }} style={{ maxWidth: 320 }}>
          <label>Date
            <input type="date" value={when.date} required
                   onChange={(e) => setWhen({ ...when, date: e.target.value })} />
          </label>
          <label>Time (their clock)
            <input type="time" value={when.time} required
                   onChange={(e) => setWhen({ ...when, time: e.target.value })} />
          </label>
          <button style={{ marginTop: 16 }}>Set the call</button>
          {err && <p className="error">{err}</p>}
        </form>
      </section>
    );
  }
  return null;
}

function StoriesList({ stories, name }: { stories?: Stories; name: string }) {
  if (!stories || stories.stories.length === 0) {
    return (
      <section>
        <h2>The stories</h2>
        <p className="soft emotional">
          {name ? `${name}'s stories will appear here after the first conversation.`
                : "Stories appear here after the first conversation."}
        </p>
      </section>
    );
  }
  const byChapter = new Map<string, typeof stories.stories>();
  for (const s of stories.stories) {
    byChapter.set(s.chapter, [...(byChapter.get(s.chapter) ?? []), s]);
  }
  return (
    <section>
      <h2>The stories</h2>
      {[...byChapter.entries()].map(([chapter, rows]) => (
        <div key={chapter}>
          <p className="chapter-label">{CHAPTER_NAMES[chapter] ?? chapter}</p>
          {rows.map((s) => (
            <div className="story-row" key={s.id}>
              <Link to={`/archive/story/${s.id}`}>{s.title}</Link>
              {s.summary && <p className="summary small">{s.summary}</p>}
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}

function FamilyTools({ memorial, name }: { memorial: boolean; name: string }) {
  const [share, setShare] = useState({ name: "", email: "", scope: "listen" });
  const [shared, setShared] = useState("");
  const audit = useQuery({ queryKey: ["audit"], queryFn: api.audit, retry: 0 });
  const declare = useMutation({ mutationFn: api.declareMemorial,
                                onSuccess: () => window.location.reload() });
  const [confirmMemorial, setConfirmMemorial] = useState(false);

  return (
    <section>
      <h2>Family</h2>
      <form onSubmit={(e) => {
        e.preventDefault();
        api.share(share.name, share.email, share.scope)
          .then(() => setShared(`${share.name} can now visit the archive.`));
      }} style={{ maxWidth: 460 }}>
        <label>Invite a family member</label>
        <input placeholder="Name" aria-label="Family member name" value={share.name} required
               onChange={(e) => setShare({ ...share, name: e.target.value })} />
        <input placeholder="Email" aria-label="Family member email" type="email" value={share.email} required
               style={{ marginTop: 8 }}
               onChange={(e) => setShare({ ...share, email: e.target.value })} />
        <select value={share.scope} aria-label="Access level" style={{ marginTop: 8 }}
                onChange={(e) => setShare({ ...share, scope: e.target.value })}>
          <option value="listen">Can listen to the stories</option>
          <option value="read">Can listen and read transcripts</option>
          <option value="full">Everything, including export</option>
        </select>
        <button className="quiet" style={{ marginTop: 12 }}>Invite</button>
        {shared && <p className="notice">{shared}</p>}
      </form>

      {audit.data && audit.data.length > 0 && (
        <div style={{ marginTop: 28 }}>
          <p className="chapter-label">Who has listened</p>
          {audit.data.filter((a) => a.action === "recording.listen").slice(0, 8)
            .map((a, i) => (
              <p key={i} className="soft small">
                {a.actor_type === "staff" ? "A Continuity reviewer" : "A family member"} listened ·{" "}
                {new Date(a.at).toLocaleDateString()}
              </p>
            ))}
          <p className="consent-badge" style={{ marginTop: 6 }}>
            Every listen is recorded here. That's the deal.
          </p>
        </div>
      )}

      {!memorial && (
        <div style={{ marginTop: 36 }}>
          <p className="chapter-label">If the time comes</p>
          {!confirmMemorial ? (
            <button className="quiet" onClick={() => setConfirmMemorial(true)}>
              {name ? `${name} has died` : "Our storyteller has died"}
            </button>
          ) : (
            <div className="card emotional">
              <p>We're sorry. When you're ready: this sets the archive to
              memorial — nothing is deleted, nothing expires, and nothing here
              will ever ask your family for money again. It simply becomes
              what it was always meant to be: {name ? `${name}'s` : "their"} own
              telling, kept.</p>
              <div style={{ display: "flex", gap: 12, marginTop: 16 }}>
                <button onClick={() => declare.mutate()}>Set to memorial</button>
                <button className="quiet" onClick={() => setConfirmMemorial(false)}>
                  Not now
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function ExportButton() {
  const [busy, setBusy] = useState(false);
  return (
    <a href="#export" onClick={async (e) => {
      e.preventDefault();
      setBusy(true);
      try {
        const blob = await api.exportArchive();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "continuity-archive.zip";
        a.click();
        URL.revokeObjectURL(url);
      } finally { setBusy(false); }
    }}>{busy ? "Packing everything…" : "Export everything"}</a>
  );
}

function DeleteControls() {
  const [confirming, setConfirming] = useState(false);
  const [typed, setTyped] = useState("");
  const [msg, setMsg] = useState("");
  if (msg) {
    return <span>
      {msg} <a href="#undo" onClick={(e) => { e.preventDefault();
        api.cancelDeletion().then(() => setMsg("")); }}>Undo</a>
    </span>;
  }
  if (!confirming) {
    return <a href="#delete" onClick={(e) => { e.preventDefault(); setConfirming(true); }}>
      Delete everything
    </a>;
  }
  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
      <span>This erases every recording, for everyone, in 7 days, forever.
      Type <b>erase</b> to continue:</span>
      <input style={{ width: 90 }} aria-label="Type erase to confirm" value={typed}
             onChange={(e) => setTyped(e.target.value)} />
      <button className="danger" disabled={typed !== "erase"}
              onClick={() => api.requestDeletion().then((r) => {
                setConfirming(false);
                setMsg(r.message);
              })}>
        Request deletion
      </button>
      <a href="#never" onClick={(e) => { e.preventDefault(); setConfirming(false); }}>never mind</a>
    </span>
  );
}
