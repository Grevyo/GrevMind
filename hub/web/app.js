"use strict";
const main = document.querySelector("main"), nav = document.querySelector("nav"), liveBox = document.querySelector(".live");
const PAGES = [["overview", "Overview"], ["live", "Live"], ["requests", "Requests"], ["models", "Models"], ["cs", "CS reviews"], ["voice", "Voice"], ["chat", "Chat"], ["projects", "Projects"], ["memory", "Memory"], ["devices", "Devices"], ["try", "Try it"], ["settings", "Settings"]];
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
// A model's answer, with each block of code set apart. use(path, text) is offered for a whole file it suggests.
// `known` works out which file a block is for when the model forgets to say.
const parts = (said, use, known) => { const all = said.split(/^```/m); return all.map((p, i) => {
  if (i % 2 === 0) return p.trim() ? h("p.said", {}, p.trim()) : "";
  const cut = p.indexOf("\n"), top = (cut < 0 ? p : p.slice(0, cut)).trim(), body = cut < 0 ? "" : p.slice(cut + 1).replace(/\n$/, ""), named = top.match(/path=["']?([^"'\s]+)/)?.[1], first = body.match(/^\s*(?:#|\/\/|--|<!--|\/\*)?\s*path=([\w./-]*\w\.\w{1,8})\s*(?:-->|\*\/)?[ \t]*(?:\n|$)/), inside = first && (!named || named === first[1]) ? first : null, code = inside ? body.slice(inside[0].length) : body, path = named || inside?.[1] || known?.(top, said), whole = i < all.length - 1;
  return h("div.code", {}, h("div.row", {}, h("div.grow.dim", {}, path || top || "code"), h("button", { type: "button", onclick: () => copy(code) }, "Copy"), path && use && whole ? use(path, code + "\n") : ""), h("pre", {}, code)); }); };
// Sends something to a model and adds its words to `a` as they come.
async function listen(path, body, signal, a, draw) {
  const r = await fetch("/api/" + path, { method: "POST", signal, headers: { "Content-Type": "application/json", "X-GrevMind": "1" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work.");
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader(); let left = "", ended;
  for (;;) { const { done, value } = await reader.read(); if (done) break; left += value; const lines = left.split("\n"); left = lines.pop();
    for (const l of lines) { if (!l.startsWith("data: {")) continue; const d = JSON.parse(l.slice(6)); if (d.by) { a.by = d.by; a.given = d.given; } const c = d.choices?.[0]; if (c?.delta?.content) a.content += c.delta.content; if (c?.finish_reason) ended = c.finish_reason; }
    draw(); }
  if (ended === "length") a.note = "It ran out of room. Ask it to carry on."; else if (!ended) a.note = "This was cut off.";
}
// What's different between two versions of a file, a line at a time.
function changes(before, after) {
  const a = before.split("\n"), b = after.split("\n"); let start = 0, end = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  while (end < a.length - start && end < b.length - start && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const x = a.slice(start, a.length - end), y = b.slice(start, b.length - end), out = [];
  if (x.length * y.length > 4e6) out.push(...x.map(l => ["-", l]), ...y.map(l => ["+", l]));
  else { const t = Array.from({ length: x.length + 1 }, () => new Uint16Array(y.length + 1)); for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    let i = 0, j = 0; while (i < x.length || j < y.length) if (i < x.length && j < y.length && x[i] === y[j]) { out.push([" ", x[i++]]); j++; } else if (j >= y.length || (i < x.length && t[i + 1][j] >= t[i][j + 1])) out.push(["-", x[i++]]); else out.push(["+", y[j++]]); }
  const all = [...a.slice(Math.max(0, start - 3), start).map(l => [" ", l]), ...out, ...a.slice(a.length - end, a.length - end + 3).map(l => [" ", l])], plus = out.filter(l => l[0] === "+").length, minus = out.filter(l => l[0] === "-").length;
  return h("div", {}, h("p.dim", {}, plus || minus ? `${plus} line${plus === 1 ? "" : "s"} added, ${minus} taken out.` : "Nothing is different."), h("pre.diff", {}, all.map(([k, l]) => h("div" + (k === "+" ? ".plus" : k === "-" ? ".minus" : ""), {}, k + " " + l))));
}
// Enough Markdown to read a note, with its [[links]] to other notes.
function markdown(text, follow) {
  const line = t => t.split(/(\[\[[^\]\n]+\]\]|`[^`]+`|\*\*[^*]+\*\*)/).map(p => { const l = p.match(/^\[\[([^\]|]+)(?:\|([^\]]*))?\]\]$/); return l ? h("a", { href: "#", onclick: e => { e.preventDefault(); follow(l[1].trim()); } }, l[2] || l[1]) : /^`.+`$/.test(p) ? h("code", {}, p.slice(1, -1)) : /^\*\*.+\*\*$/.test(p) ? h("strong", {}, p.slice(2, -2)) : p; });
  return h("div.note", {}, text.split(/^```/m).map((p, i) => i % 2 ? h("pre", {}, p.slice(p.indexOf("\n") + 1)) : p.split("\n").map(l => /^#+ /.test(l) ? h("h3", {}, line(l.replace(/^#+ /, ""))) : /^\s*[-*] /.test(l) ? h("div.item", {}, "• ", line(l.replace(/^\s*[-*] /, ""))) : l.trim() ? h("p", {}, line(l)) : "")));
}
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
    const more = h("div"); main.append(more); api("cs").then(S => mine === page && more.replaceChildren(card("CS review models", h("p.dim", {}, "These belong to GCSTV and review your matches. They run on the processor, so they never take the place of the model above. ", h("a", { href: "#cs" }, "See their reviews, ask for more, and compare them")), csModels(S)))).catch(() => {});
  },
  async cs(mid) {
    const mine = page, S = await api("cs"); if (mine !== page) return;
    const label = Object.fromEntries(S.matches.map(x => [x.id, csMatch(x)]));
    if (mid) return csRead(mid, S, label[mid] || "A match", mine);
    const busy = h("div"), grid = h("div"), lately = h("div"), draw = s => {
      const now = s.jobs.filter(csBusy), old = s.jobs.filter(j => !csBusy(j)).slice(0, 10), where = j => `${label[j.match] || "Every match"}${j.player_name ? ", " + j.player_name : ""}`;
      busy.replaceChildren(card("Working now", now.length ? now.map(j => csJob(j, s, where(j), () => tick())) : h("p.empty", {}, "Nothing is being reviewed.")));
      grid.replaceChildren(card("Models and matches", csModels(s)));
      lately.replaceChildren(old.length ? card("Lately", old.map(j => row([csTitle(s, j.model), h("div.dim", {}, `${where(j)}, ${CSDEPTH[j.depth].toLowerCase()}`)], j.status === "failed" ? state("bad", j.error || "Failed") : j.status === "cancelled" ? "Stopped" : `Took ${csTime(j.ended - (j.started || j.created))}, ${when(j.ended)}`))) : "");
    };
    let timer; const tick = async () => { clearTimeout(timer); if (mine !== page) return; try { const s = await api("cs"); if (mine === page) draw(s); } catch (e) { if (e.message === "signed out") return; } timer = setTimeout(tick, 5000); };
    draw(S); show("CS reviews", "Which AI model is doing what with your Counter-Strike matches. They're GCSTV's models: the one answering the house isn't changed by anything here.", busy, csAsk(S, label, () => tick()), grid, csResults(S.bench), lately); timer = setTimeout(tick, 5000);
  },
  async voice() {
    const v = await api("voices"), mine = page, line = h("input", { value: "Hello. You've got the dentist on Tuesday at half past three.", maxLength: 300 }), player = h("audio", { controls: true, hidden: true });
    if (v.voices.some(x => x.getting === "getting")) setTimeout(() => mine === page && !v.busy && route(), 3000);
    const name = id => v.voices.find(x => x.id === id)?.name || "Alba";
    const hear = act(async e => { const id = e.currentTarget?.dataset.id || e.target.dataset.id, r = await fetch("/api/voices/try", { method: "POST", headers: { "Content-Type": "application/json", "X-GrevMind": "1" }, body: JSON.stringify({ id, text: line.value }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work."); if (player.src) URL.revokeObjectURL(player.src); player.src = URL.createObjectURL(await r.blob()); player.hidden = false; await player.play().catch(() => {}); });
    const one = x => { const b = h("button", { onclick: hear }, "Hear it"); b.dataset.id = x.id; const getting = x.getting === "getting";
      return h("div.row", {}, h("div.grow", {}, x.name, h("div.dim", {}, x.about, x.getting === "failed" ? ". It didn't download. Try again." : "")), x.id === v.chosen ? state("good", "In use") : "",
        x.ready ? [b, x.id === v.chosen ? "" : h("button.main", { onclick: act(async () => { say("Trying it first…"); await api("voices/use", { id: x.id }); say(`The Dots speak as ${x.name} from now on.`); route(); }) }, "Use this one")] : h("button", { disabled: getting, onclick: act(async () => { await api("voices/get", { id: x.id }); route(); }) }, getting ? "Getting it…" : `Get it (${Math.round(x.size / 1e6)} MB)`),
        x.group === "own" && x.id !== v.chosen ? h("button.danger", { onclick: act(async () => { if (confirm(`Remove ${x.name}? Its recording goes too. This can't be undone.`)) { await api("voices/remove", { id: x.id }); route(); } }) }, "Remove") : ""); };
    const of = g => v.voices.filter(x => x.group === g), [ready, rest] = [of("piper").filter(x => x.ready), of("piper").filter(x => !x.ready)];
    const send = async (id, part, data) => { const r = await fetch(`/api/voices/file?id=${id}&part=${part}`, { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-GrevMind": "1" }, body: data }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "That didn't work."); };
    const add = async (what, kind, agreed, files) => { v.busy = true; try { const { id } = await api("voices/new", { name: what, kind, agreed }); try { for (const [part, data] of files) await send(id, part, data); } catch (e) { await api("voices/remove", { id: "own:" + id }).catch(() => {}); throw e; } say("Trying it. This takes a few seconds."); await api("voices/finish", { id }); say(`${what} is ready. Have a listen.`); route(); } finally { v.busy = false; } };
    const copyName = h("input", { required: true, maxLength: 40 }), rec = h("input", { type: "file", accept: "audio/*,video/mp4", required: true }), ok = h("input", { type: "checkbox", required: true }), pName = h("input", { required: true, maxLength: 40 }), onnx = h("input", { type: "file", accept: ".onnx", required: true }), json = h("input", { type: "file", accept: ".json", required: true });
    show("Voice", "How the Dots sound. Every voice here runs at home, and a new one is used from the next thing a Dot says.",
      v.trouble ? h("p", { role: "alert" }, state("warn", `${v.trouble.why} ${when(v.trouble.at)}.`)) : "",
      h("div.bar", {}, field("What to say when you press Hear it", line, ".wide")), player,
      card("Your own", h("p.dim", {}, v.copying ? "Copied voices sound like the person, but not exactly, and take a second or two longer to start." : ""), of("own").map(one), of("own").length ? "" : h("p.empty", {}, "None yet. Add one below.")),
      of("kokoro").length ? card("Kokoro", of("kokoro").map(one)) : "", card("Piper", h("p.dim", {}, "The quickest to answer."), ready.map(one), rest.length ? h("details", {}, h("summary.dim", {}, `More voices (${rest.length})`), rest.map(one)) : ""),
      v.copying ? card("Copy someone's voice", h("p.dim", {}, "Use a clear recording of 15 to 30 seconds, of only them talking, with no music. A voice note is fine. It stays on GrevZima until you remove the voice."), h("form", { onsubmit: act(async () => { if (!ok.checked) throw new Error("Only add someone's voice if they've said it's OK."); await add(copyName.value, "copy", true, [["wav", await asWav(rec.files[0])]]); }) }, field("Name", copyName), field("Recording", rec), h("label.check", {}, ok, "They've said it's OK to copy their voice for this"), h("button.main", {}, "Add it"))) : "",
      card("Add a Piper voice", h("p.dim", {}, "For a voice someone has trained or shared for Piper. It comes as two files. Only add ones from people you trust."), h("form", { onsubmit: act(async () => { if (onnx.files[0].size > 150e6) throw new Error("That file's too big."); await add(pName.value, "piper", false, [["json", json.files[0]], ["onnx", onnx.files[0]]]); }) }, field("Name", pName), field("The .onnx file", onnx), field("The .onnx.json file", json), h("button.main", {}, "Add it"))));
  },
  async chat() {
    const m = await api("models"), log = h("div"), text = h("textarea", { required: true, rows: 4, maxLength: 14000, placeholder: "Write a Python script that renames my photos by date" }), send = h("button.main", {}, "Send"), stop = h("button", { type: "button", hidden: true, onclick: () => halt?.abort() }, "Stop");
    const now = m.models.find(x => x.name === m.chosen); let halt;
    const draw = () => log.replaceChildren(...talk.map(t => h("section.card" + (t.role === "user" ? ".me" : ""), {}, h("h2", {}, t.role === "user" ? "You" : t.by || "GrevMind"), t.role === "user" ? h("p.said", {}, t.content) : t.content ? parts(t.content) : h("p.dim", {}, "Thinking…"), t.note ? h("p.dim", {}, t.note) : "")));
    const ask = async () => {
      const mineNow = page; talk.push({ role: "user", content: text.value }); const sent = talk.filter(t => t.content).map(({ role, content }) => ({ role, content })), a = { role: "assistant", content: "" }; talk.push(a); text.value = ""; stop.hidden = false; draw(); halt = new AbortController();
      try {
        await listen("chat", { messages: sent }, halt.signal, a, () => { if (mineNow === page) draw(); });
      } catch (e) { a.note = e.name === "AbortError" ? "Stopped." : e.message; } finally { stop.hidden = true; if (mineNow === page) draw(); }
    };
    show("Chat", "Talk straight to the model, for code and general questions. It knows nothing about the house and can't change anything.",
      h("p.dim", {}, "In use: ", now?.model || m.chosen, now?.running ? "" : " (still loading, so answers wait for it)", ". ", h("a", { href: "#models" }, "Change it"), ". Nothing here is kept, and the tablet and Dots wait their turn while it's writing."),
      log, h("form", { onsubmit: act(ask) }, field("Message", text, ".wide"), send, stop, h("button", { type: "button", onclick: () => { halt?.abort(); talk.length = 0; draw(); } }, "Start again")));
    text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!send.disabled) text.form.requestSubmit(send); } }); draw(); text.focus();
  },
  async projects(id) {
    if (id) return project(id);
    const { projects: all } = await api("projects"), m = await api("models"), name = h("input", { required: true, maxLength: 80, placeholder: "GrevDots firmware" }), about = h("input", { maxLength: 1000, placeholder: "What it is, in a sentence" }), kinds = modelChoice(m, m.models.some(x => x.name === "nanbeige") ? "nanbeige" : "");
    show("Projects", "Files, notes and chats that stay together, for working on something with the AI. It knows nothing about the house, and it can't change a file until you say so.",
      h("form", { onsubmit: act(async () => { const r = await api("projects/save", { name: name.value, about: about.value, model: kinds.value }); location.hash = "projects/" + r.id; }) }, field("New project", name), field("About", about, ".wide"), field("Model", kinds), h("button.main", {}, "Create")),
      all.length ? h("div.grid", {}, all.map(p => card(p.name, p.about ? h("p", {}, p.about) : "", h("p.dim", {}, `${p.files} file${p.files === 1 ? "" : "s"}, ${p.notes} note${p.notes === 1 ? "" : "s"}. Changed ${when(p.updated)}.`), h("a.button", { href: "#projects/" + p.id }, "Open")))) : h("p.empty", {}, "No projects yet. Name one above to start."));
  },
  async memory() {
    const got = await api("memories"), all = got.memories, list = h("div"), q = h("input", { type: "search", oninput: () => draw() }), text = h("input", { required: true, maxLength: 400 }), owner = h("input", { placeholder: "Everyone" }), kind = select({}, [["fact", "Fact"], ["preference", "Preference"], ["dietary", "Food or allergy"], ["routine", "Routine"], ["device", "Device"]]);
    const draw = () => { const found = all.filter(m => (m.text + m.owner + m.kind).toLowerCase().includes(q.value.toLowerCase())); list.replaceChildren(...(found.length ? found.map(m => { const line = h("div.row", {}, h("div.grow", {}, m.text, h("div.dim", {}, [m.owner === "family" ? "The household" : "Only " + m.owner, m.kind, m.inferred ? "worked out, not told" : m.source, "changed " + when(m.updated), "last used " + when(m.last_used)].join(" · ")),
        m.linked.length ? h("div.dim", {}, "Goes with: ", m.linked.map(id => all.find(x => x.id === id)?.text).filter(Boolean).join("; ")) : "",
        m.before.length ? h("details", {}, h("summary.dim", {}, `What it said before (${m.before.length})`), m.before.map(o => h("div.row", {}, h("div.grow", {}, o.text, h("div.dim", {}, when(o.updated))), h("button", { onclick: act(async () => { await api("memories/restore", { id: m.id, before: o.id }); say("Put back."); route(); }) }, "Put back")))) : ""),
      h("button", { onclick: () => { const v = h("input", { value: m.text, maxLength: 400 }); line.replaceChildren(h("form.grow", { onsubmit: act(async () => { await api("memories/correct", { id: m.id, text: v.value }); say("Corrected."); route(); }) }, field("What's right", v, ".wide"), h("button.main", {}, "Save"), h("button", { type: "button", onclick: route }, "Cancel"))); v.focus(); } }, "Correct"),
      h("button.danger", { onclick: act(async () => { if (confirm(`Forget "${m.text}"? Its history and the requests that said it go too. This can't be undone, though a backup from the last week may still have it.`)) { await api("memories/forget", { id: m.id }); say("Forgotten."); route(); } }) }, "Forget")); return line; }) : [h("p.empty", {}, all.length ? "Nothing matches." : "Nothing is remembered yet. Say “remember that…” to a Dot, or add something here.")])); };
    show("Memory", "Lasting facts and preferences. Stock, lists and the calendar stay in Grev Home and are always read fresh.",
      h("form", { onsubmit: act(async () => { const r = await api("memories/add", { text: text.value, owner: owner.value.trim() || null, kind: kind.value }); say(r.outcome === "kept" ? "Already remembered." : "Remembered."); route(); }) }, field("Remember", text, ".wide"), field("For (GrevID)", owner), field("Kind", kind), h("button.main", {}, "Add")),
      got.waiting.length ? card("Shall I remember these?", h("p.dim", {}, "Said in passing. None of them is used unless you say yes."), got.waiting.map(w => h("div.row", {}, h("div.grow", {}, w.text, h("div.dim", {}, [w.owner === "family" ? "The household" : "Only " + w.owner, w.source, when(w.at)].join(" · ")), w.replaces ? h("div.dim", {}, "Would replace: " + w.replaces) : ""),
        h("button.main", { onclick: act(async () => { await api("memories/decide", { id: w.id, yes: true }); say("Remembered."); route(); }) }, "Yes"), h("button", { onclick: act(async () => { await api("memories/decide", { id: w.id, yes: false }); say("I won't ask about that again."); route(); }) }, "No")))) : "",
      h("div.bar", {}, field("Search", q, ".wide"), h("a.button", { href: "/api/memories?export=1" }, "Export")), h("section.card", {}, list),
      card("How it's used", [["memory_use", got.use, "Use memories when answering"], ["memory_learn", got.learn, "Suggest things said in passing, for you to agree to"]].map(([k, on, t]) => h("label.check", {}, h("input", { type: "checkbox", checked: on, onchange: act(async e => { await api("settings", { [k]: e.target.checked }); say("Saved."); }) }), t)))); draw();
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

// Any recording the browser can play, as 30 seconds of plain mono sound.
async function asWav(file) {
  if (file.size > 60e6) throw new Error("That file's too big. 30 seconds is plenty.");
  const rate = 24000, quiet = new OfflineAudioContext(1, 1, rate); let got; try { got = await quiet.decodeAudioData(await file.arrayBuffer()); } catch { throw new Error("I can't open that recording. Try an MP3, M4A or WAV."); }
  const n = Math.min(got.length, rate * 30), x = new Float32Array(n); for (let c = 0; c < got.numberOfChannels; c++) { const d = got.getChannelData(c); for (let i = 0; i < n; i++) x[i] += d[i] / got.numberOfChannels; }
  const b = new DataView(new ArrayBuffer(44 + n * 2)), put = (at, t) => [...t].forEach((c, i) => b.setUint8(at + i, c.charCodeAt(0)));
  put(0, "RIFF"); b.setUint32(4, 36 + n * 2, true); put(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true); b.setUint32(24, rate, true); b.setUint32(28, rate * 2, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); put(36, "data"); b.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) b.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x[i])) * 32767, true);
  return b.buffer;
}
const modelChoice = (m, chosen) => select({}, [["", "Same as the house"], ...m.models.filter(x => x.swap).map(x => [x.name, x.model])], chosen || "");
const open = {};  // for each project: the files ticked, and the chat that's showing. Only in this tab
async function project(id) {
  const mine = page, at = open[id] ||= { ticked: new Set() }, models = await api("models"), label = n => models.models.find(x => x.name === n)?.model || n;
  let p = await api("projects/" + id), talked = [], halt, busy = false;
  const side = h("div"), panel = h("div"), log = h("div"), top = h("div"), given = h("p.dim", { role: "status" });
  const text = h("textarea", { required: true, rows: 4, maxLength: 8000, placeholder: "What would you like to do?" }), send = h("button.main", {}, "Send"), stop = h("button", { type: "button", hidden: true, onclick: () => halt?.abort() }, "Stop");
  const again = async () => { p = await api("projects/" + id); if (mine !== page) return; for (const f of at.ticked) if (!p.files.some(x => x.path === f)) at.ticked.delete(f); drawTop(); drawSide(); };
  const post = (what, body = {}) => api("projects/" + what, { project: id, ...body });
  const newChat = () => { at.chat = "c-" + Array.from(crypto.getRandomValues(new Uint8Array(6)), x => x.toString(16).padStart(2, "0")).join(""); talked = []; drawTalk(); };
  const drawTop = () => {
    const want = p.model || models.chosen, on = p.held === want, here = p.states[want] === "loaded", swap = p.model && p.model !== models.chosen;
    top.replaceChildren(h("div.bar", {}, on ? state(here ? "good" : "warn", here ? `${label(want)} is ready` : `Loading ${label(want)}…`) : state("", `${label(want)} isn't loaded`), swap ? on ? h("button", { onclick: act(async () => { await post("finish"); say("The house has its own model back in about half a minute."); await again(); }) }, "Finish working") : h("button.main", { onclick: act(async () => { await post("start"); await again(); }) }, "Start working") : ""),
      p.trouble ? h("p", {}, state("bad", p.trouble)) : "", swap ? h("p.dim", {}, "While you work, this model has the main graphics card, and the tablet and Dots are answered more slowly by the backup. It all goes back 15 minutes after your last message, or when you finish.") : "");
    if (on && !here && !p.trouble) setTimeout(() => mine === page && again().catch(() => {}), 3000);
  };
  const kb = n => n < 1000 ? n + " letters" : Math.round(n / 1000) + " KB";
  const listed = f => h("div.row", {}, h("label.check.grow", {}, h("input", { type: "checkbox", checked: at.ticked.has(f.path), "aria-label": "Show the AI " + f.path, onchange: e => { e.target.checked ? at.ticked.add(f.path) : at.ticked.delete(f.path); } }), h("span.grow", {}, f.path, h("span.dim", {}, " " + kb(f.size)))), h("button", { onclick: act(() => look(f.path)) }, "Open"));
  const drawSide = () => {
    const files = p.files.filter(f => !f.path.startsWith("notes/")), notes = p.files.filter(f => f.path.startsWith("notes/")), pick = h("input", { type: "file", multiple: true, hidden: true, onchange: act(e => add([...e.target.files])) }), folder = h("input", { type: "file", multiple: true, hidden: true, onchange: act(e => add([...e.target.files])) }); folder.webkitdirectory = true;
    side.replaceChildren(card("Files", h("p.dim", {}, "Tick the ones the AI should read. About 250 lines fit at once."), files.length ? files.map(listed) : h("p.empty", {}, "None yet."), h("div.bar", {}, pick, folder, h("button", { onclick: () => pick.click() }, "Add files"), h("button", { onclick: () => folder.click() }, "Add a folder"), h("button", { onclick: () => edit("", "") }, "Write one"))),
      card("Notes", h("p.dim", {}, "What's worth knowing about this project. The AI finds the ones that fit by itself."), notes.length ? notes.map(f => h("div.row", {}, h("div.grow", {}, f.path.slice(6).replace(/\.md$/, "")), h("button", { onclick: act(() => look(f.path)) }, "Read"))) : h("p.empty", {}, "None yet. After a chat, ask for them to be updated."),
        p.check.length ? h("details", {}, h("summary.dim", {}, `${p.check.length} thing${p.check.length === 1 ? "" : "s"} to tidy`), p.check.map(c => h("div.row", {}, h("div.grow", {}, `${c.page} ${c.what}`)))) : "", h("div.bar", {}, h("button", { onclick: act(() => ask(true)) }, "Update from this chat"), h("button", { onclick: () => edit("notes/", "") }, "Write one"))),
      card("Chats", p.chats.length ? p.chats.map(c => h("div.row", {}, h("div.grow", {}, c.first, h("div.dim", {}, when(c.at))), c.chat === at.chat ? h("span.dim", {}, "Showing") : h("button", { onclick: act(async () => { if (busy) return say("Let it finish first."); at.chat = c.chat; await loadTalk(); drawSide(); }) }, "Open"), h("button.danger", { "aria-label": "Delete chat: " + c.first, onclick: act(async () => { if (confirm("Delete this chat? This can't be undone.")) { await post("forget", { chat: c.chat }); if (c.chat === at.chat) newChat(); await again(); } }) }, "Delete"))) : h("p.empty", {}, "None yet.")), settings());
  };
  const settings = () => { const name = h("input", { value: p.name, required: true, maxLength: 80 }), about = h("textarea", { value: p.about, rows: 2, maxLength: 1000 }), rules = h("textarea", { value: p.rules, rows: 3, maxLength: 1000, placeholder: "Python 3.11. Keep functions short." }), kinds = modelChoice(models, p.model);
    return h("details.card", {}, h("summary", {}, "Project settings"), h("form", { onsubmit: act(async () => { await post("save", { name: name.value, about: about.value, rules: rules.value, model: kinds.value }); say("Saved."); route(); }) }, field("Name", name, ".wide"), field("What it is", about, ".wide"), field("How to work on it", rules, ".wide"), field("Model", kinds), h("button.main", {}, "Save")),
      h("div.bar", {}, h("a.button", { href: `/api/projects/${id}/export` }, "Download it all"), h("button.danger", { onclick: act(async () => { if (confirm(`Remove ${p.name}, with all its files, notes and chats? This can't be undone.`)) { await post("remove"); location.hash = "projects"; } }) }, "Remove project"))); };
  const add = async files => {
    const skip = /(^|\/)(\.git|node_modules|bin|obj|dist|build|__pycache__|\.venv|venv)\//, private_ = /(^|\/)(\.env(\..*)?|id_[a-z0-9]+|.*\.(pem|key|pfx|p12|kdbx))$/i; let done = 0; const left = [];
    for (const f of files) { const path = (f.webkitRelativePath || f.name); if (skip.test("/" + path)) continue; if (private_.test(path)) { left.push(path + " (may hold keys)"); continue; }
      if (f.size > 400000) { left.push(path + " (too big)"); continue; }
      const body = await f.text(); if (body.includes("\0") || body.includes("\ufffd")) { left.push(path + " (not text)"); continue; }
      try { await post("write", { path, text: body }); done++; } catch (e) { left.push(`${path} (${e.message})`); } }
    say(`Added ${done} file${done === 1 ? "" : "s"}.${left.length ? ` Left out ${left.length}.` : ""}`); await again(); if (left.length) panel.replaceChildren(card("Left out", left.slice(0, 40).map(l => row(l, "")), h("button", { onclick: () => panel.replaceChildren() }, "Close")));
  };
  const look = async path => {
    const f = await api(`projects/${id}/file?path=${encodeURIComponent(path)}`), note = path.startsWith("notes/");
    panel.replaceChildren(card(path, note ? markdown(f.text, n => { const to = p.files.find(x => x.path.toLowerCase() === `notes/${n.toLowerCase()}.md`); to ? look(to.path).catch(e => say(e.message)) : edit(`notes/${n}.md`, `# ${n}\n`); }) : h("pre", {}, f.text),
      h("div.bar", {}, h("button.main", { onclick: () => edit(path, f.text) }, "Edit"), h("button", { onclick: () => copy(f.text) }, "Copy"), f.earlier.length ? h("button", { onclick: act(async () => { const r = await post("undo", { path }); say(r.outcome === "removed" ? "It wasn't there before, so it's gone." : "Undone."); await again(); r.outcome === "removed" ? panel.replaceChildren() : await look(path); }) }, "Undo last change") : "", h("button.danger", { onclick: act(async () => { if (confirm(`Delete ${path}?`)) { await post("delete", { path }); panel.replaceChildren(card("Deleted", row(path, h("button", { onclick: act(async () => { await post("undo", { path }); await again(); await look(path); }) }, "Put it back")))); await again(); } }) }, "Delete"), h("button", { onclick: () => panel.replaceChildren() }, "Close")),
      f.earlier.length ? h("details", {}, h("summary.dim", {}, `Changes (${f.earlier.length})`), f.earlier.map(e => h("div.row", {}, h("div.grow", {}, e.why, h("div.dim", {}, when(e.at))), h("button", { onclick: act(async () => { const r = await post("undo", { path, seq: e.seq }); say("Put back as it was."); await again(); r.outcome === "removed" ? panel.replaceChildren() : await look(path); }) }, "Go back to before this")))) : ""));
    panel.scrollIntoView({ block: "nearest" });
  };
  const edit = (path, was) => { const name = h("input", { value: path, required: true, maxLength: 200, placeholder: "tools/rename.py" }), body = h("textarea", { value: was, rows: 18, spellcheck: path.startsWith("notes/") }); body.classList.add("mono");
    panel.replaceChildren(card(was ? "Edit" : "Write", h("form", { onsubmit: act(async () => { const to = name.value.startsWith("notes/") && !/\.\w+$/.test(name.value) ? name.value + ".md" : name.value; if (to !== path && p.files.some(f => f.path === to) && !confirm(`There's already a ${to}. Replace it?`)) return; const r = await post("write", { path: to, text: body.value }); say("Saved."); await again(); await look(r.path); }) }, field("Path", name, ".wide"), field("Text", body, ".wide"), h("button.main", {}, "Save"), h("button", { type: "button", onclick: () => panel.replaceChildren() }, "Cancel")))); body.focus(); panel.scrollIntoView({ block: "nearest" }); };
  const use = (path, code) => h("button.main", { type: "button", onclick: act(async () => {
    const was = p.files.some(f => f.path === path) ? (await api(`projects/${id}/file?path=${encodeURIComponent(path)}`)).text : null, short = was && code.length < was.length * 0.6;
    panel.replaceChildren(card(was == null ? `Add ${path}?` : `Change ${path}?`, short ? h("p", {}, state("warn", "This is much shorter than what's there. The AI may have left some of it out.")) : "", changes(was ?? "", code),
      h("div.bar", {}, h("button.main", { onclick: act(async () => { const r = await post("write", { path, text: code, suggested: true }); say("Saved. You can undo it."); await again(); await look(r.path); }) }, "Apply"), h("button", { onclick: () => panel.replaceChildren() }, "Leave it")))); panel.scrollIntoView({ block: "nearest" }); }) }, "Review");
  // Only when it's plain: one project file is named in the answer, and the code is in that file's language.
  const known = (top, said) => { const kinds = { python: "py", py: "py", javascript: "js", js: "js", typescript: "ts", ts: "ts", html: "html", css: "css", json: "json", yaml: "ya?ml", bash: "sh", sh: "sh", cpp: "(cpp|h|hpp|ino)", c: "(c|h)", csharp: "cs", cs: "cs", markdown: "md", sql: "sql", powershell: "ps1" }, end = kinds[top.toLowerCase()]; if (!end) return;
    const named = p.files.filter(f => new RegExp(`\\.${end}$`, "i").test(f.path) && (said.includes(f.path) || said.includes(f.path.split("/").at(-1)))); return named.length === 1 && said.split(/^```/m).length === 3 ? named[0].path : undefined; };
  const drawTalk = () => log.replaceChildren(...(talked.length ? talked.map(t => h("section.card" + (t.role === "user" ? ".me" : ""), {}, h("h2", {}, t.role === "user" ? "You" : t.by || "The AI"), t.role === "user" ? h("p.said", {}, t.content) : t.content ? parts(t.content, use, known) : h("p.dim", {}, "Reading…"), t.note ? h("p.dim", {}, t.note) : "")) : [h("p.empty", {}, "Ask about your files, or for something new. Code this small a model writes needs checking before you rely on it.")]));
  const loadTalk = async () => { talked = (await api(`projects/${id}/talk?chat=${at.chat}`)).map(t => ({ role: t.role, content: t.text, by: t.model })); drawTalk(); };
  const ask = async notes => {
    if (busy) return say("Let it finish first."); if (notes && !talked.length && !at.ticked.size) return say("Chat first, or tick a file to make notes from.");
    const body = { chat: at.chat, text: text.value, files: [...at.ticked], notes: !!notes }, a = { role: "assistant", content: "" }; talked.push({ role: "user", content: notes ? "Update the notes" : text.value }, a); if (!notes) text.value = ""; busy = true; stop.hidden = false; halt = new AbortController(); drawTalk(); given.textContent = "";
    try { await listen("projects/ask", { project: id, ...body }, halt.signal, a, () => { if (mine !== page) return; const g = a.given; if (g) given.textContent = [g.read.length && "Read " + g.read.join(", "), g.part.length && "only part of " + g.part.join(", "), g.left.length && "no room for " + g.left.join(", ")].filter(Boolean).join("; ") + (g.read.length + g.part.length + g.left.length ? "." : ""); drawTalk(); }); }
    catch (e) { a.note = e.name === "AbortError" ? "Stopped." : e.message; } finally { busy = false; stop.hidden = true; if (mine === page) { drawTalk(); await again().catch(() => {}); } }
  };
  show(p.name, p.about, h("p", {}, h("a", { href: "#projects" }, "All projects")), top, h("div.work", {}, side, h("div", {}, panel, log, given, h("form", { onsubmit: act(() => ask()) }, field("Message", text, ".wide"), send, stop, h("button", { type: "button", onclick: () => busy ? say("Let it finish first.") : (newChat(), drawSide()) }, "New chat")))));
  text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) text.form.requestSubmit(send); } });
  at.chat ? await loadTalk() : p.chats.length ? (at.chat = p.chats[0].chat, await loadTalk()) : newChat(); drawTop(); drawSide();
}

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
// ---- CS reviews: what GCSTV's models are doing, asked through GrevMind
const CSDEPTH = { quick: "Quick", standard: "Standard", deep: "In depth" }, csBusy = j => j.status === "waiting" || j.status === "running";
const csMatch = x => `${x.map_title} ${x.score_a}–${x.score_b}`, csTitle = (S, id) => S.models.find(x => x.id === id)?.title || id;
const csTime = s => s < 90 ? Math.round(s) + " s" : s < 5400 ? Math.round(s / 60) + " min" : (s / 3600).toFixed(1) + " h", csSay = (t, names) => (t || "").replace(/\{(\d{17})\}/g, (_, s) => names[s] || "a player");
const csJob = (j, S, where, then) => h("div.row", {}, h("div.grow", {}, csTitle(S, j.model), h("div.dim", {}, `${where}, ${CSDEPTH[j.depth].toLowerCase()}. ${j.stage || "In line"}`)), h("div.end", {}, j.status === "running" ? state("good", Math.round(100 * j.progress) + "%") : state("warn", "Waiting")), h("button", { onclick: act(async () => { await api("cs/stop", { id: j.id }); then(); }) }, "Stop"));
function csModels(S) {
  const now = x => x.status === "working" ? state("good", "Reviewing now") : x.waiting ? state("warn", `${x.waiting} waiting`) : x.status === "off" ? state("", "Needs a free key") : state("", "Ready"), loaded = x => x.place === "p2000" && S.cards?.p2000?.model ? `Now ${S.titles[S.cards.p2000.model] || S.cards.p2000.model}. ` : "";
  return h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, ["Model", "Runs on", "Now", "Test score"].map((t, i) => h(i === 3 ? "th.n" : "th", {}, t)), S.matches.map(g => h("th", {}, h("a", { href: "#cs/" + g.id }, csMatch(g)))))),
    h("tbody", {}, S.models.filter(x => x.id !== "auto").map(x => h("tr", {}, h("td", {}, x.title, h("div.dim", {}, loaded(x), x.about)), h("td", {}, x.runs), h("td", {}, now(x)), h("td.n", {}, x.quality ?? "–", x.tested && x.tested < S.bench.situations ? h("div.dim", {}, `${x.tested} of ${S.bench.situations}`) : ""),
      S.matches.map(g => { const d = g.done[x.id]; return h("td", {}, d ? Object.entries(d).map(([k, v]) => h("div", {}, h("a", { href: "#cs/" + g.id }, CSDEPTH[k]), h("div.dim", {}, k === "quick" ? "Match only" : `${v.n} of ${g.players + 1} parts`))) : "–"); }))))));
}
function csAsk(S, label, then, only) {
  const what = select({}, only ? [[only.id, "The whole match"], ...only.people] : [["all", `All ${S.matches.length} matches`], ...S.matches.map(g => [g.id, label[g.id]])]), depth = select({}, Object.entries(S.depths).map(([k, v]) => [k, `${v[0]}: ${v[1]}`]), S.default.depth), told = h("p.dim"), go = h("button.main", {}, "Start");
  const boxes = S.models.filter(x => x.status !== "off").map(x => [x, h("input", { type: "checkbox", checked: S.default.models.includes(x.id) })]);
  const parts = () => only ? (what.value === only.id ? (depth.value === "quick" ? 1 : only.people.length + 1) : 1) : S.matches.filter(g => what.value === "all" || g.id === what.value).reduce((n, g) => n + (depth.value === "quick" ? 1 : g.players + 1), 0);
  const work = () => { const on = boxes.filter(([, b]) => b.checked).map(([x]) => x), cpu = on.filter(x => x.place === "cpu"), sum = cpu.reduce((n, x) => n + (x.secs[depth.value] || 0) * parts(), 0); go.disabled = !on.length; told.textContent = !on.length ? "Tick at least one model." : sum ? `About ${csTime(sum)} on the processor${cpu.length > 1 ? ", one model after another" : ""}.` : ""; };
  const form = h("form", { onchange: work, onsubmit: act(async () => { const models = boxes.filter(([, b]) => b.checked).map(([x]) => x.id), one = only && what.value !== only.id;
    for (const g of what.value === "all" ? S.matches : [{ id: only ? only.id : what.value }]) await api("cs/ask", { what: one ? "player" : "match", match: g.id, ...(one ? { player: what.value } : {}), models, depth: depth.value }); say("Asked. It carries on if you leave this page."); then(); }) },
    field("What to review", what), field("How in depth", depth, ".wide"), h("div.grid.picks", {}, boxes.map(([x, b]) => h("label.check", {}, b, h("span", {}, x.title)))), go);
  work(); return card("Ask for a review", form, told);
}
function csResults(b) {
  if (!b?.models?.length) return "";
  return card("Test results", h("p.dim", {}, `${b.situations} real situations from your matches, the same for every model. Quality is out of 100: ${b.scoring}`), h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Model"), b.columns.map((c, i) => h(i ? "th.n" : "th", { title: c[2] || "" }, c[1])))),
    h("tbody", {}, b.models.map(x => h("tr", {}, h("td", {}, x.title, x.situations < b.situations ? h("div.dim", {}, `${x.situations} of ${b.situations} done`) : ""), b.columns.map((c, i) => h(i ? "td.n" : "td", {}, x[c[0]] ?? "–"))))))), b.notes.map(n => h("p.dim", {}, n)));
}
async function csRead(mid, S, title, mine) {
  const key = r => r.coach + "|" + r.depth, name = r => r.title + (r.depth === "standard" ? "" : ", " + CSDEPTH[r.depth].toLowerCase()), at = open["cs" + mid] ||= { on: null }, jobs = h("div"), body = h("div"); let last = "", o;
  const point = (q, d) => h("div.row", {}, h("div.grow", {}, csSay(d.evidence[q.fact].text, o.names).replace(/^./, c => c.toUpperCase()) + ".", q.advice ? h("div.dim", {}, "Next time: " + q.advice) : ""));
  const one = r => { const d = r.data, part = (t, k) => d[k]?.length ? [h("h3", {}, t), d[k].map(q => point(q, d))] : ""; return h("section.card.note", {}, h("h2", {}, name(r)), d.summary ? h("p", {}, csSay(d.summary, o.names)) : h("p.dim", {}, "Its summary was left out, because the facts didn't back it."), part("Strengths", "strengths"), part("Where to improve", "mistakes"), part("What mattered", "points"), d.drills?.length ? [h("h3", {}, "Practise"), d.drills.map(k => h("p", {}, o.drills[k]?.title || k))] : "", h("p.dim", {}, `${r.data.timing?.seconds ? csTime(r.data.timing.seconds) + ", " : ""}${when(r.created)}`)); };
  const draw = () => {
    const kinds = [...new Map(o.reviews.map(r => [key(r), r])).values()]; if (!at.on && kinds.length) at.on = new Set(kinds.map(key)); const people = [...new Set(o.reviews.filter(r => r.kind === "player").map(r => r.steamid))], groups = [["The match", o.reviews.filter(r => r.kind === "match")], ...people.map(s => [o.names[s] || "A player", o.reviews.filter(r => r.steamid === s)])];
    jobs.replaceChildren(...(o.jobs.length ? [card("Working now", o.jobs.map(j => csBusy(j) ? csJob(j, S, j.target.split(":")[2] ? "One player" : "The whole match", load) : row(j.title, state("bad", j.error || "Failed"))))] : []));
    body.replaceChildren(...(kinds.length ? [card("Compare", h("div.bar", {}, kinds.map(r => { const b = h("input", { type: "checkbox", checked: at.on.has(key(r)) }); b.onchange = () => { b.checked ? at.on.add(key(r)) : at.on.delete(key(r)); draw(); }; return h("label.check", {}, b, name(r)); }))), ...groups.map(([t, rs]) => [t, rs.filter(r => at.on.has(key(r)))]).filter(x => x[1].length).map(([t, rs]) => { const e = h("details.req", { open: at[t] ?? t === "The match" }, h("summary", {}, h("b", {}, t), h("span.dim", {}, `${rs.length} ${rs.length === 1 ? "review" : "reviews"}`)), h("div.scroll", {}, h("div.side", {}, rs.map(one)))); e.ontoggle = () => at[t] = e.open; return e; })] : [h("p.empty", {}, "No model has reviewed this match yet.")]));
  };
  let timer; const load = async () => { clearTimeout(timer); if (mine !== page) return; const got = await api("cs/match/" + mid), now = JSON.stringify(got); if (mine !== page) return; if (now !== last) { last = now; o = got; draw(); } timer = setTimeout(() => load().catch(() => {}), got.jobs.some(csBusy) ? 5000 : 20000); };
  const g = S.matches.find(x => x.id === mid); await load(); if (mine !== page) return;
  show(title, "Every model reads the same recorded facts. Watch the moments themselves in GCSTV.", h("p", {}, h("a", { href: "#cs" }, "All models and matches"), " · ", h("a", { href: `https://gcstv.grev.dad/#/match/${mid}?to=coach`, target: "_blank", rel: "noopener" }, "Open it in GCSTV")), jobs, g ? csAsk(S, { [mid]: title }, load, { id: mid, people: g.people || [] }) : "", body);
}

// After an update, a page that's still open is the old one. It says so rather than reloading over something half typed.
let loaded;
async function newer() {
  const now = await fetch("/app.js", { cache: "no-store" }).then(r => r.ok ? r.text() : null).catch(() => null); if (!now) return;
  loaded ??= now; if (now !== loaded && !document.querySelector(".newer")) document.querySelector("header").after(h("p.newer", { role: "alert" }, "GrevMind has been updated. ", h("button.main", { onclick: () => location.reload() }, "Refresh")));
}
async function route() {
  const [name, id] = (location.hash.slice(1) || "overview").split("/"), mine = ++page; live = null;
  for (const a of nav.children) a.toggleAttribute("aria-current", a.hash === "#" + name);
  try { await (views[name] || views.overview)(id && decodeURIComponent(id)); } catch (e) { if (e.message !== "signed out" && mine === page) show("That page didn't load", e.message, h("button", { onclick: route }, "Try again")); }
}
function begin() {
  nav.replaceChildren(...PAGES.map(([k, t]) => h("a", { href: "#" + k }, t))); liveBox.hidden = false; const set = (k, t) => liveBox.replaceChildren(h("i." + k), h("span", {}, t));
  events = new EventSource("/api/live"); events.onopen = () => { set("good", "Live"); newer(); }; events.onerror = () => { set("bad", "Reconnecting"); fetch("/api/settings").then(r => r.status === 401 && signIn()).catch(() => {}); };
  let soon; events.onmessage = m => { const e = JSON.parse(m.data); live?.(e); if (e.kind === "finished" && (location.hash.slice(1) || "overview") === "overview") { clearTimeout(soon); soon = setTimeout(route, 800); } };
  route();
}
addEventListener("hashchange", () => { main.focus(); route(); });
fetch("/api/settings").then(r => r.ok ? begin() : signIn()).catch(signIn);
