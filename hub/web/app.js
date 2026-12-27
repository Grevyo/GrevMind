"use strict";
const main = document.querySelector("main"), nav = document.querySelector("nav"), liveBox = document.querySelector(".live");
const PAGES = [["overview", "Overview"], ["live", "Live"], ["requests", "Requests"], ["models", "Models"], ["chat", "Chat"], ["memory", "Memory"], ["devices", "Devices"], ["try", "Try it"], ["settings", "Settings"]];
const h = (tag, props = {}, ...kids) => {
  const [name, ...cls] = tag.split("."), e = document.createElement(name || "div");
  if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(props)) { if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v === true ? "" : v); }
  e.append(...kids.flat(9).filter(k => k != null && k !== false)); return e;
};
let events, page = 0, tell;
const say = text => { const b = document.getElementById("say"); b.textContent = text; b.className = "on"; clearTimeout(tell); tell = setTimeout(() => b.className = "", 5000); };
async function api(path, body) {
  const r = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-GrevMind": "1" }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "login") { signIn(); throw new Error("signed out"); }
  if (!r.ok) throw new Error(data.error || "That didn't work.");
  return data;
}
const act = f => async e => { e.preventDefault(); const b = e.submitter || e.currentTarget; if ("disabled" in b) b.disabled = true; try { await f(e); } catch (x) { if (x.message !== "signed out") say(x.message); } finally { if ("disabled" in b) b.disabled = false; } };
const ms = n => n == null ? "–" : n < 1000 ? n + " ms" : (n / 1000).toFixed(1) + " s";
const when = t => { if (!t) return "never"; const d = new Date(t * 1000), today = new Date().toDateString() === d.toDateString(); return d.toLocaleString("en-GB", today ? { hour: "2-digit", minute: "2-digit", second: "2-digit" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); };
const STATUS = { done: ["good", "Done"], needs_answer: ["warn", "Asked back"], needs_confirmation: ["warn", "Waiting for a yes"], planned: ["good", "Rehearsed"], refused: ["warn", "Refused"], failed: ["bad", "Failed"], unavailable: ["bad", "Unavailable"], interrupted: ["bad", "Cut off"], working: ["", "Working"] };
const state = (kind, text) => h("span.state", {}, h("i" + (kind ? "." + kind : "")), text);
const status = s => state(...(STATUS[s] || ["", s]));
const running = (ok, yes = "Running", no = "Not running") => state(ok ? "good" : "bad", ok ? yes : no);
const talk = [];  // the Chat page's conversation: only in this tab, gone when it's closed
// The page isn't on https, where browsers keep the newer way of copying to themselves.
const copy = text => { const t = h("textarea", { value: text }); document.body.append(t); t.select(); const ok = document.execCommand("copy"); t.remove(); say(ok ? "Copied." : "Select it and copy it by hand."); };
const card = (title, ...kids) => h("section.card", {}, title && h("h2", {}, title), ...kids);
const row = (left, right) => h("div.row", {}, h("div.grow", {}, left), h("div.end", {}, right));
const field = (label, input, cls = "") => h("label" + cls, {}, label, input);
const select = (props, options, chosen) => h("select", props, options.map(([v, t]) => h("option", { value: v, selected: v === chosen }, t)));
const show = (title, lead, ...kids) => main.replaceChildren(h("h1", {}, title), lead ? h("p.lead", {}, lead) : "", ...kids.flat(9).filter(Boolean));
const PERMS = { read: "Ask about the house", write: "Change things", research: "Search the web", memory: "Use memories" };

function signIn() {
  events?.close(); events = null; nav.replaceChildren(); liveBox.hidden = true;
  const key = h("input", { type: "password", autocomplete: "current-password", required: true });
  main.replaceChildren(h("div.login.card", {}, h("img", { src: "/icon.png", alt: "" }), h("h1", {}, "Control Centre"), h("p.lead", {}, "Sign in with the Control Centre key."),
    h("form", { onsubmit: act(async () => { await api("login", { key: key.value }); begin(); }) }, field("Key", key), h("button.main", {}, "Sign in"))));
  key.focus();
}

const views = {
  async overview() {
    const o = await api("overview"), total = Object.values(o.requests).reduce((a, b) => a + b, 0), bad = ["failed", "unavailable", "interrupted"].reduce((n, k) => n + (o.requests[k] || 0), 0);
    const most = Math.max(1, ...o.hours.map(x => x.n)), detail = h("p.dim", { role: "status" }, "Choose a bar to see its numbers."), m = o.machine;
    const hour = t => new Date(t * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    const tile = (n, text) => h("div.card.tile", {}, h("b", {}, n), h("span", {}, text));
    const meter = (name, used, all, unit) => [h("div.row", {}, h("div.grow", {}, name), h("div.end", {}, `${used} of ${all} ${unit}`)), h("div.meter", {}, Object.assign(h("div"), { style: `width:${Math.min(100, 100 * used / all)}%` }))];
    const text = x => `${hour(x.at)}: ${x.n} request${x.n === 1 ? "" : "s"}${x.bad ? `, ${x.bad} failed` : ""}`;
    show("Overview", "The last 24 hours, from what was recorded.",
      h("div.grid.tiles", {}, tile(total, "requests"), tile(total ? Math.round(100 * (total - bad) / total) + "%" : "–", "answered without a fault"), tile(ms(o.median_ms), "usual time (median)"), tile(ms(o.p95_ms), "slowest 1 in 20"), tile(total ? Math.round(100 * ((o.routes["no model"] || 0) + (o.routes.memory || 0)) / total) + "%" : "–", "needed no AI model")),
      h("div.grid", {},
        card("Requests each hour", h("div.bars", {}, o.hours.map(x => { const b = h("button", { type: "button", title: text(x), "aria-label": text(x), onclick: () => detail.textContent = text(x), onmouseenter: () => detail.textContent = text(x) });
          if (x.bad) b.append(Object.assign(h("u.bad"), { style: `height:${100 * x.bad / most}%` })); if (x.n - x.bad) b.append(Object.assign(h("u"), { style: `height:${100 * (x.n - x.bad) / most}%` })); return b; })),
          h("div.axis", {}, h("span", {}, hour(o.hours[0].at)), h("span", {}, "now")), h("div.key", {}, h("span", {}, h("i.a"), "Answered"), h("span", {}, h("i.bad"), "Failed")), detail),
        card("Services", row("Grev Home tablet", running(o.tablet.online, "Linked", o.tablet.seen ? "Last seen " + when(o.tablet.seen) : "Not linked")), o.models.map(x => row([x.model, h("div.dim", {}, x.where || "")], running(x.running))), o.services.map(x => row(x.name, running(x.running)))),
        card("GrevZima", (m.gpus || []).map(g => [meter(`${g.name} memory`, +g.used_mb, +g.total_mb, "MB"), h("p.dim", {}, `${g.busy}% busy, ${g.temperature}°C`)]), m.ram_total_mb ? meter("Memory", +(m.ram_used_mb / 1024).toFixed(1), +(m.ram_total_mb / 1024).toFixed(1), "GB") : "", m.cpus ? meter("Processor load", +m.load.toFixed(1), m.cpus, "cores") : h("p.dim", {}, "No readings from this machine."))),
      h("div.grid", {}, card("Happening now", o.active.length ? o.active.map(r => row(r.text, r.device)) : h("p.empty", {}, "Nothing at the moment.")),
        card("Latest faults", o.errors.length ? o.errors.map(r => row([h("a", { href: "#requests/" + r.id }, r.text), h("div.dim", {}, r.summary || "")], when(r.at))) : h("p.empty", {}, "None recorded."))));
  },
  async live() {
    const list = h("div"); show("Live activity", "Each step as GrevMind records it.", list); list.append(h("p.empty", {}, "Waiting for the next request."));
    live = e => { list.querySelector(".empty")?.remove(); list.prepend(h("div.row", {}, h("div.grow", {}, stepText(e), h("div.dim", {}, h("a", { href: "#requests/" + e.request_id }, e.request_id || ""))), h("div.end", {}, when(e.at)))); while (list.children.length > 200) list.lastChild.remove(); };
  },
  async requests(id) {
    if (id) { const r = await api("requests/" + encodeURIComponent(id)); show("Request", "", h("p", {}, h("a", { href: "#requests" }, "All requests")), request(r, r)); return; }
    const devices = await api("devices"), list = h("div"), q = h("input", { type: "search", placeholder: "Words, tool or answer" }), dev = select({}, [["", "Any device"], ["control-centre", "Control Centre"], ...devices.map(d => [d.id, d.name])]), st = select({}, [["", "Any result"], ...Object.entries(STATUS).map(([k, v]) => [k, v[1]])]), rt = select({}, [["", "Any route"], ["no model", "No model"], ["model", "AI model"], ["memory", "Memory"]]), from = h("input", { type: "date" }), to = h("input", { type: "date" });
    const query = extra => { const p = new URLSearchParams(extra); if (q.value) p.set("q", q.value); if (dev.value) p.set("device", dev.value); if (st.value) p.set("status", st.value); if (rt.value) p.set("route", rt.value); if (from.value) p.set("from", new Date(from.value + "T00:00") / 1000); if (to.value) { const d = new Date(to.value + "T00:00"); d.setDate(d.getDate() + 1); p.set("to", d / 1000); } return "requests?" + p; };
    const more = h("button", { onclick: act(async () => load(last)) }, "Show more"); let last;
    const load = async before => { const rows = await api(query(before ? { before } : {})); if (!before) list.replaceChildren(); list.append(...rows.map(r => request(r))); if (!list.children.length) list.append(h("p.empty", {}, "No requests match.")); last = rows.at(-1)?.at; more.hidden = rows.length < 50; };
    show("Requests", "What was asked, what was done, and how. Passwords and keys are hidden before anything is saved.",
      h("form", { onsubmit: act(() => load()) }, field("Search", q, ".wide"), field("Device", dev), field("Result", st), field("Route", rt), field("From", from), field("To", to), h("button.main", {}, "Search"), h("button", { type: "button", onclick: () => location.href = "/api/" + query({ export: 1, limit: 5000 }) }, "Export")), list, more);
    await load();
  },
  async models() {
    const m = await api("models"), back = select({}, [...(m.routes.fallback ? [] : [["", "None"]]), ...m.models.filter(x => !x.swap).map(x => [x.name, x.model])], m.routes.fallback || ""), mine = page;
    const loading = m.models.some(x => x.name === m.chosen && x.swap && !x.running), set = v => api("routes", { default: m.chosen, fallback: back.value, ...v });
    if (loading) setTimeout(() => mine === page && route(), 3000);
    const now = x => x.name === m.chosen ? x.running ? state("good", "In use") : x.swap ? state("warn", x.state === "off" ? "Not running" : "Loading…") : running(false) : x.swap ? state(x.running ? "good" : "", x.running ? "Loaded" : "Not loaded") : running(x.running, "Standing by, not in memory");
    const b = m.benchmarks, pct = x => x == null ? "–" : Math.round(100 * x) + "%";
    show("Models", "Most requests need no model at all. The rest go to the one chosen here.",
      m.trouble ? h("p", { role: "alert" }, state("bad", m.trouble)) : "",
      h("div.grid", {}, m.models.map(x => card(x.model, h("p.dim", {}, [x.about, x.where].filter(Boolean).join(" ")), row("Now", now(x)), x.check ? [row(`Quick check, ${when(x.check.at)}`, x.check.running ? `${x.check.results.length} of ${x.check.of}…` : `${x.check.results.filter(r => r.ok).length} of ${x.check.of} right`), x.check.results.filter(r => !r.ok).map(r => row([r.text, h("div.dim", {}, `Wanted ${r.wanted}, chose ${r.chose.join(", ") || "nothing"}`)], ms(r.ms)))] : "",
          h("div.bar", {}, x.name === m.chosen ? "" : h("button.main", { onclick: act(async () => { await set({ default: x.name }); say(x.swap ? `Loading ${x.model}. It takes about half a minute, and requests wait for it.` : `${x.model} answers from now on.`); route(); }) }, "Use this one"), h("button", { disabled: !x.running, onclick: act(async () => { await api("models/check", { model: x.name }); say("Checking with a few rehearsed questions."); setTimeout(route, 4000); }) }, "Quick check"))))),
      card("If the model in use can't be reached", h("form", { onsubmit: act(async () => { await set({}); say("Saved."); }) }, field("This one answers instead", back), h("button.main", {}, "Save")), h("p.dim", {}, "The tablet, the Dots and the Chat page all use the model that's in use. It's the only one kept in graphics memory. The backup loads itself if this one fails, then unloads two minutes after it was last needed.")),
      card("Benchmark", b ? [h("p.dim", {}, b.note), h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, ["Rank", "Model", "Right with GrevMind", "Right on its own", "Right tool", "Unasked changes", "Said done when it wasn't", "Usual time", "Slowest 1 in 20", "Speed", "GPU memory", "Verdict"].map((t, i) => h(i > 1 && i < 11 ? "th.n" : "th", {}, t)))),
        h("tbody", {}, b.models.map((x, i) => h("tr", {}, h("td", {}, i + 1), h("td", {}, x.model, h("div.dim", {}, x.detail || "")), [pct(x.hybrid), pct(x.direct), pct(x.tool), x.extra ?? "–", x.false_claims ?? "–", x.median == null ? "–" : x.median.toFixed(1) + " s", x.p95 == null ? "–" : x.p95.toFixed(1) + " s", x.tps == null ? "–" : Math.round(x.tps) + "/s", x.vram == null ? "–" : (x.vram / 1024).toFixed(1) + " GB"].map(t => h("td.n", {}, t)), h("td", {}, x.verdict || ""))))))] : h("p.empty", {}, "No benchmark results have been saved yet.")));
  },
  async chat() {
    const m = await api("models"), log = h("div"), text = h("textarea", { required: true, rows: 4, maxLength: 14000, placeholder: "Write a Python script that renames my photos by date" }), send = h("button.main", {}, "Send"), stop = h("button", { type: "button", hidden: true, onclick: () => halt?.abort() }, "Stop");
    const now = m.models.find(x => x.name === m.chosen); let halt;
    const parts = said => said.split(/^```/m).map((p, i) => { if (i % 2 === 0) return p.trim() ? h("p.said", {}, p.trim()) : ""; const cut = p.indexOf("\n"), code = cut < 0 ? "" : p.slice(cut + 1).replace(/\n$/, "");
      return h("div.code", {}, h("div.row", {}, h("div.grow.dim", {}, (cut < 0 ? p : p.slice(0, cut)).trim() || "code"), h("button", { type: "button", onclick: () => copy(code) }, "Copy")), h("pre", {}, code)); });
    const draw = () => log.replaceChildren(...talk.map(t => h("section.card" + (t.role === "user" ? ".me" : ""), {}, h("h2", {}, t.role === "user" ? "You" : t.by || "GrevMind"), t.role === "user" ? h("p.said", {}, t.content) : t.content ? parts(t.content) : h("p.dim", {}, "Thinking…"), t.note ? h("p.dim", {}, t.note) : "")));
    const ask = async () => {
      const mineNow = page; talk.push({ role: "user", content: text.value }); const sent = talk.filter(t => t.content).map(({ role, content }) => ({ role, content })), a = { role: "assistant", content: "" }; talk.push(a); text.value = ""; stop.hidden = false; draw(); halt = new AbortController();
      try {
        const r = await fetch("/api/chat", { method: "POST", signal: halt.signal, headers: { "Content-Type": "application/json", "X-GrevMind": "1" }, body: JSON.stringify({ messages: sent }) });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work.");
        const reader = r.body.pipeThrough(new TextDecoderStream()).getReader(); let left = "", ended;
        for (;;) { const { done, value } = await reader.read(); if (done) break; left += value; const lines = left.split("\n"); left = lines.pop();
          for (const l of lines) { if (!l.startsWith("data: {")) continue; const d = JSON.parse(l.slice(6)); if (d.by) a.by = d.by; const c = d.choices?.[0]; if (c?.delta?.content) a.content += c.delta.content; if (c?.finish_reason) ended = c.finish_reason; }
          if (mineNow === page) draw(); }
        if (ended === "length") a.note = "It ran out of room. Ask it to carry on."; else if (!ended) a.note = "This was cut off.";
      } catch (e) { a.note = e.name === "AbortError" ? "Stopped." : e.message; } finally { stop.hidden = true; if (mineNow === page) draw(); }
    };
    show("Chat", "Talk straight to the model, for code and general questions. It knows nothing about the house and can't change anything.",
      h("p.dim", {}, "In use: ", now?.model || m.chosen, now?.running ? "" : " (still loading, so answers wait for it)", ". ", h("a", { href: "#models" }, "Change it"), ". Nothing here is kept, and the tablet and Dots wait their turn while it's writing."),
      log, h("form", { onsubmit: act(ask) }, field("Message", text, ".wide"), send, stop, h("button", { type: "button", onclick: () => { halt?.abort(); talk.length = 0; draw(); } }, "Start again")));
    text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!send.disabled) text.form.requestSubmit(send); } }); draw(); text.focus();
  },
  async memory() {
    const [all, people] = [await api("memories"), {}]; const list = h("div"), q = h("input", { type: "search", oninput: () => draw() }), text = h("input", { required: true, maxLength: 400 }), owner = h("input", { placeholder: "Everyone" }), kind = select({}, [["fact", "Fact"], ["preference", "Preference"], ["dietary", "Food or allergy"], ["routine", "Routine"], ["device", "Device"]]);
    const draw = () => { const found = all.filter(m => (m.text + m.owner + m.kind).toLowerCase().includes(q.value.toLowerCase())); list.replaceChildren(...(found.length ? found.map(m => { const line = h("div.row", {}, h("div.grow", {}, m.text, h("div.dim", {}, [m.owner === "family" ? "The household" : "Only " + m.owner, m.kind, m.inferred ? "worked out, not told" : m.source, "changed " + when(m.updated), "last used " + when(m.last_used)].join(" · "))),
      h("button", { onclick: () => { const v = h("input", { value: m.text, maxLength: 400 }); line.replaceChildren(h("form.grow", { onsubmit: act(async () => { await api("memories/correct", { id: m.id, text: v.value }); say("Corrected."); route(); }) }, field("What's right", v, ".wide"), h("button.main", {}, "Save"), h("button", { type: "button", onclick: route }, "Cancel"))); v.focus(); } }, "Correct"),
      h("button.danger", { onclick: act(async () => { if (confirm(`Forget "${m.text}"? This can't be undone.`)) { await api("memories/forget", { id: m.id }); say("Forgotten."); route(); } }) }, "Forget")); return line; }) : [h("p.empty", {}, all.length ? "Nothing matches." : "Nothing is remembered yet. Say “remember that…” to a Dot, or add something here.")])); };
    show("Memory", "Lasting facts and preferences. Stock, lists and the calendar stay in Grev Home and are always read fresh.",
      h("form", { onsubmit: act(async () => { const r = await api("memories/add", { text: text.value, owner: owner.value.trim() || null, kind: kind.value }); say(r.outcome === "kept" ? "Already remembered." : "Remembered."); route(); }) }, field("Remember", text, ".wide"), field("For (GrevID)", owner), field("Kind", kind), h("button.main", {}, "Add")),
      h("div.bar", {}, field("Search", q, ".wide"), h("a.button", { href: "/api/memories?export=1" }, "Export")), h("section.card", {}, list)); draw();
  },
  async devices() {
    const all = await api("devices"), name = h("input", { required: true, maxLength: 40 }), kind = select({}, [["stackchan", "StackChan"], ["grevbot", "GrevBot"], ["other", "Something else"]]), result = h("div");
    const ticks = (d, chosen) => Object.entries(PERMS).map(([k, t]) => h("label.check", {}, h("input", { type: "checkbox", value: k, checked: chosen.includes(k), disabled: d === "grevhome" }), t)), picked = box => [...box.querySelectorAll("input[type=checkbox]:checked")].map(x => x.value);
    show("Devices", "Each device has its own key and may only do what's ticked. GrevDots talk to Grev Home, so they come in through it.",
      h("div.grid", {}, all.map(d => { const box = h("div", {}, ticks(d.kind, d.permissions)); return card(d.name, row("Last heard from", when(d.last_seen)), row("Now", d.enabled ? state("good", "Allowed") : state("bad", "Switched off")), d.robot && row("Can", d.robot.can.join(", ") || "nothing yet"), box,
        d.line && line(d),
        d.kind === "grevhome" ? h("p.dim", {}, "The tablet and its Dots. It always stays connected.") : h("div.bar", {}, h("button", { onclick: act(async () => { await api("devices/change", { id: d.id, permissions: picked(box) }); say("Saved."); }) }, "Save"), h("button", { onclick: act(async () => { await api("devices/change", { id: d.id, enabled: !d.enabled }); route(); }) }, d.enabled ? "Switch off" : "Switch on"), h("a.button", { href: "#try/" + d.id }, "Test"), h("button.danger", { onclick: act(async () => { if (confirm(`Remove ${d.name}? Its key stops working.`)) { await api("devices/remove", { id: d.id }); route(); } }) }, "Remove"))); })),
      card("Add a device", h("form", { onsubmit: act(async e => { const r = await api("devices/add", { name: name.value, kind: kind.value, permissions: picked(e.target) }); result.replaceChildren(h("p", {}, "Added. This key is only shown now, so copy it into the device:"), h("pre", {}, r.key), h("button", { onclick: route }, "I've copied it")); }) }, field("Name", name), field("Kind", kind), ticks("", ["read"]), h("button.main", {}, "Add")), result));
  },
  async try(id) {
    const [m, devices] = [await api("models"), await api("devices")], ready = m.models.filter(x => x.running), out = h("div"), text = h("input", { required: true, maxLength: 2000, placeholder: "Have we got any milk left?" }), as = select({}, [["", "Everything allowed"], ...devices.filter(d => d.kind !== "grevhome").map(d => [d.id, "As " + d.name])], id), how = select({}, [["", "As usual"], ...ready.map(x => ["model:" + x.name, "Only " + x.model]), ...(ready.length > 1 ? [["all", "Compare every model"]] : [])]);
    show("Try it", "A rehearsal: it looks things up for real, but nothing at home is changed.",
      h("form", { onsubmit: act(async () => { const runs = how.value === "all" ? ready.map(x => [x.model, { direct: true, model: x.name }]) : how.value ? [[how.selectedOptions[0].text, { direct: true, model: how.value.slice(6) }]] : [["As usual", {}]]; out.replaceChildren(h("p.empty", {}, "Working…")); const cards = [];
        for (const [name, extra] of runs) { const began = performance.now(), r = await api("ask", { text: text.value, device: as.value, ...extra }), full = await api("requests/" + r.request_id); cards.push(card(name, h("p", {}, r.summary), row("Result", status(r.status)), row("Time", ms(Math.round(performance.now() - began))), steps(full))); out.replaceChildren(h("div.grid", {}, cards)); } }) },
        field("Ask", text, ".wide"), field("As", as), field("How", how), h("button.main", {}, "Rehearse")), out); text.focus();
  },
  async settings() {
    const [s, b] = [await api("settings"), await api("backups")], num = k => h("input", { type: "number", min: 1, value: s[k], name: k }), words = h("input", { type: "checkbox", checked: s.keep_words });
    show("Settings", "", h("div.grid", {},
      card("History and limits", h("form", { onsubmit: act(async e => { const v = { keep_words: words.checked }; for (const i of e.target.querySelectorAll("input[name]")) v[i.name] = +i.value; await api("settings", v); say("Saved."); }) }, field("Keep history for (days)", num("retention_days")), field("Wait for a model (seconds)", num("model_timeout")), field("Wait for the tablet (seconds)", num("tablet_timeout")), field("Requests a minute, each device", num("rate_per_minute")), h("label.check", {}, words, "Keep the words that were said"), h("button.main", {}, "Save")), h("p.dim", {}, "Voice recordings are never kept.")),
      card("Backups", b.backups.length ? b.backups.map(x => row(x.name, `${when(x.at)}, ${(x.size / 1048576).toFixed(1)} MB`)) : h("p.empty", {}, "None yet."), h("button", { onclick: act(async () => { await api("backups/make", {}); say("Backed up and checked."); route(); }) }, "Back up now"), h("p.dim", {}, "One is made each day and the newest seven are kept. restore.sh in /DATA/AppData/GrevMind-Control puts one back.")),
      card("About", row("Version", b.version), row("Requests kept", b.database), row("Signed in", h("button", { onclick: act(async () => { await api("logout", {}); signIn(); }) }, "Sign out")))));
  }
};

