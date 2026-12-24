#!/usr/bin/env python3
"""Inventory server: curated project entries + collected checks + audit findings, served to the web app.

GET  /api/inventory   everything the page needs (projects with their checks and findings)
POST /api/refresh     re-run the collector in the background (returns at once)
POST /api/dismiss     hide or restore one alert {key, text, on}; kept in inventory-state/dismissed.json
Static files from static/. Standard library only. Settings: config.py and docs/instance.md.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python3 -I drops the script folder from the path
import collect  # noqa: E402
from config import HOME, SETTINGS  # noqa: E402

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
STATE_FILE = collect.STATE / "collected.json"
DISMISS_FILE = collect.STATE / "dismissed.json"  # alerts hidden by hand: {key: {"at", "text"}}
REFRESH_EVERY = SETTINGS["refresh_hours"] * 3600
MACHINE = SETTINGS["machine_name"]
CHECKED_KINDS = {"prod", "staging", "admin", "store"}
ALLOWED_HOSTS = {h.lower() for h in ["127.0.0.1", "localhost", SETTINGS["host"], *SETTINGS["allowed_hosts"]] if h}
EMBED = SETTINGS["embed_origin"].rstrip("/")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
       f"manifest-src 'self'; worker-src 'self'; frame-ancestors 'self' {EMBED}".rstrip())
LOCK = threading.Lock()
RUN = {"running": False, "started": None, "error": None}

TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".ico": "image/x-icon"}


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse_date(iso):
    """ISO date or datetime; a bare date or a naive time is read as UTC."""
    d = dt.datetime.fromisoformat(str(iso).strip().replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def days_until(iso):
    try:
        if len(str(iso).strip()) == 10:  # a bare date is valid through its whole day: today's deadline is 0 days left, not "expired"
            return (parse_date(iso).date() - now().date()).days
        return (parse_date(iso) - now()).days  # a date with a time: floor, same as the page
    except Exception:
        return None


def finding(sev, code, text, fix=None, where=None):
    f = {"sev": sev, "code": code, "text": text}
    if fix:
        f["fix"] = fix
    if where:
        f["where"] = where
    return f


def renewals(p, c):
    """Every dated deadline of a project: domains (RDAP, or the entry's date), TLS certificates, subscriptions, keys."""
    out = []
    done = set()
    for d in p.get("domains", []):
        ap = collect.apex(d.get("name"))
        if d.get("track") is False:
            done.add(ap)  # not his to renew (client's domain, or no longer managed): no date, no alert
            continue
        if not ap or ap in done:
            continue
        done.add(ap)
        r = c.get("domains", {}).get(ap) or {}
        date, how = (r.get("expires"), "registry (RDAP)") if r.get("expires") else (d.get("expires"), "entry")
        out.append({"what": f"Domain {ap}", "type": "domain", "date": date, "source": how if date else None,
                    "provider": d.get("registrar") or r.get("registrar"), "auto": d.get("auto_renew"), "let_expire": d.get("let_expire")})
    seen = set()
    for l in p.get("links", []):
        r = c.get("links", {}).get(l.get("url")) or {}
        host = (l.get("url", "").split("/")[2] if "//" in l.get("url", "") else "").split(":")[0]
        own = collect.apex(host) in done or l.get("kind") in ("prod", "staging")  # not facebook.com or a console
        if r.get("tls_expires") and own and host not in seen and not host.endswith(".ts.net"):
            seen.add(host)
            out.append({"what": f"TLS certificate {host}", "type": "tls", "date": r["tls_expires"], "source": "live certificate",
                        "auto": True})
    for x in p.get("_renewals_src", p.get("renewals", [])):
        if x.get("track") is False:
            continue  # not his to renew any more (same flag as on a domain): no date, no alert, no calendar reminder
        if x.get("type") == "domain":
            # Same domain as a row above: keep one row (registry date), add the curated cost and auto-renew to it.
            row = next((o for o in out if o["type"] == "domain" and o["what"][7:] in (x.get("what") or "")), None)
            if row:
                row["cost"] = row.get("cost") or x.get("cost")
                row["auto"] = row["auto"] if row.get("auto") is not None else x.get("auto_renew")
                continue
        out.append({"what": x.get("what"), "type": x.get("type", "subscription"), "date": x.get("date"), "source": x.get("src"),
                    "provider": x.get("provider"), "cost": x.get("cost"), "auto": x.get("auto_renew"), "let_expire": x.get("let_expire")})
    for o in out:
        # A monthly charge does not expire: show its next charge date, rolled forward from the last known one.
        o["recurring"] = o["type"] not in ("domain", "tls", "key") and "/month" in str(o.get("cost") or "").lower()
        if o["recurring"] and o.get("date"):
            try:
                d = parse_date(o["date"])
                while d < now():
                    d = d.replace(year=d.year + (d.month == 12), month=d.month % 12 + 1)
                o["date"] = d.date().isoformat()
            except Exception:
                pass
        o["days"] = days_until(o["date"]) if o.get("date") else None
    return sorted(out, key=lambda o: (o["days"] is None, o["days"] if o["days"] is not None else 0))


def needs_you(rn):
    """A deadline that waits for a gesture: soon or past, and nothing pays or renews it by itself."""
    d = rn.get("days")
    if d is None or rn.get("recurring") or rn.get("let_expire") or rn.get("type") == "tls":
        return False
    return d < 0 or (d < 45 and rn.get("auto") is not True)


def audit(p, c):
    """Findings for one project. sev: bad (broken), warn (act soon), info (worth knowing)."""
    out = []
    tls_seen = set()
    own_apex = {collect.apex(d.get("name")) for d in p.get("domains", [])}
    links = c.get("links", {})
    for l in p.get("links", []):
        r = links.get(l.get("url"))
        if not r or l.get("check") is False:
            continue
        kind = l.get("kind", "other")
        st = r.get("status")
        down = bool(r.get("error")) or (st is not None and (st >= 500 or st in (404, 410)))
        if down:
            why = r.get("error") or f"HTTP {st}"
            sev = "bad" if kind in CHECKED_KINDS else "warn"
            if p.get("status") in ("paused", "archived", "stopped"):
                sev = "info"  # stopped on purpose: down is expected
            if r.get("host_offline"):  # its machine is asleep or off on the tailnet: nothing to fix in the deploy
                out.append(finding("info", "link-down", f"{l.get('label', 'Link')}: its machine was offline at the last check",
                                   "Checked again at the next collection, once the machine is awake", l["url"]))
                continue
            out.append(finding(sev, "link-down", f"{l.get('label', 'Link')} does not answer ({why})",
                               "Open it, then fix the deploy or remove the link from the entry", l["url"]))
        host = (l["url"].split("/")[2] if "//" in l["url"] else "").split(":")[0]
        d = days_until(r.get("tls_expires") or "")
        life = None
        if r.get("tls_starts") and r.get("tls_expires"):
            life = (parse_date(r["tls_expires"]) - parse_date(r["tls_starts"])).days
        # Auto-renewal happens with about a third of the lifetime left: below a fifth, it has failed.
        late = d is not None and (d < 7 or (life and d < life / 5))
        own = collect.apex(host) in own_apex or kind in CHECKED_KINDS  # not facebook.com's certificate
        if late and own and host not in tls_seen:
            tls_seen.add(host)
            out.append(finding("bad" if d < 7 else "warn", "tls", f"TLS certificate of {host} expires in {d} days",
                               "Auto-renewal looks stuck: check it at the host", l["url"]))
        if kind in CHECKED_KINDS and not down and r.get("final"):
            a0, a1 = collect.apex(host), collect.apex((r["final"].split("/")[2] if "//" in r["final"] else "").split(":")[0])
            if a0 and a1 and a0 != a1:
                out.append(finding("warn", "redirect", f"{l.get('label', 'Link')} redirects to another site ({a1})",
                                   "Parked or expired domain, moved site, or login wall: open it", l["url"]))
    for rn in renewals(p, c):
        d = rn["days"]
        if rn["type"] == "tls":
            continue  # handled above, per host
        st = [x.lower() for x in (c.get("domains", {}).get(rn["what"][7:]) or {}).get("status", [])] if rn["type"] == "domain" else []
        bad_st = [x for x in st if any(k in x for k in ("redemption", "pending delete", "hold", "inactive"))]
        if bad_st:
            out.append(finding("bad", "domain-status", f"{rn['what']} has registry status {', '.join(bad_st)}",
                               "Contact the registrar now: the domain stops resolving or is about to be released"))
        if d is None:
            if rn["type"] == "domain":
                r = c.get("domains", {}).get(rn["what"][7:]) or {}
                if r.get("http") == 404:
                    out.append(finding("bad", "domain-gone", f"The registry has no record of {rn['what'][7:]}",
                                       "Expired and released, or a typo in the entry: check at the registrar"))
                elif r.get("no_rdap"):
                    out.append(finding("info", "domain-unknown", f"Expiry date of {rn['what'][7:]} unknown (registry does not publish it)",
                                       "Read it in the registrar's console and add \"expires\" to the domain in the entry"))
                else:
                    out.append(finding("info", "domain-unknown", f"Expiry date of {rn['what'][7:]} not read ({r.get('error') or 'not checked yet'})",
                                       "Run Check now; if it persists, add \"expires\" to the domain in the entry"))
            continue
        if rn.get("recurring") or rn.get("let_expire"):
            continue  # a monthly charge, or something he chose to let expire
        if d < 0:
            out.append(finding("bad", "expired", f"{rn['what']} expired {-d} day{'s' if -d != 1 else ''} ago", "Renew it or remove it from the entry"))
            out[-1]["what"] = rn["what"]
        elif d < 45 and rn["type"] != "tls":
            auto = rn.get("auto") is True   # renews itself: worth knowing, nothing to do
            out.append(finding("info" if auto else "bad" if d < 14 else "warn", "renewal", f"{rn['what']} expires in {d} day{'s' if d != 1 else ''}",
                               f"Renew at {rn.get('provider') or 'the provider'}" + (" (auto-renew on: check the card)" if auto else "")))
            out[-1]["what"] = rn["what"]
    for dom in p.get("domains", []):
        r = c.get("domains", {}).get(collect.apex(dom.get("name")) or "")
        if not r or collect.apex(dom.get("name")) != (dom.get("name") or "").split()[0].lower():
            continue
        reg_live = (r.get("registrar") or "").lower()
        reg_doc = (dom.get("registrar") or "").lower()
        if reg_live and reg_doc and reg_doc.split()[0] not in reg_live:
            out.append(finding("warn", "registrar-mismatch",
                               f"{dom['name']}: entry says {dom['registrar']}, RDAP says {r['registrar']}",
                               "Correct the entry", dom["name"]))
    repo = (p.get("repo") or "").lower()
    if repo:
        g = c.get("github", {}).get(repo)
        if g and g.get("check_failed"):
            pass  # token expired or network down: no claim either way
        elif g and not g.get("found"):
            out.append(finding("warn", "repo-missing", f"GitHub repo {p['repo']} not found",
                               "Check the remote (renamed, deleted or no access)"))
        elif g:
            if g.get("ci") in ("FAILURE", "ERROR") and p.get("status") not in ("archived", "stopped"):
                out.append(finding("bad", "ci-failed", f"Last CI run on {g.get('default_branch')} failed",
                                   "gh run list --limit 3, then gh run view --log-failed", g["url"] + "/actions"))
            if g.get("archived") and p.get("status") not in ("archived", "paused"):
                out.append(finding("info", "archived-live",
                                   "Repo archived on GitHub (read-only): fine if no more changes are planned",
                                   "Unarchive it before the next change, or set \"status\": \"archived\""))
    gi = c.get("git", {}).get(p["id"], {})
    if gi.get("git") and not gi.get("remote"):
        out.append(finding("warn", "no-remote", f"No remote: the only copy is on {MACHINE}",
                           "Push it to a private GitHub repo (or accept the risk)"))
    if gi.get("git"):
        if gi.get("unpushed"):
            out.append(finding("warn", "unpushed", f"{gi['unpushed']} commit(s) not pushed on {gi.get('branch')}",
                               "git push"))
        if gi.get("dirty"):
            out.append(finding("info", "dirty", f"{gi['dirty']} uncommitted file(s) on this machine"))
    elif not gi.get("present", True):
        out.append(finding("info", "not-cloned", f"Not cloned on {MACHINE}"))
    if p.get("status") == "live" and p.get("kind") in ("saas", "site", "client-site", "mobile-app") and \
            not p["id"].startswith(tuple(SETTINGS["own_prefixes"])) and \
            not any(l.get("kind") in ("prod", "store") for l in p.get("links", [])):
        out.append(finding("warn", "no-prod-link", "Marked live but no production link"))
    if p.get("_error"):
        out.append(finding("bad", "entry-invalid", f"Entry file is not valid JSON: {p['_error']}", f"Fix repos/{p['_file']}"))
    if p.get("status") == "live" and p.get("kind") in ("saas", "site", "client-site") and not p.get("hosting"):
        out.append(finding("warn", "no-hosting", "Live site with no known host"))
    rdap_ok = all((c.get("domains", {}).get(collect.apex(d.get("name")) or "") or {}).get("registrar")
                  for d in p.get("domains", []) if collect.apex(d.get("name")))
    for u in map(txt, p.get("unknown", [])):
        if rdap_ok and p.get("domains") and "registrar" in u.lower() and "account" not in u.lower() and "login" not in u.lower():
            continue  # the registry now tells us the registrar
        out.append(finding("info", "missing-info", f"Missing: {u}"))
    order = {"bad": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda f: order[f["sev"]])


STATUS_RANK = ["live", "in-progress", "paused", "stopped", "archived"]


def txt(x):
    """A note or unknown is a string or {"text": ..., "src": ...}."""
    return x if isinstance(x, str) else str(x.get("text", "")) if isinstance(x, dict) else str(x)


def group(g, repos):
    """A real project = the sum of its repos' facts; each item keeps the repo it came from."""
    rs = [repos[r] for r in g.get("repos", []) if r in repos]
    multi = len(rs) > 1
    out = {k: v for k, v in g.items() if not k.startswith("_")} | {"_file": g.get("_file")}
    def tag(items, r):
        return [dict(x, repo=r["name"], repo_id=r["id"]) for x in items]
    for k in ("links", "hosting", "services", "secrets", "emails", "domains", "renewals"):
        seen, acc = set(), []
        for r in rs:
            for x in tag(r.get(k, []), r):
                key = {"emails": lambda x: x.get("address", "").lower(), "domains": lambda x: (x.get("name") or "").split()[0].lower(),
                       "renewals": lambda x: (x.get("what"), x.get("date")), "links": lambda x: x.get("url")}.get(k, lambda x: json.dumps({kk: vv for kk, vv in x.items() if kk not in ("repo", "repo_id", "src")}, sort_keys=True))(x)
                if key in seen:
                    continue
                seen.add(key)
                acc.append(x)
        out[k] = acc
    out["notes"] = [(f"{r['name']}: " if multi else "") + txt(n) for r in rs for n in r.get("notes", [])]
    out["unknown"] = [(f"{r['name']}: " if multi else "") + txt(u) for r in rs for u in r.get("unknown", [])]
    fs = []
    for r in rs:
        for f in r.get("findings", []):
            fs.append(dict(f, text=(f"{r['name']}: " if multi else "") + f["text"], repo_id=r["id"]))
    out["findings"] = sorted(fs, key=lambda f: {"bad": 0, "warn": 1, "info": 2}[f["sev"]])
    out["dismissed"] = [dict(f, text=(f"{r['name']}: " if multi else "") + f["text"], repo_id=r["id"]) for r in rs for f in r.get("dismissed", [])]
    sts = [r.get("status") for r in rs if r.get("status")]
    out["status"] = g.get("status") or next((s for s in STATUS_RANK if s in sts), None)
    out["machines"] = sorted({m for r in rs for m in r.get("machines", [])})
    out["deploys"] = [dict(r["deploy"], repo=r["name"]) for r in rs if isinstance(r.get("deploy"), dict) and r["deploy"].get("how")]
    out["repo_list"] = [{"id": r["id"], "name": r["name"], "summary": r.get("summary"), "status": r.get("status"), "kind": r.get("kind"),
                         "repo": r.get("repo"), "checks": {"git": r["checks"].get("git"), "github": r["checks"].get("github")},
                         "bad": sum(f["sev"] == "bad" for f in r.get("findings", [])), "warn": sum(f["sev"] == "warn" for f in r.get("findings", [])),
                         "main": next((l["url"] for l in r.get("links", []) if l.get("kind") in ("prod", "store")), None)} for r in rs]
    out["checks"] = {"links": {u: v for r in rs for u, v in r["checks"]["links"].items()},
                     "domains": {d: v for r in rs for d, v in r["checks"]["domains"].items()}}
    out["repos"] = [r["id"] for r in rs]
    return out


def fkey(repo_id, f):
    """Stable id of an alert: numbers are blanked so "expires in 12 days" stays dismissed tomorrow."""
    return f"{repo_id}|{f['code']}|{re.sub(r'[0-9]+', '#', f['text'])}"


def load_dismissed():
    try:
        return json.loads(DISMISS_FILE.read_text())
    except Exception:
        return {}


def set_dismissed(key, text, on):
    with LOCK:
        d = load_dismissed()
        if on:
            d[key] = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "text": text}
        else:
            d.pop(key, None)
        DISMISS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = DISMISS_FILE.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False))
        os.replace(tmp, DISMISS_FILE)


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def inventory():
    c = load_state()
    dismissed = load_dismissed()
    for pid, g in list(c.get("git", {}).items()):   # a commit pushed since the last collection is no longer a problem
        if g.get("unpushed"):
            c["git"][pid] = collect.git_info(pid)
    projects = collect.load_projects()
    ids = {p["id"] for p in projects}
    for p in projects:
        p["checks"] = {
            "git": c.get("git", {}).get(p["id"]),
            "github": c.get("github", {}).get((p.get("repo") or "").lower()),
            "links": {l["url"]: c.get("links", {}).get(l["url"]) for l in p.get("links", []) if l.get("url")},
            "domains": {d["name"]: c.get("domains", {}).get(collect.apex(d["name"]) or "") for d in p.get("domains", []) if d.get("name")},
        }
        p["_renewals_src"] = p.get("renewals", [])
        p["renewals"] = renewals(p, c)
        fs = [dict(f, key=fkey(p["id"], f)) for f in audit(p, c)]
        p["findings"] = [f for f in fs if f["key"] not in dismissed]
        p["dismissed"] = [f for f in fs if f["key"] in dismissed]
        hidden = {f.get("what") for f in p["dismissed"]}
        for rn in p.get("renewals", []):
            rn["needs"] = needs_you(rn) and rn.get("what") not in hidden
        p.pop("_renewals_src", None)
    kinds = SETTINGS["index_types"]
    groups = [group(g, {p["id"]: p for p in projects}) for g in collect.load_groups()]
    in_group = {r for g in groups for r in g["repos"]}
    missing = [{"id": k, **v, "type": kinds[v["type"]]} for k, v in sorted(c.get("index", {}).items())
               if k not in ids and v.get("type") in kinds and not k.startswith(tuple(SETTINGS["index_skip"]))]
    loose = [p["id"] for p in projects if p["id"] not in in_group]
    owner = {r: g for g in groups for r in g["repos"]}
    released, seen = [], set()
    for p in projects:
        for d in p.get("domains", []):
            ap = collect.apex(d.get("name"))
            if not d.get("released") or not ap or ap in seen:
                continue
            seen.add(ap)
            r = c.get("domains", {}).get(ap) or {}
            exp = r.get("expires") or d.get("expires")
            g = owner.get(p["id"]) or {}
            released.append({"name": ap, "released": d["released"], "note": d.get("released_note"), "expires": exp,
                             "source": "registry (RDAP)" if r.get("expires") else ("entry" if exp else None),
                             "days": days_until(exp) if exp else None, "gone": r.get("http") == 404,
                             "registrar": d.get("registrar") or r.get("registrar"), "account": d.get("account"),
                             "project_id": g.get("id"), "project": d.get("released_project") or g.get("name") or p.get("name"), "src": d.get("src")})
    released.sort(key=lambda x: (x["days"] is None, x["days"] if x["days"] is not None else 0))
    return {"projects": groups, "repos": {p["id"]: p for p in projects}, "loose_repos": loose, "released_domains": released, "uncatalogued": missing, "collected_at": c.get("collected_at"),
            "agenda": c.get("agenda") if SETTINGS["calendar_url"] else {"disabled": True}, "refresh": {k: v for k, v in RUN.items()}}


