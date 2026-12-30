// Inventory web app: one page per real project (a project groups its repos), plus Problems, Renewals and Accounts.
"use strict";
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
// Only web links become clickable: a javascript: URL in an entry would run in the page.
const safeUrl = u => /^https?:\/\//i.test(String(u || "")) ? esc(u) : "#";
const store = {get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } },
               set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }};

const STATUS = {"live": ["ok", "Live"], "in-progress": ["run", "In progress"], "paused": ["warn", "Paused"], "stopped": ["idle", "Stopped"], "archived": ["idle", "Archived"]};
const LINK_KIND = {"prod": "Website", "staging": "Test version", "admin": "Admin", "console": "Console", "store": "Store", "repo": "Code",
  "docs": "Docs", "analytics": "Analytics", "other": "Other"};
const SEV = {"bad": "Broken", "warn": "To check", "info": "Info"};
const TYPE_LABEL = {domain: "Domain", tls: "Certificate", subscription: "Subscription", hosting: "Hosting", key: "API key", "api-key": "API key", account: "Account"};

const CONF = window.INVENTORY || {};
let DATA = null;
const state = {q: "", problems: false, sev: "bad", rtype: "all", src: store.get("inv-src", false), hideArchived: store.get("inv-hide-archived", false)};
const shown = p => !state.hideArchived || p.status !== "archived";

