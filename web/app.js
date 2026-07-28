/* EchoSelf web app — single-file SPA, no build step.
   Talks to the v1 API; includes the local browser "phone" simulator. */

"use strict";

const $ = (sel, el = document) => el.querySelector(sel);
const app = $("#app");
const overlay = $("#callOverlay");

let ME = null;
let CLOCK = { now_utc: null, offset_seconds: 0 };
let activeCallId = null;
let callPollTimer = null;
let voiceOn = true;

/* ------------------------------------------------ api helpers */

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    credentials: "same-origin",
    ...opts,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/v1/auth")) {
    ME = null; route("#/welcome"); throw new Error("Not signed in");
  }
  let data = null;
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) throw new Error((data && data.detail) || `Request failed (${res.status})`);
  return data;
}

function toast(msg, isErr = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isErr ? " err" : "");
  clearTimeout(t._h);
  t._h = setTimeout(() => t.classList.add("hidden"), 4200);
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function speak(text) {
  if (!voiceOn || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.rate = 1.04; u.pitch = 1.0;
  window.speechSynthesis.speak(u);
}

/* ------------------------------------------------ routing */

const routes = {
  "#/welcome": viewWelcome,
  "#/login": viewLogin,
  "#/signup": viewSignup,
  "#/dashboard": viewDashboard,
  "#/new": viewNewReminder,
  "#/reminders": viewReminders,
  "#/calls": viewCalls,
  "#/goals": viewGoals,
  "#/voice": viewVoice,
  "#/phone": viewPhone,
  "#/prefs": viewPrefs,
  "#/privacy": viewPrivacy,
  "#/terms": viewTerms,
  "#/consent": viewConsentInfo,
};

function route(hash) {
  if (hash) location.hash = hash;
  render();
}

async function render() {
  const hash = location.hash || "#/dashboard";
  const base = hash.split("/").slice(0, 2).join("/");
  if (hash.startsWith("#/reminder/")) return viewReminderDetail(hash.split("/")[2]);
  if (hash.startsWith("#/call/")) return viewCallDetail(hash.split("/")[2]);
  const view = routes[base] || routes[hash] || (ME ? viewDashboard : viewWelcome);
  await view();
}

window.addEventListener("hashchange", render);

/* ------------------------------------------------ chrome */

function shell(content, active) {
  const navItems = [
    ["#/dashboard", "⌂", "Home"], ["#/new", "＋", "New"], ["#/reminders", "☰", "Reminders"],
    ["#/calls", "✆", "Calls"], ["#/goals", "◎", "Goals"], ["#/voice", "♪", "Voice"],
    ["#/prefs", "⚙", "Settings"],
  ];
  return `
  <div class="shell">
    <div class="topbar">
      <div><div class="logo">Echo<span class="dot">Self</span></div>
      <div class="tagline">Your future self, calling at the right moment.</div></div>
      <div class="who">${ME ? esc(ME.name || ME.email) : ""}</div>
    </div>
    ${ME ? clockbarHtml() : ""}
    ${content}
    <div class="footerlinks">
      <a href="#/privacy">Privacy</a><a href="#/terms">Terms</a><a href="#/consent">Voice cloning</a>
      ${ME ? '<a href="#" id="logoutLink">Sign out</a>' : ""}
    </div>
  </div>
  <nav class="nav">${navItems.map(([h, i, l]) =>
    `<a href="${h}" class="${h === active ? "active" : ""}"><span class="ico">${i}</span>${l}</a>`
  ).join("")}</nav>`;
}

function mount(html, active) {
  app.innerHTML = shell(html, active);
  const lo = $("#logoutLink");
  if (lo) lo.onclick = async (e) => {
    e.preventDefault();
    await api("/v1/auth/logout", { method: "POST" });
    ME = null; route("#/welcome");
  };
  bindClockbar();
}

/* ------------------------------------------------ demo clock */

function fmtClock(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, {
    weekday: "short", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit",
  });
}

function clockbarHtml() {
  const offset = CLOCK.offset_seconds ? ` (+${Math.round(CLOCK.offset_seconds / 60)}m demo offset)` : "";
  return `<div class="clockbar">
    <span>Demo clock: <b id="clockNow">${fmtClock(CLOCK.now_utc)}</b>${offset}</span>
    <button class="btn ghost sm fixed" data-adv="60">+1m</button>
    <button class="btn ghost sm fixed" data-adv="600">+10m</button>
    <button class="btn ghost sm fixed" id="jumpNext">Jump to next call</button>
  </div>`;
}

function bindClockbar() {
  document.querySelectorAll("[data-adv]").forEach(b => b.onclick = async () => {
    await api("/v1/dev/clock/advance", { method: "POST", body: { seconds: +b.dataset.adv } });
    await refreshClock(); render();
  });
  const j = $("#jumpNext");
  if (j) j.onclick = async () => {
    const calls = await api("/v1/calls");
    const q = calls.filter(c => c.status === "QUEUED")
      .sort((a, b) => a.scheduled_for.localeCompare(b.scheduled_for))[0];
    if (!q) return toast("No calls are queued.");
    await refreshClock();
    const secs = Math.ceil((new Date(q.scheduled_for + "Z") - new Date(CLOCK.now_utc)) / 1000) + 2;
    if (secs <= 2) { toast("Next call is due now — waiting for the ring…"); return; }
    await api("/v1/dev/clock/advance", { method: "POST", body: { seconds: secs } });
    await refreshClock(); render();
    toast("Jumped to the next scheduled call.");
  };
}