def refresh_async():
    with LOCK:
        if RUN["running"]:
            return False
        RUN.update(running=True, started=now().isoformat(), error=None)

    def job():
        try:
            collect.collect()
        except Exception as e:
            RUN["error"] = str(e)[:300]
        finally:
            RUN["running"] = False

    threading.Thread(target=job, daemon=True).start()
    return True


def pull_entries():
    """Optional: entries pushed from another machine reach this instance. Fast-forward only, never on a dirty tree
    (someone may be editing here). The server reads the files on each request, so no restart."""
    git = ["git", "-C", str(HOME)]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}
    try:
        dirty = subprocess.run(git + ["status", "--porcelain", "--untracked-files=no"], capture_output=True,
                               text=True, timeout=20, env=env).stdout.strip()
        if not dirty:
            subprocess.run(git + ["pull", "--ff-only", "-q"], capture_output=True, timeout=60, env=env)
    except Exception:
        pass


def scheduler():
    while True:
        if SETTINGS["auto_pull"]:
            pull_entries()
        c = load_state()
        age = None
        if c.get("collected_at"):
            age = (now() - dt.datetime.fromisoformat(c["collected_at"])).total_seconds()
        if REFRESH_EVERY and (age is None or age > REFRESH_EVERY):
            refresh_async()
        time.sleep(600)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", cache="no-store"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        self.wfile.write(body)

    def host_ok(self):
        h = (self.headers.get("Host") or "").split(":")[0].lower()
        return h in ALLOWED_HOSTS

    def do_GET(self):
        if not self.host_ok():
            return self.send(421, {"error": "unknown host"})
        path = self.path.split("?")[0]
        if path == "/api/inventory":
            return self.send(200, inventory())
        if path == "/config.js":   # the settings the page needs (the CSP forbids inline scripts)
            ui = {"embed": EMBED, "reposDir": SETTINGS["repos_dir"].rstrip("/"), "machine": MACHINE,
                  "calendarPage": SETTINGS["calendar_page"], "refreshHours": SETTINGS["refresh_hours"]}
            return self.send(200, f"window.INVENTORY = {json.dumps(ui)};\n".encode(), TYPES[".js"])
        if path == "/api/status":
            return self.send(200, RUN)
        if path == "/" or path.startswith("/p/"):
            path = "/index.html"
        f = (STATIC / path.lstrip("/")).resolve()
        if not f.is_relative_to(STATIC.resolve()) or not f.is_file():
            return self.send(404, {"error": "not found"})
        cache = "no-cache" if f.suffix in (".html", ".js", ".css", ".webmanifest") else "max-age=86400"
        self.send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), cache)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.host_ok() or (origin and origin.split("//")[-1].split(":")[0].lower() not in ALLOWED_HOSTS):
            return self.send(403, {"error": "forbidden"})
        if self.path == "/api/refresh":
            started = refresh_async()
            return self.send(202, {"started": started, **RUN})
        if self.path == "/api/dismiss":
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                key, text, on = str(body["key"]), str(body.get("text", ""))[:500], bool(body.get("on", True))
            except Exception:
                return self.send(400, {"error": "expected {key, text, on}"})
            set_dismissed(key, text, on)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


def main():
    host, port = SETTINGS["host"], SETTINGS["port"]
    threading.Thread(target=scheduler, daemon=True).start()
    print(f"inventory on http://{host}:{port}, instance {HOME}", flush=True)
    ThreadingHTTPServer.request_queue_size = 128   # the default backlog of 5 overflows on a burst of requests, and the browser retries a refused connection 1 s later
    ThreadingHTTPServer((host, port), H).serve_forever()


if __name__ == "__main__":
    main()
