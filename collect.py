#!/usr/bin/env python3
"""Inventory collector: everything an API or the disk can tell, refreshed on demand.

Reads the curated entries in projects/*.json, then gathers per project:
  - local git: last commit, branch, uncommitted files
  - GitHub (one GraphQL call): visibility, archived, open issues, CI state of the default branch
  - each link: HTTP status, final URL, response time, TLS certificate expiry
  - each domain: registration expiry (RDAP: the registry from the IANA bootstrap, else rdap.org)
plus the list of local repos that have no inventory entry (from the optional index file, see docs/instance.md),
then syncs the calendar reminders of the renewals (reminders.py).
Writes inventory-state/collected.json in the instance folder (config.py). No dependency outside the standard library.
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python3 -I drops the script folder from the path
from config import HOME, SETTINGS  # noqa: E402
from config import path as setting_path

REPOS = setting_path(SETTINGS["repos_dir"])
INDEX = setting_path(SETTINGS["index_file"]) if SETTINGS["index_file"] else REPOS / "INDEX.md"
INDEX_COMMAND = setting_path(SETTINGS["index_command"]) if SETTINGS["index_command"] else None
STATE = HOME / "inventory-state"
UA = "inventory-check/1.0"


def load_groups():
    """Real projects (projects/*.json): a name, a summary and the repos they are made of."""
    out = []
    for f in sorted((HOME / "projects").glob("*.json")):
        try:
            g = json.loads(f.read_text())
            g["_file"] = f.name
            out.append(g)
        except Exception as e:
            out.append({"id": f.stem, "name": f.stem, "repos": [], "_error": str(e)[:120], "_file": f.name})
    return sorted(out, key=lambda g: g.get("order", 99))


def load_projects():
    """Repo entries (repos/*.json): the facts, one file per repo."""
    out = []
    for f in sorted((HOME / "repos").glob("*.json")):
        try:
            p = json.loads(f.read_text())
            if not isinstance(p, dict) or not p.get("id"):
                raise ValueError("no id")
        except Exception as e:  # one broken file (or one being saved) must not take the whole app down
            p = {"id": f.stem.replace("--", "/", 1), "name": f.stem, "_error": str(e)[:120]}
        for k in ("links", "hosting", "domains", "services", "emails", "secrets", "renewals"):
            p[k] = [x for x in p.get(k) or [] if isinstance(x, dict)]
        p["links"] = [l for l in p["links"] if l.get("url")]
        p["emails"] = [e for e in p["emails"] if e.get("address")]
        p["domains"] = [d for d in p["domains"] if d.get("name")]
        p["_file"] = f.name
        out.append(p)
    return out


def sh(args, cwd=None, timeout=20):
    try:
        # GIT_OPTIONAL_LOCKS=0: a `git status` killed by this timeout would leave an orphan index.lock in the repo
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def git_info(pid):
    path = REPOS / pid
    bare = not (path / ".git").exists() and (path / "HEAD").is_file() and (path / "objects").is_dir()   # a bare repository
    if not (path / ".git").exists() and not bare:
        return {"present": path.exists(), "git": False}
    last = sh(["git", "log", "-1", "--format=%cI%x09%s"], cwd=path)
    status = sh(["git", "status", "--porcelain"], cwd=path)
    branch = sh(["git", "branch", "--show-current"], cwd=path)
    ahead = sh(["git", "rev-list", "--count", "@{u}..HEAD"], cwd=path)
    remote = sh(["git", "remote"], cwd=path)
    d = {"present": True, "git": True, "bare": bare, "branch": branch, "remote": bool(remote),
         "dirty": len(status.splitlines()) if status else 0,
         "unpushed": int(ahead) if ahead and ahead.isdigit() else None}
    if last:
        date, _, subject = last.partition("\t")
        d["last_commit"] = date
        d["last_subject"] = subject[:120]
    return d


def ci_from_runs(runs):
    """Latest run of each workflow: a newer green run (workflow_dispatch, rerun) makes an older red one irrelevant."""
    latest = {}
    for r in runs or []:
        k = r.get("workflow_id") or r.get("name")
        if k is not None and (k not in latest or (r.get("created_at") or "") > (latest[k].get("created_at") or "")):
            latest[k] = r
    if not latest:
        return None
    return "FAILURE" if any(r.get("conclusion") in ("failure", "timed_out", "startup_failure") for r in latest.values()) else "SUCCESS"


def latest_ci_state(slug, branch):
    try:
        q = urllib.parse.urlencode({"branch": branch or "main", "per_page": 50})
        raw = subprocess.run(["gh", "api", f"repos/{slug}/actions/runs?{q}"], capture_output=True, text=True, timeout=30).stdout
        return ci_from_runs((json.loads(raw) if raw else {}).get("workflow_runs"))
    except Exception:
        return None


def github_info(slugs):
    slugs = sorted({s for s in slugs if s and "/" in s})
    out = {}
    for i in range(0, len(slugs), 40):
        chunk = slugs[i:i + 40]
        parts = []
        for j, s in enumerate(chunk):
            owner, name = s.split("/", 1)
            parts.append(
                f'r{j}: repository(owner:{json.dumps(owner)}, name:{json.dumps(name)}) {{ nameWithOwner url isPrivate isArchived '
                'pushedAt homepageUrl issues(states:OPEN){totalCount} pullRequests(states:OPEN){totalCount} '
                'defaultBranchRef{ name target{ ... on Commit{ committedDate statusCheckRollup{state} } } } }')
        q = "{" + " ".join(parts) + "}"
        try:  # a missing repo makes gh exit 1, but stdout still holds the partial data and the per-repo errors
            raw = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"], capture_output=True, text=True, timeout=60).stdout
        except Exception:
            raw = None
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {}
        data = body.get("data") or {}
        missing = {e["path"][0] for e in body.get("errors", []) if e.get("type") == "NOT_FOUND" and e.get("path")}
        for j, s in enumerate(chunk):
            r = data.get(f"r{j}")
            if not r:
                # "not found" only when GitHub says so for this repo; an expired token or no network proves nothing
                out[s.lower()] = {"found": False} if f"r{j}" in missing else {"found": None, "check_failed": True}
                continue
            br = r.get("defaultBranchRef") or {}
            tgt = br.get("target") or {}
            ci = (tgt.get("statusCheckRollup") or {}).get("state")
            if ci in ("FAILURE", "ERROR"):
                # The commit roll-up keeps an old failed run even after a newer run (workflow_dispatch) passed on the same commit.
                ci = latest_ci_state(s, br.get("name")) or ci
            out[s.lower()] = {
                "found": True, "url": r["url"], "private": r["isPrivate"], "archived": r["isArchived"],
                "pushed_at": r["pushedAt"], "homepage": r.get("homepageUrl") or None,
                "issues": r["issues"]["totalCount"], "prs": r["pullRequests"]["totalCount"],
                "default_branch": br.get("name"),
                "ci": ci,
            }
    return out


def tls_expiry(host, port):
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=6) as s:
            with ctx.wrap_socket(s, server_hostname=host) as t:
                cert = t.getpeercert()
        f = lambda v: dt.datetime.strptime(v, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt.timezone.utc).isoformat()
        return f(cert["notAfter"]), f(cert["notBefore"])
    except Exception:
        return None, None


# Not worth an HTTP check from a script: private GitHub pages answer 404 without a session, local dev servers are off.
SKIP_HOSTS = ("github.com", "localhost", "127.0.0.1")


def checkable(url):
    h = (urllib.parse.urlsplit(url).hostname or "").lower()
    return url.startswith(("http://", "https://")) and not any(h == s or h.endswith("." + s) for s in SKIP_HOSTS)


def check_url(url, tries=2):
    t0 = time.time()
    res = {"url": url, "checked": dt.datetime.now(dt.timezone.utc).isoformat()}
    for attempt in range(tries):  # a second try: one lost request is not an outage
        res.pop("error", None)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, timeout=12, context=ctx) as r:
                res["status"] = r.status
                res["final"] = r.geturl()
        except urllib.error.HTTPError as e:
            res["status"] = e.code
            res["final"] = e.geturl()
        except Exception as e:
            res["error"] = (str(getattr(e, "reason", e)) or type(e).__name__)[:160]
        if "error" not in res:
            break
        if attempt + 1 < tries:
            time.sleep(3)
            res["retried"] = True
    res["ms"] = int((time.time() - t0) * 1000)
    u = urllib.parse.urlsplit(url)
    if u.scheme == "https" and u.hostname:
        res["tls_expires"], res["tls_starts"] = tls_expiry(u.hostname, u.port or 443)
    return res


def apex(name):
    """Registrable domain of a host: 'cards.example.com (+ www)' -> 'example.com'."""
    n = (name or "").strip().split()[0].lower().strip(".") if (name or "").strip() else ""
    parts = n.split(".")
    if len(parts) < 2 or not re.fullmatch(r"[a-z0-9.-]+", n) or re.fullmatch(r"[0-9.]+", n):
        return None
    two_level = {"co.uk", "com.au", "co.ma", "net.ma", "org.ma", "com.br"}
    k = 3 if ".".join(parts[-2:]) in two_level else 2
    return ".".join(parts[-k:])


def rdap(domain, tries=3):
    for i in range(tries):
        r = _rdap(domain)
        if r.get("http") != 429:
            return r
        time.sleep(3 * (i + 1))
    return r


_BOOT = {}


def rdap_base(tld):
    """Registry RDAP server for a TLD, from the IANA bootstrap file (rdap.org as a fallback)."""
    if not _BOOT:
        try:
            with urllib.request.urlopen(urllib.request.Request("https://data.iana.org/rdap/dns.json", headers={"User-Agent": UA}), timeout=15) as r:
                for tlds, urls in json.load(r)["services"]:
                    for t in tlds:
                        _BOOT[t] = urls[0]
        except Exception:
            return None  # retried on the next call, never cached as a failure
    return _BOOT.get(tld)


def _rdap(domain):
    base = rdap_base(domain.rsplit(".", 1)[-1])
    if not base and _BOOT:
        return {"domain": domain, "error": "registry publishes no expiry date (no RDAP for this TLD)", "no_rdap": True}
    url = (base.rstrip("/") + f"/domain/{domain}") if base else f"https://rdap.org/domain/{domain}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rdap+json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.load(r)
        ev = {e.get("eventAction"): e.get("eventDate") for e in d.get("events", [])}
        regs = [e for e in d.get("entities", []) if "registrar" in (e.get("roles") or [])]
        name = None
        if regs:
            for item in (regs[0].get("vcardArray") or [None, []])[1]:
                if item[0] == "fn":
                    name = item[3]
        return {"domain": domain, "expires": ev.get("expiration"), "registered": ev.get("registration"), "status": d.get("status", []),
                "registrar": name, "nameservers": [n.get("ldhName", "").lower() for n in d.get("nameservers", [])]}
    except urllib.error.HTTPError as e:
        return {"domain": domain, "http": e.code, "error": f"HTTP {e.code}"}
    except Exception as e:
        return {"domain": domain, "error": (str(getattr(e, "reason", e)) or type(e).__name__)[:120]}


def refresh_index():
    """Run the optional index command so a repo created since the last collection is listed. Bounded, and a failure never
    stops the collection."""
    if not INDEX_COMMAND:
        return {"ok": True, "skipped": True}
    t0 = time.time()
    try:
        r = subprocess.run([str(INDEX_COMMAND)], capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        err = None if r.returncode == 0 else (r.stderr or r.stdout or f"exit {r.returncode}").strip()[-200:]
    except Exception as e:
        err = (str(e) or type(e).__name__)[:200]
    return {"ok": err is None, "error": err, "seconds": round(time.time() - t0, 1)}


def index_repos():
    """Repos listed in the index file, a Markdown table `| owner/name | type | origin | last change |`."""
    out = {}
    if not INDEX.exists():
        return out
    for line in INDEX.read_text().splitlines():
        m = re.match(r"^\| ([\w.-]+/[\w.-]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", line)
        if m:
            out[m.group(1)] = {"type": m.group(2).strip(), "origin": m.group(3).strip(), "last": m.group(4).strip()}
    return out


def tailnet_offline():
    """Tailnet hosts reported offline right now (a laptop asleep or off): their links are down on purpose, not broken."""
    try:
        d = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=10).stdout)
        return {p["DNSName"].rstrip(".").lower() for p in (d.get("Peer") or {}).values() if not p.get("Online") and p.get("DNSName")}
    except Exception:
        return set()


def collect():
    projects = load_projects()
    refreshed = refresh_index()   # before index_repos(): a new repo shows up in "uncatalogued" at this collection
    links, domains = set(), set()
    for p in projects:
        for l in p.get("links", []):
            if checkable(l.get("url", "")) and l.get("check", True):
                links.add(l["url"])
        for d in p.get("domains", []):
            if apex(d.get("name")):
                domains.add(apex(d["name"]))
    with cf.ThreadPoolExecutor(24) as ex:
        fut_links = {u: ex.submit(check_url, u) for u in sorted(links)}
        with cf.ThreadPoolExecutor(3) as slow:  # rdap.org rate-limits bursts
            fut_dom = {d: slow.submit(rdap, d) for d in sorted(domains)}
        fut_git = {p["id"]: ex.submit(git_info, p["id"]) for p in projects}
        gh = github_info([p.get("repo") for p in projects])
        out = {
            "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "links": {u: f.result() for u, f in fut_links.items()},
            "domains": {d: f.result() for d, f in fut_dom.items()},
            "git": {k: f.result() for k, f in fut_git.items()},
            "github": gh,
            "index": index_repos(),
            "index_refresh": refreshed,
        }
    offline = tailnet_offline()
    for r in out["links"].values():
        if r.get("error") and (urllib.parse.urlsplit(r["url"]).hostname or "").lower() in offline:
            r["host_offline"] = True
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"collected.json.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(out, indent=1))
    os.replace(tmp, STATE / "collected.json")
    try:   # calendar reminders for the deadlines just read (reminders.py); a failure is recorded, never raised
        import reminders
        out["agenda"] = reminders.sync(projects, out)
    except Exception as e:
        out["agenda"] = {"error": f"reminders failed: {str(e)[:160]}"}
    tmp.write_text(json.dumps(out, indent=1))
    os.replace(tmp, STATE / "collected.json")
    return out


if __name__ == "__main__":
    t = time.time()
    o = collect()
    print(f"{len(o['links'])} links, {len(o['domains'])} domains, {len(o['github'])} repos in {time.time() - t:.0f}s")