const host = u => { try { return new URL(u).host; } catch (e) { return u; } };
const ago = iso => {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400 * 2) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
};
const fmtDate = iso => { if (!iso) return ""; const t = new Date(/T/.test(iso) ? iso : iso + "T00:00:00Z"); return isNaN(t) ? iso : t.toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"}); };
const daysTo = iso => { if (!iso) return null; const t = new Date(/T/.test(iso) ? iso : iso + "T00:00:00Z"); return isNaN(t) ? null : Math.floor((t - Date.now()) / 86400000); };
const live = f => f.sev !== "info";
const counts = p => ({bad: p.findings.filter(f => f.sev === "bad").length, warn: p.findings.filter(f => f.sev === "warn").length});
const worst = p => { const c = counts(p); return c.bad ? "bad" : c.warn ? "warn" : ""; };
const src = s => s ? `<div class="src">source: ${esc(s)}</div>` : "";
const repoTag = (p, x) => p.repos.length > 1 && x.repo ? ` <span class="chip">${esc(x.repo)}</span>` : "";
const copyBtn = v => `<button class="copy" data-copy="${esc(v)}" aria-label="Copy ${esc(v)}">Copy</button>`;
const statusPill = s => { const [c, l] = STATUS[s] || []; return c ? `<span class="pill ${c}">${l}</span>` : ""; };
const curId = () => { try { return decodeURIComponent(location.hash.slice(4)); } catch (e) { return location.hash.slice(4); } };
const viewName = () => { const h = location.hash; return h.startsWith("#/problems") ? "problems" : h.startsWith("#/renewals") ? "renewals" : h.startsWith("#/accounts") ? "accounts" : h.startsWith("#/released") ? "released" : h.startsWith("#/p/") ? "project" : "projects"; };

function haystack(p) {
  return (p._hay ||= JSON.stringify([p.name, p.summary, p.links, p.hosting, p.domains, p.services, p.emails, p.notes, p.repo_list.map(r => [r.id, r.name, r.summary]),
    p.findings.filter(live).map(f => [f.text, SEV[f.sev]])]).toLowerCase());
}
const words = () => state.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
const matches = (hay, ws) => ws.every(w => hay.includes(w));
const score = (p, ws) => ws.reduce((n, w) => n + (p.name.toLowerCase().includes(w) ? 5 : (p.summary || "").toLowerCase().includes(w) ? 3 : haystack(p).includes(w) ? 1 : 0), 0);

function linkStatus(r, paused) {
  if (!r) return "";
  const s = r.status;
  // a paused project is down on purpose: say so, in grey, instead of a red outage
  if (paused && (r.error || s === 404 || s === 410 || s >= 500)) return `<span class="pill idle" title="${esc(r.error || "HTTP " + s)}: expected, this project is stopped on purpose">Off on purpose</span>`;
  if (r.error) return `<span class="pill bad" title="${esc(r.error)}">Down</span>`;
  if (s >= 200 && s < 400) return `<span class="pill ok" title="HTTP ${s} in ${r.ms} ms">Up</span>`;
  if (s === 401 || s === 403) return `<span class="pill ok" title="HTTP ${s}: login wall, the server answers">Up</span>`;
  if (s === 404 || s === 410 || s >= 500) return `<span class="pill bad">HTTP ${s}</span>`;
  return `<span class="pill warn">HTTP ${s}</span>`;
}
// A certificate renews itself: it only needs action when it is about to lapse. A monthly charge never "expires".
const needsAction = r => r.days !== null && !r.recurring && !r.let_expire && (r.type === "tls" ? r.days < 7 : r.days < 45);
const dayWord = n => `${n} day${n === 1 ? "" : "s"}`;
function daysPill(d, r) {
  if (d === null || d === undefined) return `<span class="pill idle">Date unknown</span>`;
  if (r && r.let_expire) return `<span class="pill idle">Not renewing${d >= 0 ? `, ends in ${dayWord(d)}` : ""}</span>`;
  if (r && r.recurring) return `<span class="pill idle">Next charge in ${d} days</span>`;
  if (d < 0) return `<span class="pill bad">Expired ${-d} d ago</span>`;
  if (r && r.type === "tls" && d >= 7) return `<span class="pill ok">${d} days, renews itself</span>`;
  return `<span class="pill ${d < 14 ? "bad" : d < 45 ? "warn" : "ok"}">${d} days left</span>`;
}
const providers = p => [...new Set((p.hosting || []).map(h => h.provider))];
const section = (title, n, body, cls = "") => `<section class="card ${cls}"><h2>${esc(title)}${n ? ` <span class="n">${n}</span>` : ""}</h2>${body}</section>`;
const X_ICON = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>`;
const SEARCH_HINT = `Search: `;
const searchNote = () => state.q.trim() ? `<div class="active" role="status"><button class="chipbtn" data-clear="q" aria-label="Clear search">Search: “${esc(state.q)}”${X_ICON}</button></div>` : "";

/* ---------- sidebar ---------- */
function renderSide() {
  const cur = viewName() === "project" ? curId() : null;
  const sec = s => DATA.projects.filter(p => (p.section || "business") === s && (shown(p) || p.id === cur));
  const item = p => `<a href="#/p/${encodeURIComponent(p.id)}" class="${p.id === cur ? "on" : ""}"${p.id === cur ? ' aria-current="page"' : ""}>${esc(p.name)}${worst(p) ? `<span class="dot ${worst(p)}" title="${SEV[worst(p)]}"></span>` : ""}</a>`;
  $("#plist").innerHTML = `<h4>Projects</h4>${sec("business").map(item).join("")}<h4>Tools</h4>${sec("tools").map(item).join("")}`;
  // Badges only for what waits for a gesture: stock totals are not badges.
  const probs = DATA.projects.flatMap(p => p.findings).filter(live);
  $("#c-problems").textContent = probs.length || "";
  $("#c-problems").className = `count ${probs.some(f => f.sev === "bad") ? "bad" : "warn"}`;
  $("#c-renewals").textContent = new Set(DATA.projects.flatMap(p => (p.renewals || []).filter(r => r.needs).map(r => r.what + "|" + r.date))).size || "";
  document.querySelectorAll("#views a").forEach(a => a.classList.toggle("on", a.dataset.v === viewName() || (a.dataset.v === "projects" && viewName() === "project")));
  $("#checked").textContent = DATA.refresh?.running ? "Checking…" : `Checked ${ago(DATA.collected_at)}`;
}

/* ---------- projects list ---------- */
function card(p) {
  const c = counts(p);
  const prod = (p.links || []).find(l => l.kind === "prod") || (p.links || []).find(l => l.kind === "store");
  // The card says name, state, address and trouble; the rest is on hover and on the project page.
  const more = [p.summary, providers(p).join(", "), p.repos.length > 1 ? `${p.repos.length} parts` : ""].filter(Boolean).join("\n");
  return `<a class="pcard" href="#/p/${encodeURIComponent(p.id)}" title="${esc(more)}">
    <div class="top"><h3>${esc(p.name)}</h3>${statusPill(p.status)}</div>
    ${prod ? `<div class="host">${esc(host(prod.url))}</div>` : ""}
    ${c.bad || c.warn ? `<div class="foot">${c.bad ? `<span class="pill bad">${c.bad} broken</span>` : ""}${c.warn ? `<span class="pill warn">${c.warn} to check</span>` : ""}</div>` : ""}
  </a>`;
}

function viewProjects() {
  const ws = words();
  const pick = s => DATA.projects.filter(p => (p.section || "business") === s && shown(p) && (!state.problems || worst(p)) && (!ws.length || matches(haystack(p), ws)))
    .sort((a, b) => (ws.length ? score(b, ws) - score(a, ws) : 0) || (a.order ?? 99) - (b.order ?? 99));
  const biz = pick("business"), tools = pick("tools");
  const n = biz.length + tools.length;
  const nArch = DATA.projects.filter(p => p.status === "archived").length;
  return `<div class="head"><h1>Projects</h1><div class="toggles">
    ${nArch ? `<label class="toggle"><input type="checkbox" id="f-archived" ${state.hideArchived ? "checked" : ""}><span>Hide archived <span class="n">${nArch}</span></span><i class="sw-track" aria-hidden="true"></i></label>` : ""}
    <label class="toggle"><input type="checkbox" id="f-problems" ${state.problems ? "checked" : ""}><span>With problems only</span><i class="sw-track" aria-hidden="true"></i></label></div></div>
  ${searchNote()}
  ${biz.length ? `<div class="grid">${biz.map(card).join("")}</div>` : ""}
  ${tools.length ? `<h2 class="sect">Tools and open source</h2><div class="grid">${tools.map(card).join("")}</div>` : ""}
  ${!n ? `<div class="empty">No project matches.<br><button class="btn" data-clear="all">Show all projects</button></div>` : ""}`;
}

/* ---------- one project ---------- */
function findRow(f, p, restore = false) {
  const act = f.key ? `<button class="btn ${restore ? "" : "ghost "}sm act" data-dismiss="${restore ? "off" : "on"}" data-key="${esc(f.key)}" data-text="${esc(f.text)}"
    aria-label="${restore ? "Restore" : "Dismiss"}: ${esc(f.text)}" title="${restore ? "Show this alert again" : "Hide this alert; it stays listed under Dismissed alerts"}">${restore ? "Restore" : "Dismiss"}</button>` : "";
  return `<div class="find"><span class="sev ${f.sev}" title="${SEV[f.sev]}"></span><div class="t">${esc(f.text)}</div>${act}
    ${f.fix ? `<div class="fx">${esc(f.fix)}</div>` : ""}
    ${f.where ? `<div class="fx">${/^https?:/.test(f.where) ? `<a href="${safeUrl(f.where)}" target="_blank" rel="noopener">${esc(f.where.replace(/^https?:\/\//, ""))}</a>` : esc(f.where)}</div>` : ""}
    ${p ? `<div class="pj"><a href="#/p/${encodeURIComponent(p.id)}">${esc(p.name)}</a></div>` : ""}</div>`;
}

function renewRows(list, withProject) {
  return `<div class="rows">${list.map(r => `<div class="row"><div class="k">${esc(r.what)}${withProject ? (r.ps || []).map(p => ` <a class="small" href="#/p/${encodeURIComponent(p.id)}">${esc(p.name)}</a>`).join(", ") : ""}</div>
    <div class="side-r">${daysPill(r.days, r)}</div>
    <div class="v">${r.date ? fmtDate(r.date) : "Not recorded"}${r.provider ? `, ${esc(r.provider)}` : ""}${r.cost ? `, ${esc(r.cost)}` : ""}${r.auto === true ? ", auto-renew" : ""}</div>
    ${r.source ? `<div class="src">source: ${esc(r.source)}</div>` : ""}</div>`).join("")}</div>`;
}

function viewProject(id) {
  const p = DATA.projects.find(x => x.id === id);
  if (!p) return `<a class="back" href="#/"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg> Projects</a><div class="empty">This project does not exist.<br><a class="btn" href="#/">Back to projects</a></div>`;
  const ck = p.checks || {};
  const links = p.links || [];
  // One line per site: the home page of each host, not every page of it.
  const seenHost = new Set();
  const main = links.filter(l => (l.kind === "prod" || l.kind === "store") && !seenHost.has(host(l.url)) && seenHost.add(host(l.url)));
  const problems = p.findings.filter(live);
  const out = [];

  out.push(`<a class="back" href="#/"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg> Projects</a>
  <div class="ptitle"><h1>${esc(p.name)}</h1>${statusPill(p.status)}</div>
  ${p.summary ? `<p class="lead">${esc(p.summary)}</p>` : ""}`);

  if (problems.length) out.push(section("Needs you", problems.length, problems.map(f => findRow(f)).join(""), `problems ${problems.some(f => f.sev === "bad") ? "bad" : "warn"}`));

  // The essentials: where it is, where it runs, its domains, which accounts and emails.
  const ess = [];
  if (main.length) ess.push(`<dt>Online</dt><dd class="stack">${main.slice(0, 8).map(l => `<div><a href="${safeUrl(l.url)}" target="_blank" rel="noopener">${esc(l.url.replace(/^https?:\/\//, "").replace(/\/$/, ""))}</a> ${linkStatus(ck.links?.[l.url], ["paused", "archived", "stopped"].includes(p.status))}${repoTag(p, l)}</div>`).join("")}${main.length > 8 ? `<div class="muted small">+${main.length - 8} more in All details</div>` : ""}</dd>`);
  // One line per host, with the accounts in short form (details stay in All details).
  const short = a => { const x = String(a || "").split(/[(;,]/)[0].trim(); return /^(unknown|none|not recorded)$/i.test(x) ? "" : x; };
  const byProv = new Map();
  (p.hosting || []).forEach(h => { if (!byProv.has(h.provider)) byProv.set(h.provider, new Set()); if (short(h.account)) byProv.get(h.provider).add(short(h.account)); });
  const hostRows = [...byProv].map(([prov, accts]) => `<div>${esc(prov)}${accts.size ? `<span class="muted">, ${[...accts].map(esc).join(", ")}</span>` : ""}</div>`);
  if (hostRows.length) ess.push(`<dt>Hosted on</dt><dd class="stack">${hostRows.join("")}</dd>`);
  const doms = (p.renewals || []).filter(r => r.type === "domain");
  if (doms.length) ess.push(`<dt>Domains</dt><dd class="stack">${doms.map(r => {
    const d = (p.domains || []).find(x => (x.name || "").split()[0].toLowerCase().endsWith(r.what.slice(7)));
    return `<div><b>${esc(r.what.slice(7))}</b> ${daysPill(r.days, r)}<div class="muted small">${r.date ? `renews ${fmtDate(r.date)}` : "expiry not published by the registry"}${r.provider ? `, ${esc(r.provider)}` : ""}${short(d?.account) ? `, account ${esc(short(d.account))}` : ""}</div></div>`;
  }).join("")}</dd>`);
  if ((p.emails || []).length) ess.push(`<dt>Emails</dt><dd class="stack">${p.emails.slice(0, 6).map(e => `<div>${esc(e.address)} ${copyBtn(e.address)}<div class="muted small">${esc((e.use || "").split(/[;(]/)[0].slice(0, 90))}</div></div>`).join("")}${p.emails.length > 6 ? `<div class="muted small">+${p.emails.length - 6} more in All details</div>` : ""}</dd>`);
  const nextBill = (p.renewals || []).filter(r => r.type !== "domain" && r.type !== "tls" && r.days !== null).slice(0, 3);
  if (nextBill.length) ess.push(`<dt>Subscriptions</dt><dd class="stack">${nextBill.map(r => `<div>${esc(r.what)} ${daysPill(r.days, r)}${r.cost ? `<div class="muted small">${esc(r.cost)}</div>` : ""}</div>`).join("")}</dd>`);
  if (ess.length) out.push(section("Essentials", "", `<dl class="kv">${ess.join("")}</dl>`));

  // Parts: the repos the project is made of (products of the shop, client sites, tools).
  if (p.repo_list.length) out.push(section(p.repos.length > 1 ? "Parts" : "Code", p.repos.length > 1 ? p.repos.length : "", `<div class="rows">${p.repo_list.map(r => {
    const g = r.checks?.github, gi = r.checks?.git;
    const ci = g?.ci === "SUCCESS" ? `<span class="pill ok">CI passing</span>` : g?.ci === "FAILURE" || g?.ci === "ERROR" ? `<span class="pill bad">CI failing</span>` : "";
    return `<div class="row"><div class="k">${esc(r.name)} ${statusPill(r.status)}</div>
      <div class="side-r">${r.bad ? `<span class="pill bad">${r.bad} broken</span>` : ""}${r.warn ? `<span class="pill warn">${r.warn} to check</span>` : ""}${ci}</div>
      <div class="v clamp" title="${esc(r.summary || "")}">${esc(r.summary || "")}</div>
      <div class="v small">${r.main ? `<a href="${safeUrl(r.main)}" target="_blank" rel="noopener">${esc(host(r.main))}</a>, ` : ""}${g?.url ? `<a href="${safeUrl(g.url)}" target="_blank" rel="noopener">GitHub</a>, ` : ""}<code>${esc(CONF.reposDir || "~/repos")}/${esc(r.id)}</code>${gi?.last_commit ? `, last commit ${ago(gi.last_commit)}` : ""}${gi?.dirty ? `, ${gi.dirty} uncommitted` : ""}</div></div>`;
  }).join("")}</div>`));

  // Everything else stays one click away (also found by Ctrl+F and print).
  const more = [];
  if (links.length) more.push(`<h3>All links <span class="n">${links.length}</span></h3><div class="rows">${links.map(l => `<div class="row"><div class="k">${esc(l.label || LINK_KIND[l.kind])}${repoTag(p, l)}</div>
    <div class="side-r">${linkStatus(ck.links?.[l.url], ["paused", "archived", "stopped"].includes(p.status))}</div><div class="v"><a href="${safeUrl(l.url)}" target="_blank" rel="noopener">${esc(l.url.replace(/^https?:\/\//, ""))}</a></div>${src(l.src)}</div>`).join("")}</div>`);
  if ((p.hosting || []).length || (p.deploys || []).length) more.push(`<h3>Hosting and deploy</h3><div class="rows">${(p.hosting || []).map(h => `<div class="row"><div class="k">${esc(h.provider)}${repoTag(p, h)}</div>
    ${h.what ? `<div class="v">${esc(h.what)}</div>` : ""}<div class="v">${h.account ? `Account: ${esc(h.account)}` : "Account not recorded"}${h.plan ? `, ${esc(h.plan)}` : ""}${h.cost ? `, ${esc(h.cost)}` : ""}</div>${src(h.src)}</div>`).join("")}
    ${(p.deploys || []).map(d => `<div class="row"><div class="k">Deploy${p.repos.length > 1 ? ` <span class="chip">${esc(d.repo)}</span>` : ""}</div><div class="v">${esc(d.how)}</div>${src(d.src)}</div>`).join("")}</div>`);
  if ((p.domains || []).length) more.push(`<h3>Domains in detail</h3><div class="rows">${p.domains.map(d => `<div class="row"><div class="k">${esc(d.name)}${repoTag(p, d)}</div>
    <div class="v">Registrar: ${esc(d.registrar || ck.domains?.[d.name]?.registrar || "unknown")}${d.dns ? `, DNS: ${esc(d.dns)}` : ""}${d.account ? `, Account: ${esc(d.account)}` : ""}</div>${d.dns_note ? `<div class="v small">${esc(d.dns_note)}</div>` : ""}${src(d.src)}</div>`).join("")}</div>`);
  if ((p.services || []).length) more.push(`<h3>Services <span class="n">${p.services.length}</span></h3><div class="rows">${p.services.map(s => `<div class="row"><div class="k">${esc(s.provider)}${repoTag(p, s)}</div><div class="v">${esc(s.use || "")}${s.account ? `, Account: ${esc(s.account)}` : ""}</div>${src(s.src)}</div>`).join("")}</div>`);
  if ((p.emails || []).length) more.push(`<h3>All emails</h3><div class="rows">${p.emails.map(e => `<div class="row"><div class="k">${esc(e.address)}${repoTag(p, e)}</div><div class="side-r">${copyBtn(e.address)}</div><div class="v">${esc(e.use || "")}</div>${src(e.src)}</div>`).join("")}</div>`);
  if ((p.renewals || []).length) more.push(`<h3>All dates</h3>${renewRows(p.renewals)}`);
  if ((p.secrets || []).length) more.push(`<h3>Where the secrets live</h3><div class="rows">${p.secrets.map(s => `<div class="row"><div class="k mono">${esc(s.path)}</div><div class="side-r">${copyBtn(s.path)}</div><div class="v">${esc(s.holds || "")}</div>${src(s.src)}</div>`).join("")}</div>`);
  if ((p.notes || []).length) more.push(`<h3>Notes</h3><ul class="notes">${p.notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>`);
  const infos = p.findings.filter(f => f.sev === "info");
  if (infos.length) more.push(`<h3>Missing info and minor points <span class="n">${infos.length}</span></h3>${infos.map(f => findRow(f)).join("")}`);
  const gone = p.dismissed || [];
  if (gone.length) out.push(`<details class="card alldetails"><summary><h2>Dismissed alerts <span class="n">${gone.length}</span></h2><span class="muted small">hidden by hand, restore any time</span></summary>
    ${gone.map(f => findRow(f, null, true)).join("")}</details>`);
  if (more.length) out.push(`<details class="card alldetails"><summary><h2>All details</h2><span class="muted small">links, consoles, services, secrets, notes</span></summary>
    <label class="toggle inline"><input type="checkbox" id="f-src" ${state.src ? "checked" : ""}><span>Show sources</span><i class="sw-track" aria-hidden="true"></i></label>${more.join("")}</details>`);
  out.push(`<p class="muted small footnote">Project file: <code>projects/${esc(p._file)}</code>, checks ${ago(DATA.collected_at)}</p>`);
  return out.join("");
}

/* ---------- problems ---------- */
function problemRow(f, p, restore = false) {
  const act = f.key ? `<button class="btn ${restore ? "" : "ghost "}sm act" data-dismiss="${restore ? "off" : "on"}" data-key="${esc(f.key)}" data-text="${esc(f.text)}"
    aria-label="${restore ? "Restore" : "Dismiss"}: ${esc(f.text)}" title="${restore ? "Show this alert again" : "Hide this alert; it stays listed under Dismissed"}">${restore ? "Restore" : "Dismiss"}</button>` : "";
  const where = !f.where ? "" : /^https?:/.test(f.where) ? `<a href="${safeUrl(f.where)}" target="_blank" rel="noopener">Open</a>` : esc(f.where);
  return `<div class="find"><span class="sev ${f.sev}" title="${SEV[f.sev]}"></span>
    <div class="t"><a class="pname" href="#/p/${encodeURIComponent(p.id)}">${esc(p.name)}</a> ${esc(f.text)}</div>${act}
    ${f.fix || where ? `<div class="fx">${esc(f.fix || "")} ${where}</div>` : ""}</div>`;
}

function viewProblems() {
  const ws = words();
  const hit = ([f, p]) => !ws.length || matches((f.text + " " + p.name).toLowerCase(), ws);
  const all = DATA.projects.flatMap(p => p.findings.filter(live).map(f => [f, p])).filter(hit);
  const gone = DATA.projects.flatMap(p => (p.dismissed || []).filter(live).map(f => [f, p])).filter(hit);
  const group = s => { const rows = all.filter(([f]) => f.sev === s); return rows.length ? section(SEV[s], rows.length, rows.map(([f, p]) => problemRow(f, p)).join(""), `problems ${s}`) : ""; };
  return `<div class="head"><h1>Problems</h1><span class="muted small" title="Links, certificates, domains, CI and git are read ${CONF.refreshHours ? `every ${CONF.refreshHours} hours. Check now reads them again.` : "when you press Check now."}">${DATA.refresh?.running ? "Checking…" : `Checked ${ago(DATA.collected_at)}`}</span></div>
  ${searchNote()}
  ${all.length ? group("bad") + group("warn") : ws.length ? `<div class="empty">Nothing here matches “${esc(state.q)}”.</div>` : `<div class="empty calm">Nothing needs you: no dead site, failing CI or lapsing domain.</div>`}
  ${gone.length ? `<details class="card alldetails"><summary><h2>Dismissed <span class="n">${gone.length}</span></h2><span class="muted small">hidden by hand</span></summary>${gone.map(([f, p]) => problemRow(f, p, true)).join("")}</details>` : ""}`;
}

/* ---------- renewals ---------- */
// What the last collection did in the calendar (reminders.py): reminders 30 and 7 days before each deadline.
function agendaNote() {
  const a = DATA.agenda;
  const rule = "Calendar reminders: 30 and 7 days before a deadline that does not renew itself, 7 days before the others, in your calendar (created up to 90 days ahead).";
  const fold = (label, body) => `<details class="agenda small muted"><summary>${label}</summary><p>${body}</p></details>`;
  if (a && a.disabled) return "";
  if (!a) return fold("Calendar reminders: not synced yet", `${rule} Not synced yet: it happens at the next collection.`);
  if (a.error) return `<p class="errline small">${rule} Last sync failed: ${esc(a.error)}</p>`;
  const kept = (a.kept || 0) + (a.created || []).length;
  const parts = [`${kept} in place`, (a.created || []).length ? `${a.created.length} just added` : "", (a.removed || []).length ? `${a.removed.length} removed (deadline moved)` : "",
    (a.covered || []).length ? `${a.covered.length} already covered by an event of yours` : "", a.later ? `${a.later} more to come` : ""].filter(Boolean);
  return fold(`Calendar reminders: ${kept} in place${a.later ? `, ${a.later} to come` : ""}`, `${rule} Last sync ${ago(a.at)}: ${parts.join(", ")}. ${CONF.calendarPage ? `<a href="${safeUrl(CONF.calendarPage)}">Open the calendar</a>` : ""}`);
}

function viewRenewals() {
  const ws = words();
  const byKey = new Map();
  DATA.projects.forEach(p => (p.renewals || []).forEach(r => { const k = r.what + "|" + (r.date || "");
    if (!byKey.has(k)) byKey.set(k, {...r, ps: [p]}); else { const e = byKey.get(k); e.needs ||= r.needs; if (!e.ps.includes(p)) e.ps.push(p); } }));
  const every = [...byKey.values()].sort((a, b) => (a.days ?? 1e9) - (b.days ?? 1e9));
  // "Needs you" never depends on the type filter or the search: a filter must not turn it green.
  const due = every.filter(r => r.needs);
  const all = every.filter(r => (state.rtype === "all" ? (r.type !== "tls" || needsAction(r)) : r.type === state.rtype) &&
    (!ws.length || matches((r.what + " " + r.ps.map(p => p.name).join(" ") + " " + (r.provider || "")).toLowerCase(), ws)));
  const types = [...new Set(every.map(r => r.type))];
  const rest = all.filter(r => !r.needs);
  const auto = r => r.days !== null && (r.recurring || r.let_expire || r.auto === true || r.type === "tls");
  const groups = [["Paid or renewed by itself", rest.filter(auto)], ["Later, or dismissed", rest.filter(r => r.days !== null && !auto(r))], ["Date unknown", rest.filter(r => r.days === null)]];
  const fold = ([title, list]) => list.length ? `<details class="card alldetails"${ws.length || state.rtype !== "all" ? " open" : ""}><summary><h2>${title} <span class="n">${list.length}</span></h2>${
    list[0].days !== null ? `<span class="muted small">next: ${esc(fmtDate(list[0].date))}</span>` : ""}</summary>${renewRows(list, true)}</details>` : "";
  return `<div class="head"><h1 title="Every date to watch, soonest first: domains, subscriptions, API keys. Certificates renew themselves and appear only when one is about to lapse.">Renewals</h1></div>
  ${searchNote()}
  <div class="filters"><div class="seg" role="group" aria-label="Type"><button data-rtype="all" class="${state.rtype === "all" ? "on" : ""}">All</button>${types.map(t =>
    `<button data-rtype="${esc(t)}" class="${state.rtype === t ? "on" : ""}">${esc(TYPE_LABEL[t] || t)}</button>`).join("")}</div></div>
  ${due.length ? section("Needs you", due.length, renewRows(due, true), "problems warn") : `<div class="empty calm">Nothing needs you in the next 45 days.</div>`}
  ${groups.map(fold).join("")}
  ${!all.length ? `<div class="empty">Nothing matches.</div>` : ""}
  ${agendaNote()}`;
}

/* ---------- accounts: hosts and services with their accounts, then emails ---------- */
function viewAccounts() {
  const ws = words();
  const idx = {};
  const add = (name, acct, p) => { if (!name) return; const e = idx[name.toLowerCase()] ||= {name, accounts: new Set(), ps: new Map()}; if (acct) e.accounts.add(acct); e.ps.set(p.id, p); };
  DATA.projects.forEach(p => {
    (p.hosting || []).forEach(h => add(h.provider, h.account, p));
    (p.services || []).forEach(s => add(s.provider, s.account, p));
    (p.domains || []).forEach(d => add(d.registrar, d.account, p));
  });
  const provs = Object.values(idx).filter(e => !ws.length || matches(JSON.stringify([e.name, [...e.accounts], [...e.ps.values()].map(p => p.name)]).toLowerCase(), ws))
    .sort((a, b) => b.ps.size - a.ps.size || a.name.localeCompare(b.name));
  const em = {};
  DATA.projects.forEach(p => (p.emails || []).forEach(e => { const x = em[e.address.toLowerCase()] ||= {address: e.address, ps: new Map()}; x.ps.set(p.id, p); }));
  const emails = Object.values(em).filter(e => !ws.length || matches((e.address + " " + [...e.ps.values()].map(p => p.name).join(" ")).toLowerCase(), ws))
    .sort((a, b) => b.ps.size - a.ps.size || a.address.localeCompare(b.address));
  const plink = p => `<a href="#/p/${encodeURIComponent(p.id)}">${esc(p.name)}</a>`;
  // First three accounts on one line each (full text on hover); the rest fold underneath.
  const acctCell = set => {
    const all = [...set];
    if (!all.length) return `<span class="muted small">not recorded</span>`;
    const line = a => `<div class="small acct-line" title="${esc(a)}">${esc(a)}</div>`;
    return all.slice(0, 3).map(line).join("") + (all.length > 3 ? `<details class="acct-more"><summary>${all.length - 3} more</summary>${all.slice(3).map(line).join("")}</details>` : "");
  };
  const known = provs.filter(e => e.accounts.size), unknown = provs.filter(e => !e.accounts.size);
  const table = list => `<div class="tablewrap"><table class="accts"><thead><tr><th>Provider</th><th>Account</th><th>Projects</th></tr></thead><tbody>
    ${list.map(e => `<tr><td><b>${esc(e.name)}</b></td><td>${acctCell(e.accounts)}</td><td>${[...e.ps.values()].map(plink).join(", ")}</td></tr>`).join("")}</tbody></table></div>`;
  return `<div class="head"><h1 title="Which host, service and email address each project depends on, with the account used.">Accounts</h1></div>
  ${searchNote()}
  <section class="card"><h2>Hosts and services <span class="n">${known.length}</span></h2>${table(known)}</section>
  ${unknown.length ? `<details class="card alldetails mt16"${ws.length ? " open" : ""}><summary><h2>No account recorded <span class="n">${unknown.length}</span></h2></summary>${table(unknown)}</details>` : ""}
  <details class="card alldetails mt16"${ws.length ? " open" : ""}><summary><h2>Email addresses <span class="n">${emails.length}</span></h2></summary><div class="tablewrap"><table><thead><tr><th>Address</th><th>Projects</th></tr></thead><tbody>
    ${emails.map(e => `<tr><td><b>${esc(e.address)}</b> ${copyBtn(e.address)}</td><td>${[...e.ps.values()].map(plink).join(", ")}</td></tr>`).join("")}</tbody></table></div></details>`;
}

/* ---------- released domains: no longer renewed, free for anyone once the registration ends ---------- */
function freePill(x) {
  if (x.gone) return `<span class="pill ok">Free now</span>`;
  if (x.days === null || x.days === undefined) return `<span class="pill idle">End date unknown</span>`;
  if (x.days < 0) return `<span class="pill ok" title="Registration ended ${-x.days} days ago; registries keep a grace period of about 30 to 75 days before anyone can register it">Ended ${-x.days} d ago</span>`;
  return `<span class="pill idle">Still yours for ${dayWord(x.days)}</span>`;
}
function viewReleased() {
  const ws = words();
  const all = (DATA.released_domains || []).filter(x => !ws.length || matches([x.name, x.project, x.registrar, x.note].join(" ").toLowerCase(), ws));
  const plink = x => x.project_id ? `<a href="#/p/${encodeURIComponent(x.project_id)}">${esc(x.project)}</a>` : esc(x.project || "");
  return `<div class="head"><h1 title="Domains you let go: they are not renewed and get no reminder. Each stays registered to you until its end date, then anyone can buy it.">Released domains</h1></div>
  ${searchNote()}
  ${all.length ? `<section class="card released"><div class="tablewrap"><table><thead><tr><th>Domain</th><th class="nw">Former project</th><th class="nw">Released on</th><th class="nw">Registered until</th><th class="nw">Status</th><th>Registrar</th></tr></thead><tbody>
    ${all.map(x => `<tr><td><b>${esc(x.name)}</b>${x.note ? `<details class="acct-more"><summary>Note</summary><div class="small muted">${esc(x.note)}</div></details>` : ""}${src(x.src)}</td><td class="nw">${plink(x)}</td><td class="nw">${esc(fmtDate(x.released))}</td>
      <td class="nw"${x.source ? ` title="Source: ${esc(x.source)}"` : ""}>${x.expires ? esc(fmtDate(x.expires)) : `<span class="muted small">unknown</span>`}</td><td class="nw">${freePill(x)}</td>
      <td>${esc(x.registrar || "")}${x.account ? `<div class="small muted">${esc(x.account)}</div>` : ""}</td></tr>`).join("")}</tbody></table></div></section>`
    : `<div class="empty">${ws.length ? `Nothing here matches “${esc(state.q)}”.` : "No released domain. To release one, add \"released\": \"YYYY-MM-DD\" to the domain in its entry."}</div>`}`;
}

/* ---------- render, events ---------- */
function render() {
  if (!DATA) return;
  const v = viewName();
  const m = $("#main");
  m.classList.toggle("show-src", state.src);
  m.innerHTML = v === "project" ? viewProject(curId()) : v === "problems" ? viewProblems() : v === "renewals" ? viewRenewals() : v === "accounts" ? viewAccounts() : v === "released" ? viewReleased() : viewProjects();
  renderSide();
  const title = v === "project" ? (DATA.projects.find(p => p.id === curId())?.name || "Project") : {problems: "Problems", renewals: "Renewals", accounts: "Accounts", released: "Released domains"}[v] || "Projects";
  document.title = `${title} - Inventory`;
}

function toast(t) {
  document.querySelector(".toast")?.remove();
  const d = document.createElement("div");
  d.className = "toast"; d.setAttribute("role", "status"); d.textContent = t;
  document.body.append(d); setTimeout(() => d.remove(), 2200);
}

async function dismiss(b) {
  const on = b.dataset.dismiss === "on";
  b.disabled = true;
  try {
    const r = await fetch("/api/dismiss", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({key: b.dataset.key, text: b.dataset.text, on})});
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const y = scrollY;
    await load();
    scrollTo(0, y);
    toast(on ? "Alert dismissed" : "Alert restored");
  } catch (e) { b.disabled = false; toast(`Could not save: ${e.message}`); }
}

async function load() {
  try {
    const r = await fetch("/api/inventory", {cache: "no-store"});
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    DATA = await r.json();
  } catch (e) {
    $("#main").innerHTML = `<div class="empty loadfail"><b>Could not load the inventory</b><br>${esc(e.message)}. Check that the server runs on ${esc(CONF.machine || "this machine")}.<br><button class="btn pri" id="retry">Retry</button></div>`;
    return;
  }
  try { render(); } catch (e) {
    console.error(e);
    $("#main").innerHTML = `<div class="empty loadfail"><b>This page failed to display</b><br>${esc(e.message)}<br><a class="btn pri" href="#/">Back to projects</a></div>`;
  }
}

async function refresh() {
  const b = $("#refresh");
  b.disabled = true; b.textContent = "Checking…";
  $("#checked").textContent = "Checking every link, domain and repo…";
  try {
    const st = await fetch("/api/refresh", {method: "POST"});
    if (!st.ok) throw new Error(`HTTP ${st.status}`);
    for (let i = 0; i < 90; i++) {
      await new Promise(r => setTimeout(r, 2000));
      const s = await (await fetch("/api/status", {cache: "no-store"})).json();
      if (!s.running) { if (s.error) toast(`Check failed: ${s.error}`); break; }
    }
    await load(); toast("Checks updated");
  } catch (e) { toast("Network error, try again"); }
  b.disabled = false; b.textContent = "Check now";
}

const THEMES = ["auto", "light", "dark"];
const THEME_ICON = {
  auto: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4v16"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor" stroke="none"/></svg>`,
  light: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M5.6 5.6 7 7M17 17l1.4 1.4M3 12h2M19 12h2M5.6 18.4 7 17M17 7l1.4-1.4"/></svg>`,
  dark: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/></svg>`,
};
function paintTheme() {
  const t = document.documentElement.dataset.theme || "auto";
  $("#theme").innerHTML = THEME_ICON[t];
  $("#theme").title = `Theme: ${t}`; $("#theme").setAttribute("aria-label", `Theme: ${t}`);
}

document.addEventListener("click", e => {
  const t = e.target.closest("button, [data-copy]");
  if (!t) return;
  if (t.id === "retry") return load();
  if (t.dataset.rtype) { state.rtype = t.dataset.rtype; return render(); }
  if (t.dataset.sev) { state.sev = t.dataset.sev; return render(); }
  if (t.dataset.clear) { state.q = ""; $("#q").value = ""; if (t.dataset.clear === "all") { state.problems = false; state.hideArchived = false; store.set("inv-hide-archived", false); } return render(); }
  if (t.dataset.dismiss) return dismiss(t);
  if (t.dataset.copy) { e.preventDefault(); navigator.clipboard?.writeText(t.dataset.copy).then(() => toast("Copied"), () => toast("Copy failed")); }
});
document.addEventListener("change", e => {
  if (e.target.id === "f-problems") { state.problems = e.target.checked; render(); }
  if (e.target.id === "f-archived") { state.hideArchived = e.target.checked; store.set("inv-hide-archived", state.hideArchived); render(); }
  if (e.target.id === "f-src") { state.src = e.target.checked; store.set("inv-src", state.src); $("#main").classList.toggle("show-src", state.src); }
});
let qt;
$("#q").addEventListener("input", e => {
  clearTimeout(qt);
  qt = setTimeout(() => { state.q = e.target.value; if (viewName() === "project") location.hash = "#/"; else render(); }, 120);
});
$("#q").addEventListener("keydown", e => {
  if (e.key !== "Enter") return;
  state.q = e.target.value;
  if (viewName() === "project") { location.hash = "#/"; return; }
  if (viewName() === "projects") { render(); const first = document.querySelector(".pcard"); if (first) location.hash = first.getAttribute("href"); }  // Enter opens the best match
});
$("#refresh").addEventListener("click", refresh);
$("#theme").addEventListener("click", () => {
  const cur = document.documentElement.dataset.theme || "auto";
  const next = THEMES[(THEMES.indexOf(cur) + 1) % 3];
  if (next === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = next;
  store.set("inv-theme", next === "auto" ? null : next); paintTheme();
});
window.addEventListener("hashchange", () => { render(); window.scrollTo(0, 0); $("#main").focus({preventScroll: true}); });
document.addEventListener("keydown", e => { if (e.key === "/" && document.activeElement.tagName !== "INPUT") { e.preventDefault(); $("#q").focus(); } });
paintTheme();
load();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