function line(d) {
  const address = h("input", { type: "password", autocomplete: "off", placeholder: d.line.set ? "Saved" : "wss://…" }), set = on => act(async () => { if (on && !confirm("StackChan's questions and GrevMind's answers will pass through Xiaozhi's cloud. Turn it on?")) return; await api("devices/line", { id: d.id, on, address: address.value }); setTimeout(route, 1500); });
  return h("div", {}, h("h2", {}, "Its line to Xiaozhi"), row("Now", state({ connected: "good", off: "" }[d.line.state] ?? "warn", { connected: "Connected", connecting: "Connecting", waiting: "Trying again", off: "Off" }[d.line.state])), d.line.why && h("p.dim", {}, d.line.why), h("form", { onsubmit: set(true) }, field("Access address", address, ".wide"), h("button.main", {}, "Turn on"), d.line.on && h("button", { type: "button", onclick: set(false) }, "Turn off")),
    h("p.dim", {}, "What StackChan talks about by itself stays with Xiaozhi and isn't shown here. Only what it asks GrevMind is."));
}
const KIND = { received: "Received", authorised: "Checked what it may do", sent: "Sent to Grev Home", model_started: "Asked the model", model_finished: "The model answered", model_failed: "The model failed", tool: "Used a tool", memory: "Memory", memories: "Used what it remembers", research: "Searched the web", finished: "Finished", reported: "Grev Home reported back", repeated: "Asked again", confirmed: "Someone said yes", needs_confirmation: "Needs a yes", error: "Fault" };
function stepText(e) {
  const d = e.data, extra = { model_started: () => d.model, model_finished: () => [ms(d.ms), d.output_tokens != null && `${d.prompt_tokens} tokens in, ${d.output_tokens} out`, d.chose_tools?.length && "chose " + d.chose_tools.map(c => c.tool).join(", ")].filter(Boolean).join(" · "), tool: () => `${d.tool}${d.changed ? " (changed something)" : ""}`, finished: () => `${(STATUS[d.status] || ["", d.status])[1]} in ${ms(d.ms)}`, received: () => d.device + (d.dry ? ", a rehearsal" : ""), research: () => d.query, memories: () => d.used.map(m => m.text).join("; "), error: () => d.error, model_failed: () => d.error }[e.kind]?.();
  return [KIND[e.kind] || e.kind, extra ? ": " + extra : ""].join("");
}
const steps = r => h("ol.steps", {}, r.events.map(e => h("li" + (/error|failed/.test(e.kind) || e.data.error ? ".bad" : ""), {}, h("time", {}, "+" + ms(Math.round((e.at - r.at) * 1000))), stepText(e), Object.keys(e.data).length && !["received", "authorised", "finished", "reported"].includes(e.kind) ? h("details", {}, h("summary.dim", {}, "Details"), h("pre", {}, JSON.stringify(e.data, null, 2))) : "")));
function request(r, full) {
  const body = h("div"), fill = async () => {
    full = full || await api("requests/" + r.id);
    body.replaceChildren(h("p", {}, full.summary || ""), full.route === "no model" ? h("p.dim", {}, "Answered by GrevMind's own rules: no AI model was used.") : "", full.result?.sources?.length ? card("Sources", full.result.sources.map(s => row(h("a", { href: /^https?:/.test(s.url) ? s.url : "#", rel: "noreferrer", target: "_blank" }, s.title || s.url), s.date || ""))) : "", steps(full),
      h("div.bar", {}, h("button", { onclick: act(async () => { const a = await api("ask", { text: full.text }); say("Rehearsed: nothing was changed."); location.hash = "requests/" + a.request_id; }) }, "Rehearse again"), h("button.danger", { onclick: act(async () => { if (confirm("Delete this from the history? This can't be undone.")) { await api("requests/delete", { id: r.id }); d.remove(); say("Deleted."); } }) }, "Delete")));
  };
  const d = h("details.req", { open: !!full, ontoggle: act(async () => { if (d.open && !body.children.length) await fill(); }) }, h("summary", {}, h("span.words", {}, r.text, h("small", {}, [r.device, r.route === "no model" ? "no model" : r.route, r.dry ? "rehearsal" : ""].filter(Boolean).join(" · "))), status(r.status), h("span.dim", {}, ms(r.ms)), h("span.dim", {}, when(r.at))), body);
  if (full) fill(); return d;
}
let live = null;
async function route() {
  const [name, id] = (location.hash.slice(1) || "overview").split("/"), mine = ++page; live = null;
  for (const a of nav.children) a.toggleAttribute("aria-current", a.hash === "#" + name);
  try { await (views[name] || views.overview)(id && decodeURIComponent(id)); } catch (e) { if (e.message !== "signed out" && mine === page) show("That page didn't load", e.message, h("button", { onclick: route }, "Try again")); }
}
function begin() {
  nav.replaceChildren(...PAGES.map(([k, t]) => h("a", { href: "#" + k }, t))); liveBox.hidden = false; const set = (k, t) => liveBox.replaceChildren(h("i." + k), h("span", {}, t));
  events = new EventSource("/api/live"); events.onopen = () => set("good", "Live"); events.onerror = () => { set("bad", "Reconnecting"); fetch("/api/settings").then(r => r.status === 401 && signIn()).catch(() => {}); };
  let soon; events.onmessage = m => { const e = JSON.parse(m.data); live?.(e); if (e.kind === "finished" && (location.hash.slice(1) || "overview") === "overview") { clearTimeout(soon); soon = setTimeout(route, 800); } };
  route();
}
addEventListener("hashchange", () => { main.focus(); route(); });
fetch("/api/settings").then(r => r.ok ? begin() : signIn()).catch(signIn);
