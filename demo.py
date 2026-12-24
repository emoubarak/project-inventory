#!/usr/bin/env python3
"""Start the app on an invented instance: four projects on reserved domains, deadlines relative to today, no network check.

  python3 demo.py            then open http://127.0.0.1:8490
  PORT=9000 python3 demo.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

NOW = dt.datetime.now(dt.timezone.utc)


def day(n):
    return (NOW + dt.timedelta(days=n)).date().isoformat()


def stamp(n):
    return (NOW + dt.timedelta(days=n)).isoformat()


REPOS = [
    {"id": "acme/shop", "name": "shop", "repo": "acme/shop", "kind": "saas", "status": "live", "summary": "Web shop and its checkout.",
     "links": [{"label": "Website", "kind": "prod", "url": "https://shop.example.com/", "src": "README"},
               {"label": "Admin", "kind": "admin", "url": "https://shop.example.com/admin", "src": "README"}],
     "hosting": [{"provider": "Hetzner", "what": "One small server", "account": "ops@example.com", "cost": "5 EUR/month", "src": "invoice"}],
     "domains": [{"name": "example.com", "registrar": "Example Registrar", "dns": "Cloudflare", "account": "ops@example.com",
                  "expires": day(12), "auto_renew": False, "src": "registrar console"}],
     "services": [{"provider": "Payment provider", "use": "Card payments", "account": "billing@example.com", "src": "README"}],
     "emails": [{"address": "ops@example.com", "use": "Hosting and domain logins", "src": "README"}],
     "secrets": [{"path": "~/secrets/shop/.env", "holds": "PAYMENT_KEY, SMTP_PASSWORD", "src": "README"}],
     "renewals": [{"what": "Payment API key", "type": "key", "date": day(33), "provider": "Payment provider", "src": "console"},
                  {"what": "Hosting plan", "type": "subscription", "date": day(8), "cost": "5 EUR/month", "provider": "Hetzner", "src": "invoice"}],
     "deploy": {"how": "Push to main, CI deploys", "src": "ci.yml"}},
    {"id": "acme/shop-app", "name": "shop-app", "repo": "acme/shop-app", "kind": "mobile-app", "status": "in-progress",
     "summary": "Mobile app of the shop.", "unknown": ["Store account login"]},
    {"id": "acme/garden-site", "name": "garden-site", "repo": "acme/garden-site", "kind": "client-site", "status": "live",
     "summary": "One-page site for a gardener.",
     "links": [{"label": "Website", "kind": "prod", "url": "https://garden.example.net/", "src": "README"}],
     "hosting": [{"provider": "OVH", "what": "Shared hosting", "account": "ops@example.com", "src": "invoice"}],
     "domains": [{"name": "example.net", "registrar": "Example Registrar", "expires": day(200), "auto_renew": True, "src": "console"},
                 {"name": "example.org", "registrar": "Example Registrar", "expires": day(60), "track": False,
                  "released": day(-30), "released_note": "Old campaign, not renewed.", "src": "console"}]},
    {"id": "acme/backup-tool", "name": "backup-tool", "repo": "acme/backup-tool", "kind": "tool", "status": "paused",
     "summary": "Nightly backup script.",
     "services": [{"provider": "Object storage", "use": "Backup copies", "src": "README"}]},
]

PROJECTS = [
    {"id": "shop", "name": "Shop", "summary": "Web shop and mobile app.", "section": "business", "order": 1, "repos": ["acme/shop", "acme/shop-app"]},
    {"id": "garden", "name": "Garden client", "summary": "Client website.", "section": "business", "order": 2, "repos": ["acme/garden-site"]},
    {"id": "backup", "name": "Backup tool", "section": "tools", "order": 3, "repos": ["acme/backup-tool"]},
]


def link(url, status, ms):
    return {"url": url, "status": status, "ms": ms, "final": url, "tls_starts": stamp(-30), "tls_expires": stamp(60)}


def collected():
    git = {r["id"]: {"present": True, "git": True, "branch": "main", "remote": True, "dirty": 0, "unpushed": 0,
                     "last_commit": stamp(-2)} for r in REPOS}
    github = {r["repo"]: {"found": True, "url": f"https://github.com/{r['repo']}", "private": True, "archived": False,
                          "ci": "FAILURE" if r["name"] == "shop-app" else "SUCCESS", "default_branch": "main", "issues": 0, "prs": 0}
              for r in REPOS}
    links = [link("https://shop.example.com/", 200, 180), link("https://shop.example.com/admin", 401, 160),
             link("https://garden.example.net/", 503, 900)]
    return {"collected_at": NOW.isoformat(), "links": {x["url"]: x for x in links}, "domains": {}, "git": git, "github": github,
            "index": {"acme/new-idea": {"type": "project", "origin": "local", "last": day(-1)}}}


def write(home):
    for folder, items, key in (("repos", REPOS, lambda x: x["id"].replace("/", "--")), ("projects", PROJECTS, lambda x: x["id"])):
        (home / folder).mkdir(parents=True, exist_ok=True)
        for x in items:
            (home / folder / f"{key(x)}.json").write_text(json.dumps(x, indent=2) + "\n")
    (home / "inventory-state").mkdir(exist_ok=True)
    (home / "inventory-state" / "collected.json").write_text(json.dumps(collected(), indent=1))


def main():
    home = Path(tempfile.mkdtemp(prefix="inventory-demo-"))
    write(home)
    env = {k: v for k, v in os.environ.items() if not k.startswith("INVENTORY_")}
    env.pop("PROJECT_INVENTORY_CONFIG", None)
    env.update(PROJECT_INVENTORY_HOME=str(home), INVENTORY_HOME=str(home), INVENTORY_REFRESH_HOURS="0")
    server = str(Path(__file__).resolve().parent / "server.py")
    os.execve(sys.executable, [sys.executable, server], env)


if __name__ == "__main__":
    main()
