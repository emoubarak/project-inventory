<div align="center">

# project-inventory

**One self-hosted page per project: hosts, domains, TLS/RDAP expiry checks, accounts, CI state, and secret locations (never secret values).**

[![License: MIT](https://img.shields.io/badge/license-MIT-3a9bff)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3a9bff)
![Zero Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-30d158)

<p>
  <a href="#install">Quick Start</a> ·
  <a href="#what-it-does">Features</a>
</p>

<img src="docs/screenshot.png" alt="project-inventory demo page showing alerts, hosting, domains, and renewal dates" width="90%">

</div>

---

- **Everything in one place:** links, hosts, domains, services, login emails, and renewal dates across personal and client projects.
- **Proactive checks every 6 hours:** verifies HTTP status, TLS certificates, RDAP domain expirations, local git state, and GitHub CI.
- **Zero secrets stored:** records where secrets live (file paths and env var names), never their values.

The facts are plain JSON files that you write or generate; nothing discovers hosts or accounts for you.

## Install

Linux, Python 3.9 or later (3.11 for a `config.toml`), standard library only. `git` for the local state and the
[GitHub CLI](https://cli.github.com) (`gh auth login`) for GitHub checks.

```sh
git clone https://github.com/mahdidaemon/project-inventory && cd project-inventory
mkdir -p ~/.local/bin
ln -s "$PWD/project-inventory" ~/.local/bin/project-inventory
project-inventory serve --demo     # invented data
```

```
inventory on http://127.0.0.1:8490, instance /tmp/inventory-demo-XXXXXXXX
```

"Check now" in the demo checks the invented addresses for real, so their status changes.

Then set up your own:

```sh
project-inventory install          # config and systemd user unit; --enable starts it
project-inventory doctor
```

## What it does

- A project groups its repositories (an app and its website are one project).
- Facts are plain JSON files you edit or generate, one per repository, each with its source.
- Checks run every 6 hours and on demand: links (status, TLS expiry), domain expiry and registrar over RDAP, local git
  state, GitHub visibility, issues and CI.
- Views across projects: Problems, Renewals, Accounts, Released domains. Alerts can be dismissed and restored.
- Optional calendar reminders 30 and 7 days before a deadline, and optional embedding in another page.

Secrets: only file paths and variable names are stored.

## Use

Add one repository entry and one project to your instance folder:

```sh
export PROJECT_INVENTORY_HOME=~/inventory
mkdir -p $PROJECT_INVENTORY_HOME/repos $PROJECT_INVENTORY_HOME/projects
echo '{"id": "you/site", "name": "site", "repo": "you/site", "status": "live",
  "links": [{"kind": "prod", "url": "https://example.com/"}],
  "domains": [{"name": "example.com"}]}' > $PROJECT_INVENTORY_HOME/repos/you--site.json
echo '{"id": "site", "name": "My site", "repos": ["you/site"]}' > $PROJECT_INVENTORY_HOME/projects/site.json
project-inventory serve
```

The first collection starts with the server.

| Command | Does |
|---|---|
| `project-inventory collect` | one collection |
| `project-inventory reminders --dry-run` | shows the calendar changes without making them |
| `project-inventory normalize` | shortens provider names so Accounts groups them |
| `project-inventory import-overlay file.json` | writes a batch of entries, refusing values that look like secrets |
| `project-inventory apply-patches gaps.json` | merges missing facts into existing entries |

## Configuration

`config.toml` or `config.json` in `~/.config/project-inventory`, or in the folder `PROJECT_INVENTORY_HOME` (the older
`INVENTORY_HOME` still works), or the file named by `PROJECT_INVENTORY_CONFIG`. Settings and the entry format:
[docs/instance.md](docs/instance.md). A hand-written systemd unit: [docs/inventory.service](docs/inventory.service).

## Scope

- Owns one page of facts per project, the checks behind it, the alerts and the renewal dates.
- Does not discover hosts or accounts, renew or change anything at a provider, or store secret values.

## Works with

Each one is optional.

- Works with a calendar API if `calendar_url` is set, for example [agentdesk](https://github.com/mahdidaemon/agentdesk). Without it, no reminders are created.
- Works with `git` and `gh` if present. Without them, local state and GitHub facts are missing.
- Works with `tailscale` if present, to tell a sleeping host from a broken link. Without it, its links show as errors.

## Data sources

Links checked 2026-12-24.

- Project facts: your JSON files.
- Domain expiry and registrar: [RDAP](https://about.rdap.org/), server taken from the [IANA bootstrap file](https://data.iana.org/rdap/dns.json), with `rdap.org` as fallback.
- Link status and TLS expiry: direct HTTPS requests to your URLs.
- GitHub visibility, issues and CI: official [GraphQL](https://docs.github.com/en/graphql) and REST APIs through [`gh`](https://cli.github.com/manual/).
- Git state: your local clones.
- Calendar: the API described in [docs/instance.md](docs/instance.md#calendar-api).

## Tests

```sh
python3 -m unittest discover -s tests
```

They run offline, against a fake calendar and temporary instances.

## Design

| File | Role |
|---|---|
| `config.py` | settings and the instance folder |
| `collect.py` | gathers what the network and the disk can tell into `inventory-state/collected.json` |
| `server.py` | computes alerts and renewals on each request, serves the page |
| `reminders.py` | keeps calendar events in step with the deadlines |
| `static/` | the page, without a build step, installable as a web app |

A fact no source gives stays out of the entry; list it under `unknown` and the page shows it as missing.

## Known limits

- No login. It listens on `127.0.0.1` by default; expose it only on a private network.
- Domains whose registry has no RDAP need `expires` written in the entry.
- `github.com`, `localhost` and `127.0.0.1` links are not checked.
- Entries are written by hand or by your own scripts; nothing discovers hosts or accounts for you.
- Calendar reminders need an API of the shape in [docs/instance.md](docs/instance.md#calendar-api), not CalDAV or Google
  Calendar directly.

## License

MIT. Third-party notices in [NOTICE.md](NOTICE.md).