async function refreshClock() {
  try { CLOCK = await api("/v1/dev/clock"); } catch { /* production mode */ }
}

/* ------------------------------------------------ auth views */

async function viewWelcome() {
  app.innerHTML = `
  <div class="shell">
    <div class="hero">
      <div class="logo" style="font-size:1.3rem">Echo<span class="dot">Self</span></div>
      <h1>Your future self,<br><span>calling at the right moment.</span></h1>
      <p>EchoSelf phones you before the things you said mattered — speaking in a clearly
      disclosed AI version of your own voice — and holds you to your word.</p>
      <div class="hero-quote"><div class="who">ECHOSELF · 2:55 PM</div>
        “Hey — this is your EchoSelf AI reminder. Your run starts in five minutes.
        Are you getting ready?”</div>
      <div class="hero-quote"><div class="who">YOU</div>
        “I'm still working. Give me ten minutes.”</div>
      <div class="hero-quote"><div class="who">ECHOSELF</div>
        “Okay. I'll call you again at 3:05. Ten minutes — not thirty.”</div>
      <div class="spacer"></div>
      <div class="row" style="max-width:360px;margin:0 auto">
        <a class="btn wide" href="#/signup">Create account</a>
        <a class="btn secondary wide" href="#/login">Sign in</a>
      </div>
    </div>
    <div class="footerlinks">
      <a href="#/privacy">Privacy</a><a href="#/terms">Terms</a><a href="#/consent">How voice cloning works</a>
    </div>
  </div>`;
}

async function viewSignup() {
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  app.innerHTML = `<div class="shell"><div class="topbar"><div class="logo">Echo<span class="dot">Self</span></div></div>
  <div class="card" style="max-width:430px;margin:30px auto">
    <h2>Create your account</h2>
    <label class="fl">Name</label><input id="name" autocomplete="name" placeholder="Farris">
    <label class="fl">Email</label><input id="email" type="email" autocomplete="email">
    <label class="fl">Password (10+ characters)</label><input id="pw" type="password" autocomplete="new-password">
    <label class="fl">Timezone</label><input id="tz" value="${esc(tz)}">
    <div class="spacer"></div>
    <button class="btn wide" id="go">Create account</button>
    <p class="small muted center" style="margin-top:10px">Already have one? <a href="#/login">Sign in</a></p>
  </div></div>`;
  $("#go").onclick = async () => {
    try {
      ME = await api("/v1/auth/register", { method: "POST", body: {
        name: $("#name").value.trim(), email: $("#email").value.trim(),
        password: $("#pw").value, timezone: $("#tz").value.trim() || "UTC",
      }});
      await refreshClock(); startCallPolling(); route("#/phone");
    } catch (e) { toast(e.message, true); }
  };
}

async function viewLogin() {
  app.innerHTML = `<div class="shell"><div class="topbar"><div class="logo">Echo<span class="dot">Self</span></div></div>
  <div class="card" style="max-width:430px;margin:30px auto">
    <h2>Sign in</h2>
    <label class="fl">Email</label><input id="email" type="email" autocomplete="email">
    <label class="fl">Password</label><input id="pw" type="password" autocomplete="current-password">
    <div class="spacer"></div>
    <button class="btn wide" id="go">Sign in</button>
    <p class="small muted center" style="margin-top:10px">New here? <a href="#/signup">Create an account</a></p>
  </div></div>`;
  $("#go").onclick = async () => {
    try {
      ME = await api("/v1/auth/login", { method: "POST",
        body: { email: $("#email").value.trim(), password: $("#pw").value } });
      await refreshClock(); startCallPolling(); route("#/dashboard");
    } catch (e) { toast(e.message, true); }
  };
}

/* ------------------------------------------------ dashboard */

async function viewDashboard() {
  if (!ME) return viewWelcome();
  const d = await api("/v1/dashboard");
  await refreshClock();
  const setup = [];
  if (!ME.phone_verified) setup.push(`<a href="#/phone">Verify your phone number →</a>`);
  if (!ME.voice_ready) setup.push(`<a href="#/voice">Enroll your voice →</a>`);
  const next = d.next_call;
  mount(`
    ${setup.length ? `<div class="card"><h2>Finish setting up</h2>${setup.map(s => `<div class="kv">${s}</div>`).join("")}</div>` : ""}
    <div class="card">
      <h2>Quick reminder</h2>
      <div class="row">
        <input id="quick" placeholder='Try: "Run tomorrow at 3 pm. Call me five minutes before."'>
        <button class="btn fixed" id="quickGo">Interpret</button>
      </div>
    </div>
    <div class="grid2">
      <div class="card">
        <h2>Next call</h2>
        ${next ? `
          <div class="big">${esc(next.scheduled_for_local.replace(/^[A-Za-z]+, /, ""))}</div>
          <div class="muted small">${esc(next.reminder_title)} · attempt ${next.attempt_number}</div>`
        : `<div class="muted">Nothing scheduled. <a href="#/new">Create a reminder.</a></div>`}
      </div>
      <div class="card">
        <h2>Progress</h2>
        <div class="statrow">
          <div class="stat"><div class="v">${d.todays_reminders.length}</div><div class="l">Today</div></div>
          <div class="stat"><div class="v">${d.completion_rate === null ? "—" : Math.round(d.completion_rate * 100) + "%"}</div><div class="l">Completed</div></div>
          <div class="stat"><div class="v">${d.recent_calls.length}</div><div class="l">Recent calls</div></div>
        </div>
      </div>
    </div>
    <div class="card">
      <h2>Recent outcomes</h2>
      ${d.recent_calls.length ? d.recent_calls.map(c => `
        <div class="item" onclick="location.hash='#/call/${c.id}'">
          <div><div class="t">${esc(c.reminder_title)}</div>
          <div class="s">${esc(c.scheduled_for_local)}</div></div>
          <span class="badge ${esc(c.outcome || c.status)}">${esc(c.outcome || c.status)}</span>
        </div>`).join("") : `<div class="muted small">Your call history will appear here.</div>`}
    </div>
  `, "#/dashboard");
  $("#quickGo").onclick = () => {
    sessionStorage.setItem("nl_draft", $("#quick").value);
    route("#/new");
  };
  $("#quick").addEventListener("keydown", e => { if (e.key === "Enter") $("#quickGo").click(); });
}

/* ------------------------------------------------ new reminder */

async function viewNewReminder() {
  if (!ME) return viewWelcome();
  const draft = sessionStorage.getItem("nl_draft") || "";
  sessionStorage.removeItem("nl_draft");
  mount(`
    <div class="card">
      <h2>New reminder</h2>
      <label class="fl">Say it naturally</label>
      <textarea id="nl" rows="3" placeholder='e.g. "I want to run tomorrow at 3 p.m. Call me five minutes before, and if I&#39;m not ready, call me again in ten minutes."'>${esc(draft)}</textarea>
      <div class="spacer"></div>
      <button class="btn wide" id="interpret">Interpret</button>
      <div id="proposal"></div>
    </div>`, "#/new");
  const doInterpret = async () => {
    const text = $("#nl").value.trim();
    if (text.length < 3) return toast("Tell me what to remind you about.");
    try {
      const p = await api("/v1/reminders/interpret", { method: "POST", body: { text } });
      renderProposal(p);
    } catch (e) { toast(e.message, true); }
  };
  $("#interpret").onclick = doInterpret;
  if (draft) doInterpret();
}

function renderProposal(p) {
  const el = $("#proposal");
  const toLocalInput = (iso) => {
    if (!iso) return "";
    const d = new Date(iso);
    const pad = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };
  el.innerHTML = `
    <hr class="sep">
    ${p.ambiguities.map(a => `<div class="amb">⚠ ${esc(a.message)}</div>`).join("")}
    <div class="confirmbox">${esc(p.confirmation_text)}</div>
    <label class="fl">Title</label><input id="p_title" value="${esc(p.title)}">
    <label class="fl">Action</label><input id="p_action" value="${esc(p.action)}">
    <div class="grid2">
      <div><label class="fl">Event time</label><input id="p_event" type="datetime-local" value="${toLocalInput(p.event_time)}"></div>
      <div><label class="fl">First call</label><input id="p_call" type="datetime-local" value="${toLocalInput(p.first_call_time)}"></div>
    </div>
    <div class="grid2">
      <div><label class="fl">Style</label><select id="p_style">
        ${["GENTLE", "DIRECT", "RELENTLESS"].map(s =>
          `<option ${s === (p.motivation_style || "DIRECT") ? "selected" : ""}>${s}</option>`).join("")}
      </select></div>
      <div><label class="fl">Follow-ups (max)</label><input id="p_fu" type="number" min="0" max="5" value="${p.max_follow_ups}"></div>
    </div>
    <label class="fl">Follow-up interval (minutes)</label><input id="p_fum" type="number" min="1" max="1440" value="${p.follow_up_minutes}">
    ${p.recurrence_rule ? `<div class="kv"><span class="k">Repeats</span><span>${esc(p.recurrence_rule)}</span></div>` : ""}
    <div class="spacer"></div>
    <button class="btn good wide" id="confirm">Confirm & schedule</button>`;
  $("#confirm").onclick = async () => {
    const ev = $("#p_event").value, ca = $("#p_call").value;
    if (!ev || !ca) return toast("Set both the event time and the call time.", true);
    const iso = v => new Date(v).toISOString();
    try {
      const r = await api("/v1/reminders", { method: "POST", body: {
        title: $("#p_title").value.trim() || "Reminder",
        action: $("#p_action").value.trim(),
        event_time: iso(ev), first_call_time: iso(ca),
        recurrence_rule: p.recurrence_rule,
        motivation_style: $("#p_style").value,
        max_follow_ups: +$("#p_fu").value,
        follow_up_minutes: +$("#p_fum").value,
      }});
      toast("Scheduled. EchoSelf will call you.");
      route("#/reminder/" + r.id);
    } catch (e) { toast(e.message, true); }
  };
}

/* ------------------------------------------------ reminders */

async function viewReminders() {
  if (!ME) return viewWelcome();
  const rs = await api("/v1/reminders");
  const active = rs.filter(r => ["SCHEDULED", "SNOOZED", "IN_PROGRESS"].includes(r.status));
  const past = rs.filter(r => !["SCHEDULED", "SNOOZED", "IN_PROGRESS"].includes(r.status));
  const item = r => `
    <div class="item" onclick="location.hash='#/reminder/${r.id}'">
      <div><div class="t">${esc(r.title)}</div>
      <div class="s">${esc(r.event_time_local)} · call at ${esc(r.first_call_time_local.split(" at ")[1] || r.first_call_time_local)}</div></div>
      <span class="badge ${esc(r.status)}">${esc(r.status)}</span>
    </div>`;
  mount(`
    <div class="card"><h2>Upcoming</h2>
      ${active.length ? active.map(item).join("") : '<div class="muted small">Nothing upcoming. <a href="#/new">Create one.</a></div>'}
    </div>
    <div class="card"><h2>Past</h2>
      ${past.length ? past.map(item).join("") : '<div class="muted small">No history yet.</div>'}
    </div>`, "#/reminders");
}

async function viewReminderDetail(id) {
  if (!ME) return viewWelcome();
  let r;
  try { r = await api("/v1/reminders/" + id); } catch { return route("#/reminders"); }
  const calls = (await api("/v1/calls")).filter(c => c.reminder_id === id);
  mount(`
    <div class="card">
      <div class="row"><h2 style="flex:1">${esc(r.title)}</h2>
        <span class="badge ${esc(r.status)} fixed">${esc(r.status)}</span></div>
      <div class="kv"><span class="k">Action</span><span>${esc(r.action || "—")}</span></div>
      <div class="kv"><span class="k">Event</span><span>${esc(r.event_time_local)}</span></div>
      <div class="kv"><span class="k">First call</span><span>${esc(r.first_call_time_local)}</span></div>
      <div class="kv"><span class="k">Timezone</span><span>${esc(r.timezone)}</span></div>
      <div class="kv"><span class="k">Style</span><span>${esc(r.motivation_style)}</span></div>
      <div class="kv"><span class="k">Follow-ups</span><span>up to ${r.max_follow_ups}, every ${r.follow_up_minutes} min</span></div>
      ${r.recurrence_rule ? `<div class="kv"><span class="k">Repeats</span><span>${esc(r.recurrence_rule)}</span></div>` : ""}
      <div class="spacer"></div>
      <div class="row">
        ${["SCHEDULED", "SNOOZED", "IN_PROGRESS"].includes(r.status) ? `
          <button class="btn good" id="doneBtn">Mark complete</button>
          <button class="btn danger" id="cancelBtn">Cancel</button>` : ""}
        <button class="btn ghost" id="deleteBtn">Delete</button>
      </div>
    </div>
    <div class="card"><h2>Calls for this reminder</h2>
      ${calls.length ? calls.map(c => `
        <div class="item" onclick="location.hash='#/call/${c.id}'">
          <div><div class="t">Attempt ${c.attempt_number}</div><div class="s">${esc(c.scheduled_for_local)}</div></div>
          <span class="badge ${esc(c.outcome || c.status)}">${esc(c.outcome || c.status)}</span>
        </div>`).join("") : '<div class="muted small">No calls yet.</div>'}
    </div>`, "#/reminders");
  const done = $("#doneBtn"), cancel = $("#cancelBtn"), del = $("#deleteBtn");
  if (done) done.onclick = async () => {
    try { await api(`/v1/reminders/${id}/complete`, { method: "POST" }); render(); }
    catch (e) { toast(e.message, true); } };
  if (cancel) cancel.onclick = async () => {
    try { await api(`/v1/reminders/${id}/cancel`, { method: "POST" }); render(); }
    catch (e) { toast(e.message, true); } };
  del.onclick = async () => {
    if (!confirm("Delete this reminder and stop any pending calls?")) return;
    await api(`/v1/reminders/${id}`, { method: "DELETE" });
    route("#/reminders");
  };
}

/* ------------------------------------------------ calls */

async function viewCalls() {
  if (!ME) return viewWelcome();
  const calls = await api("/v1/calls");
  mount(`
    <div class="card"><h2>Call history</h2>
      ${calls.length ? calls.map(c => `
        <div class="item" onclick="location.hash='#/call/${c.id}'">
          <div><div class="t">${esc(c.reminder_title)}</div>
          <div class="s">${esc(c.scheduled_for_local)} · attempt ${c.attempt_number}
          ${c.duration_seconds != null ? " · " + c.duration_seconds + "s" : ""}</div></div>
          <span class="badge ${esc(c.outcome || c.status)}">${esc(c.outcome || c.status)}</span>
        </div>`).join("") : '<div class="muted small">No calls yet.</div>'}
    </div>`, "#/calls");
}

function toolChips(toolCalls) {
  if (!toolCalls || !toolCalls.length) return "";
  return `<div class="tools">${toolCalls.map(t =>
    `<span class="${t.result && t.result.ok ? "" : "fail"}">⚙ ${esc(t.name)}${t.result && t.result.ok ? " ✓" : " ✗"}</span>`
  ).join(" · ")}</div>`;
}

async function viewCallDetail(id) {
  if (!ME) return viewWelcome();
  let c;
  try { c = await api("/v1/calls/" + id); } catch { return route("#/calls"); }
  const turns = await api(`/v1/calls/${id}/transcript`);
  mount(`
    <div class="card">
      <div class="row"><h2 style="flex:1">${esc(c.reminder_title)}</h2>
        <span class="badge ${esc(c.outcome || c.status)} fixed">${esc(c.outcome || c.status)}</span></div>
      <div class="kv"><span class="k">Scheduled</span><span>${esc(c.scheduled_for_local)}</span></div>
      <div class="kv"><span class="k">Attempt</span><span>${c.attempt_number}</span></div>
      ${c.duration_seconds != null ? `<div class="kv"><span class="k">Duration</span><span>${c.duration_seconds}s</span></div>` : ""}
      ${c.failure_code ? `<div class="kv"><span class="k">Failure</span><span>${esc(c.failure_code)}</span></div>` : ""}
      ${c.summary ? `<div class="kv"><span class="k">Summary</span><span>${esc(c.summary)}</span></div>` : ""}
      <div class="kv"><span class="k">Est. cost</span><span>${(c.estimated_cost_cents / 100).toFixed(2)} USD</span></div>
    </div>
    <div class="card"><h2>Transcript</h2>
      ${turns.length ? `<div class="turns">${turns.map(t => `
        <div class="turn ${esc(t.speaker)}">${esc(t.text)}${toolChips(t.tool_calls)}</div>`).join("")}</div>`
      : '<div class="muted small">No conversation was recorded for this call.</div>'}
    </div>`, "#/calls");
}

/* ------------------------------------------------ goals */

async function viewGoals() {
  if (!ME) return viewWelcome();
  const goals = await api("/v1/goals");
  const commitments = await api("/v1/commitments");
  mount(`
    <div class="card"><h2>New goal</h2>
      <label class="fl">Goal</label><input id="g_title" placeholder="Run a 10K">
      <label class="fl">Why it matters to you</label><input id="g_reason" placeholder="I want the energy back.">
      <div class="spacer"></div><button class="btn" id="g_add">Add goal</button>
    </div>
    <div class="card"><h2>Goals</h2>
      ${goals.length ? goals.map(g => `
        <div class="item"><div><div class="t">${esc(g.title)}</div>
        <div class="s">${esc(g.reason || "")}</div></div>
        <button class="btn ghost sm fixed" data-del="${g.id}">Remove</button></div>`).join("")
      : '<div class="muted small">Connect reminders to goals so EchoSelf can remind you why.</div>'}
    </div>
    <div class="card"><h2>Commitments you made on calls</h2>
      ${commitments.length ? commitments.map(c => `
        <div class="item"><div><div class="t">“${esc(c.statement)}”</div>
        <div class="s">${esc(c.reminder_title)}</div></div>
        <span class="badge ${c.status === "KEPT" ? "COMPLETED" : "SNOOZED"}">${esc(c.status)}</span></div>`).join("")
      : '<div class="muted small">When you commit to something on a call, it lands here.</div>'}
    </div>`, "#/goals");
  $("#g_add").onclick = async () => {
    if (!$("#g_title").value.trim()) return;
    await api("/v1/goals", { method: "POST",
      body: { title: $("#g_title").value.trim(), reason: $("#g_reason").value.trim() } });
    render();
  };
  document.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => {
    await api("/v1/goals/" + b.dataset.del, { method: "DELETE" }); render();
  });
}

/* ------------------------------------------------ phone */

async function viewPhone() {
  if (!ME) return viewWelcome();
  mount(`
    <div class="card">
      <h2>Phone verification</h2>
      ${ME.phone_verified ? `
        <p class="small">✅ <b>${esc(ME.phone_masked)}</b> is verified and consented for EchoSelf calls.</p>
        <div class="spacer"></div>
        <button class="btn danger" id="rmPhone">Remove number</button>` : `
        <p class="small muted">EchoSelf only calls numbers you own and verify. Standard call rates may apply.</p>
        <label class="fl">Phone number (E.164)</label>
        <input id="ph" type="tel" placeholder="+15551234567" value="${esc(ME.phone_masked || "")}">
        <div class="spacer"></div>
        <button class="btn" id="startV">Send verification code</button>
        <div id="vstep"></div>`}
    </div>`, "#/prefs");
  const rm = $("#rmPhone");
  if (rm) rm.onclick = async () => {
    if (!confirm("Remove this number? EchoSelf will stop all calls.")) return;
    await api("/v1/phone", { method: "DELETE" });
    ME = await api("/v1/auth/me"); render();
  };
  const sv = $("#startV");
  if (sv) sv.onclick = async () => {
    try {
      const res = await api("/v1/phone/start-verification", { method: "POST",
        body: { e164: $("#ph").value.trim() } });
      $("#vstep").innerHTML = `
        ${res.debug_code ? `<div class="amb">Local mode — no SMS is sent. Your code is <b>${esc(res.debug_code)}</b>.</div>` : ""}
        <label class="fl">Enter the 6-digit code</label><input id="vcode" inputmode="numeric">
        <div class="checkline"><input type="checkbox" id="vconsent">
          <span>I own this number and consent to receiving automated accountability calls
          from EchoSelf. I can revoke this at any time by saying “stop calling me”
          on a call or removing my number here.</span></div>
        <button class="btn good" id="confirmV">Verify</button>`;
      $("#confirmV").onclick = async () => {
        try {
          await api("/v1/phone/confirm-verification", { method: "POST",
            body: { code: $("#vcode").value.trim(), consent_to_calls: $("#vconsent").checked } });
          ME = await api("/v1/auth/me");
          toast("Phone verified.");
          route(ME.voice_ready ? "#/dashboard" : "#/voice");
        } catch (e) { toast(e.message, true); }
      };
    } catch (e) { toast(e.message, true); }
  };
}

/* ------------------------------------------------ voice */

async function viewVoice() {
  if (!ME) return viewWelcome();
  const profile = await api("/v1/voice/profile");
  if (profile.status === "READY") {
    mount(`<div class="card"><h2>Voice profile</h2>
      <p class="small">✅ Your synthetic voice is ready (${esc(profile.provider)} provider,
      ${profile.sample_count} samples). Calls will use it, with a clear AI disclosure
      at the start of every call.</p>
      <div class="spacer"></div>
      <button class="btn danger" id="delVoice">Delete voice profile</button>
      <p class="small muted" style="margin-top:8px">Deletion also removes the voice from the
      provider where supported. Calls fall back to a neutral synthetic voice.</p>
    </div>`, "#/voice");
    $("#delVoice").onclick = async () => {
      if (!confirm("Permanently delete your cloned voice and all samples?")) return;
      await api("/v1/voice/profile", { method: "DELETE" });
      ME = await api("/v1/auth/me"); render();
    };
    return;
  }
  mount(`
    <div class="card">
      <h2>Voice enrollment</h2>
      <p class="small muted">Record a few short samples so reminders can speak in a synthetic
      version of <i>your</i> voice. Your samples are private, encrypted in transit, never
      public, and deletable at any time. The clone is used <b>only</b> for your own
      reminder calls — see <a href="#/consent">how voice cloning works</a>.</p>
      <div class="checkline"><input type="checkbox" id="vc">
        <span>I consent to EchoSelf creating a synthetic version of my voice from my
        recordings, used solely to speak to me on my own reminder calls.</span></div>
      <button class="btn" id="startEnroll">Start enrollment</button>
      <div id="enrollArea"></div>
    </div>`, "#/voice");
  $("#startEnroll").onclick = async () => {
    try {
      const res = await api("/v1/voice/enrollment", { method: "POST",
        body: { consent_to_cloning: $("#vc").checked } });
      renderEnrollment(res);
    } catch (e) { toast(e.message, true); }
  };
}

function renderEnrollment(res) {
  const prompts = res.prompts;
  let idx = 0, recorded = 0, recorder = null, chunks = [];
  const area = $("#enrollArea");
  const draw = () => {
    const p = prompts[idx];
    area.innerHTML = `
      <hr class="sep">
      <div class="progressdots">${prompts.map((_, i) =>
        `<i class="${i < recorded ? "done" : ""}"></i>`).join("")}</div>
      <h3>Sample ${idx + 1} of ${prompts.length} — ${esc(p.key)}</h3>
      <div class="confirmbox">“${esc(p.text)}”</div>
      <div class="row">
        <button class="btn" id="recBtn">● Record</button>
        <button class="btn secondary" id="simBtn">Simulate sample</button>
      </div>
      <div id="recState" class="small muted center" style="margin-top:8px"></div>
      <audio id="playback" controls class="hidden" style="width:100%;margin-top:8px"></audio>
      <div class="spacer"></div>
      <button class="btn good wide" id="finishBtn" ${recorded < res.min_samples ? "disabled" : ""}>
        Create my voice (${recorded}/${res.min_samples} minimum)</button>`;
    $("#recBtn").onclick = toggleRecord;
    $("#simBtn").onclick = () => upload(btoa("SIMULATED-VOICE-SAMPLE-" + p.key + "-" + Date.now()), "audio/wav");
    $("#finishBtn").onclick = finish;
  };
  const toggleRecord = async () => {
    if (recorder && recorder.state === "recording") { recorder.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunks = [];
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = e => chunks.push(e.data);
      recorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        $("#playback").src = URL.createObjectURL(blob);
        $("#playback").classList.remove("hidden");
        const b64 = await new Promise(ok => {
          const r = new FileReader();
          r.onload = () => ok(r.result.split(",")[1]);
          r.readAsDataURL(blob);
        });
        upload(b64, "audio/webm");
      };
      recorder.start();
      $("#recState").textContent = "Recording… tap again to stop.";
      $("#recBtn").textContent = "■ Stop";
    } catch {
      toast("Microphone unavailable — use “Simulate sample” instead.", true);
    }
  };
  const upload = async (b64, mime) => {
    try {
      await api(`/v1/voice/enrollment/${res.enrollment_id}/samples`, { method: "POST",
        body: { prompt_key: prompts[idx].key, mime_type: mime, audio_base64: b64 } });
      recorded++;
      idx = Math.min(idx + 1, prompts.length - 1);
      draw();
      toast(`Sample saved (${recorded}).`);
    } catch (e) { toast(e.message, true); }
  };
  const finish = async () => {
    try {
      await api(`/v1/voice/enrollment/${res.enrollment_id}/complete`, { method: "POST" });
      ME = await api("/v1/auth/me");
      toast("Voice profile ready.");
      render();
    } catch (e) { toast(e.message, true); }
  };
  draw();
}

/* ------------------------------------------------ preferences & privacy */

async function viewPrefs() {
  if (!ME) return viewWelcome();
  const p = await api("/v1/preferences");
  mount(`
    <div class="card"><h2>Preferences</h2>
      <label class="fl">Motivation style</label>
      <select id="pf_style">${["GENTLE", "DIRECT", "RELENTLESS"].map(s =>
        `<option ${s === p.motivation_style ? "selected" : ""}>${s}</option>`).join("")}</select>
      <p class="small muted">Relentless is opt-in: more follow-ups, still respectful,
      never abusive, always within quiet hours and call limits.</p>
      <div class="grid2">
        <div><label class="fl">Quiet hours start</label><input id="pf_qs" type="time" value="${esc(p.quiet_hours_start || "")}"></div>
        <div><label class="fl">Quiet hours end</label><input id="pf_qe" type="time" value="${esc(p.quiet_hours_end || "")}"></div>
      </div>
      <div class="grid2">
        <div><label class="fl">Default call offset (min)</label><input id="pf_off" type="number" min="0" max="120" value="${p.default_call_offset_minutes}"></div>
        <div><label class="fl">Max follow-ups</label><input id="pf_fu" type="number" min="0" max="5" value="${p.maximum_follow_ups}"></div>
      </div>
      <label class="fl">Timezone</label><input id="pf_tz" value="${esc(p.timezone)}">
      <div class="checkline"><input type="checkbox" id="pf_tr" ${p.store_transcripts ? "checked" : ""}>
        <span>Store call transcripts</span></div>
      <div class="checkline"><input type="checkbox" id="pf_opt" ${p.opted_out_all_calls ? "checked" : ""}>
        <span><b>Pause all EchoSelf calls</b> (global opt-out)</span></div>
      <button class="btn wide" id="pf_save">Save preferences</button>
    </div>
    <div class="card"><h2>Account</h2>
      <div class="kv"><span class="k">Phone</span><span><a href="#/phone">${esc(ME.phone_masked || "Add a number")}</a></span></div>
      <div class="kv"><span class="k">Voice</span><span><a href="#/voice">${ME.voice_ready ? "Ready" : "Not enrolled"}</a></span></div>
      <div class="kv"><span class="k">Data & privacy</span><span><a href="#/privacy">Manage / delete</a></span></div>
    </div>`, "#/prefs");
  $("#pf_save").onclick = async () => {
    try {
      const body = {
        motivation_style: $("#pf_style").value,
        default_call_offset_minutes: +$("#pf_off").value,
        maximum_follow_ups: +$("#pf_fu").value,
        store_transcripts: $("#pf_tr").checked,
        opted_out_all_calls: $("#pf_opt").checked,
        timezone: $("#pf_tz").value.trim(),
      };
      const qs = $("#pf_qs").value, qe = $("#pf_qe").value;
      if (qs && qe) { body.quiet_hours_start = qs; body.quiet_hours_end = qe; }
      else body.clear_quiet_hours = true;
      await api("/v1/preferences", { method: "PATCH", body });
      ME = await api("/v1/auth/me");
      toast("Saved.");
    } catch (e) { toast(e.message, true); }
  };
}

async function viewPrivacy() {
  const inner = `
    <div class="card"><h2>Privacy & your data</h2>
      <p class="small muted">Phone numbers, voice samples, transcripts, and goals are treated as
      sensitive. Voice samples are never public and are only used to build your own voice.
      Transcripts are stored only if you keep that setting on. You can delete any of it below.</p>
      ${ME ? `
      <hr class="sep">
      <div class="row">
        <button class="btn ghost" id="delTr">Delete all transcripts</button>
        <button class="btn ghost" id="delVo">Delete voice profile</button>
      </div>
      <div class="spacer"></div>
      <button class="btn danger wide" id="delAcct">Delete my entire account</button>` : ""}
    </div>`;
  if (ME) { mount(inner, "#/prefs"); } else {
    app.innerHTML = `<div class="shell"><div class="topbar"><div class="logo">Echo<span class="dot">Self</span></div></div>${inner}<div class="footerlinks"><a href="#/welcome">Back</a></div></div>`;
  }
  const dt = $("#delTr"), dv = $("#delVo"), da = $("#delAcct");
  if (dt) dt.onclick = async () => {
    if (!confirm("Delete every stored transcript?")) return;
    const r = await api("/v1/privacy/transcripts", { method: "DELETE" });
    toast(`Deleted transcripts for ${r.calls_affected} calls.`);
  };
  if (dv) dv.onclick = async () => {
    if (!confirm("Permanently delete your cloned voice and samples?")) return;
    await api("/v1/voice/profile", { method: "DELETE" });
    ME = await api("/v1/auth/me"); toast("Voice profile deleted.");
  };
  if (da) da.onclick = async () => {
    if (!confirm("This permanently deletes your account, reminders, calls, transcripts, and voice. Continue?")) return;
    await api("/v1/account", { method: "DELETE" });
    ME = null; route("#/welcome");
  };
}

async function viewTerms() {
  const inner = `<div class="card"><h2>Terms (summary)</h2>
    <p class="small muted">EchoSelf is an accountability tool, not a medical, legal, financial,
    or emergency service. Calls go only to your own verified number. You can stop calls at any
    time — verbally (“stop calling me”), in preferences, or by deleting your account.
    Abuse of the service to contact third parties is prohibited and technically prevented.</p></div>`;
  if (ME) mount(inner, "#/prefs");
  else app.innerHTML = `<div class="shell"><div class="topbar"><div class="logo">Echo<span class="dot">Self</span></div></div>${inner}<div class="footerlinks"><a href="#/welcome">Back</a></div></div>`;
}

async function viewConsentInfo() {
  const inner = `<div class="card"><h2>How voice cloning works</h2>
    <p class="small muted">
    1 — You record short prompted samples after giving explicit consent.<br>
    2 — Samples are sent to the configured voice provider to build a synthetic voice
    tied to your account. We store the provider's voice ID, never provider credentials.<br>
    3 — The clone speaks <b>only on calls to your own verified number</b>, and every call
    starts with a clear disclosure that it's your EchoSelf AI reminder — the assistant
    never pretends to literally be you.<br>
    4 — Cloning anyone else's voice is not supported. Arbitrary speech export is not supported.<br>
    5 — Deleting your voice profile deletes the samples and requests permanent deletion
    at the provider, where supported. A neutral fallback voice is used afterwards.</p></div>`;
  if (ME) mount(inner, "#/voice");
  else app.innerHTML = `<div class="shell"><div class="topbar"><div class="logo">Echo<span class="dot">Self</span></div></div>${inner}<div class="footerlinks"><a href="#/welcome">Back</a></div></div>`;
}

/* ------------------------------------------------ call simulator overlay */

function startCallPolling() {
  clearInterval(callPollTimer);
  callPollTimer = setInterval(pollIncoming, 2500);
  pollIncoming();
}

async function pollIncoming() {
  if (!ME) return;
  let data;
  try { data = await api("/v1/sim/incoming"); } catch { return; }
  if (!data.active) {
    if (!overlay.classList.contains("hidden") && !activeCallId) overlay.classList.add("hidden");
    return;
  }
  if (data.ringing && data.active.call_id !== activeCallId) {
    showRinging(data.active);
  }
}

function showRinging(active) {
  overlay.classList.remove("hidden");
  overlay.innerHTML = `
    <div class="callbox ringing">
      <div class="avatar">ES</div>
      <div class="callerid">EchoSelf</div>
      <div class="sub">Incoming call · ${esc(active.reminder_title)} · attempt ${active.attempt_number}</div>
      <div class="call-actions">
        <button class="btn good" id="ansBtn">Answer</button>
        <button class="btn danger" id="busyBtn">Decline (busy)</button>
        <button class="btn ghost" id="ignoreBtn">Ignore (ring out)</button>
      </div>
    </div>`;
  $("#ansBtn").onclick = () => answerCall(active.call_id, active);
  $("#busyBtn").onclick = async () => {
    await api(`/v1/sim/calls/${active.call_id}/decline?busy=true`, { method: "POST" });
    overlay.classList.add("hidden");
    toast("Declined — EchoSelf will retry within policy.");
  };
  $("#ignoreBtn").onclick = () => {
    overlay.classList.add("hidden");
    toast("Ringing in the background… it will time out as a missed call.");
  };
}

async function answerCall(callId, active) {
  try {
    const res = await api(`/v1/sim/calls/${callId}/answer`, { method: "POST" });
    activeCallId = callId;
    renderConversation(active, [{ speaker: "assistant", text: res.say }]);
    speak(res.say);
  } catch (e) { toast(e.message, true); overlay.classList.add("hidden"); }
}

function renderConversation(active, turns) {
  overlay.classList.remove("hidden");
  overlay.innerHTML = `
    <div class="callbox">
      <div class="avatar">ES</div>
      <div class="callerid">EchoSelf</div>
      <div class="sub">On a call · ${esc(active.reminder_title)}
        · <a href="#" id="muteLink">${voiceOn ? "🔊 voice on" : "🔇 voice off"}</a></div>
      <div class="turns" id="convTurns"></div>
      <div class="spacer"></div>
      <div class="row">
        <input id="sayBox" placeholder='Speak… e.g. "Call me again in ten minutes"'>
        <button class="btn fixed" id="sayBtn">Say</button>
      </div>
      <div class="call-actions">
        <button class="btn ghost sm" data-say="I'm starting now">I'm starting now</button>
        <button class="btn ghost sm" data-say="Call me again in ten minutes">10 more minutes</button>
        <button class="btn ghost sm" data-say="Skip today">Skip</button>
        <button class="btn danger sm" id="hangBtn">Hang up</button>
      </div>
    </div>`;
  const list = $("#convTurns");
  const drawTurns = () => {
    list.innerHTML = turns.map(t =>
      `<div class="turn ${esc(t.speaker)}">${esc(t.text)}${toolChips(t.tool_calls)}</div>`).join("");
    list.scrollTop = list.scrollHeight;
  };
  drawTurns();
  $("#muteLink").onclick = (e) => { e.preventDefault(); voiceOn = !voiceOn; renderConversation(active, turns); };
  const sendTurn = async (text) => {
    if (!text.trim() || !activeCallId) return;
    turns.push({ speaker: "user", text }); drawTurns();
    try {
      const res = await api(`/v1/sim/calls/${activeCallId}/turn`, { method: "POST", body: { text } });
      turns.push({ speaker: "assistant", text: res.say,
        tool_calls: (res.tools || []).map(t => ({ name: t.name, result: { ok: t.ok } })) });
      drawTurns();
      speak(res.say);
      if (res.call_over) endConversation(res.outcome);
    } catch (e) { toast(e.message, true); }
  };
  $("#sayBtn").onclick = () => { const v = $("#sayBox").value; $("#sayBox").value = ""; sendTurn(v); };
  $("#sayBox").addEventListener("keydown", e => { if (e.key === "Enter") $("#sayBtn").click(); });
  document.querySelectorAll("[data-say]").forEach(b => b.onclick = () => sendTurn(b.dataset.say));
  $("#hangBtn").onclick = async () => {
    try { await api(`/v1/sim/calls/${activeCallId}/hangup`, { method: "POST" }); } catch { /* done */ }
    endConversation(null);
  };
}

function endConversation(outcome) {
  const id = activeCallId;
  activeCallId = null;
  setTimeout(() => {
    overlay.classList.add("hidden");
    if (outcome) toast(`Call ended — ${outcome.toLowerCase().replace("_", " ")}.`);
    refreshClock().then(render);
  }, outcome ? 1600 : 200);
  if (id) setTimeout(() => { /* keep transcript visible briefly */ }, 0);
}

/* ------------------------------------------------ boot */

(async function boot() {
  try {
    ME = await api("/v1/auth/me");
    await refreshClock();
    startCallPolling();
  } catch { ME = null; }
  if (!location.hash) location.hash = ME ? "#/dashboard" : "#/welcome";
  render();
})();
