# project-inventory

One page per project: where it runs, its links, hosts, domains, services, accounts, renewal dates, and what needs
fixing. For someone who runs many small projects, their own or their clients', and can no longer remember which
registrar, host or login email each one uses.

![A project page of the demo: alerts, then where it is online, hosted and registered](docs/screenshot.png)

The screenshot is the built-in demo, with invented data.

## What it does

- A project groups its repositories (an app and its website are one project).
- Facts are plain JSON files you edit or generate, one per repository, each with its source.
- Checks run every 6 hours and on demand: links (status, TLS expiry), domain expiry and registrar over RDAP, local git
  state, GitHub visibility, issues and CI.
- Views across projects: Problems, Renewals, Accounts, Released domains. Alerts can be dismissed and restored.
- Optional calendar reminders 30 and 7 days before a deadline, and optional embedding in another page.

It stores where secrets live (file paths and variable names), never their values.

## Install

Python 3.9 or later, standard library only. `git` for the local state and the [GitHub CLI](https://cli.github.com)
(`gh auth login`) for GitHub checks.

```sh
git clone https://github.com/emoubarak/project-inventory && cd project-inventory
python3 demo.py            # http://127.0.0.1:8490, invented data
```

"Check now" in the demo checks the invented addresses for real, so their status changes.

## Use

Create your instance folder with one repository entry and one project:

```sh
export INVENTORY_HOME=~/inventory
mkdir -p $INVENTORY_HOME/repos $INVENTORY_HOME/projects
echo '{"id": "you/site", "name": "site", "repo": "you/site", "status": "live",
  "links": [{"kind": "prod", "url": "https://example.com/"}],
  "domains": [{"name": "example.com"}]}' > $INVENTORY_HOME/repos/you--site.json
echo '{"id": "site", "name": "My site", "repos": ["you/site"]}' > $INVENTORY_HOME/projects/site.json
python3 server.py
```

The first collection starts with the server. Settings and the entry format: [docs/instance.md](docs/instance.md).
A systemd user unit: [docs/inventory.service](docs/inventory.service).

Tools, run from the engine with the same `INVENTORY_HOME`:

| Command | Does |
|---|---|
| `python3 collect.py` | one collection |
| `python3 reminders.py --dry-run` | shows the calendar changes without making them |
| `python3 tools/normalize.py` | shortens provider names so Accounts groups them |
| `python3 tools/import_overlay.py file.json` | writes a batch of entries, refusing values that look like secrets |
| `python3 tools/apply_patches.py gaps.json` | merges missing facts into existing entries |

## Scope

- Owns one page of facts per project, the checks behind it, the alerts and the renewal dates.
- Does not discover hosts or accounts, renew or change anything at a provider, or store secret values.
- Works with a calendar API if `calendar_url` is set, for example [agentdesk](https://github.com/emoubarak/agentdesk). Without it, no reminders are created.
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

## Licence

MIT. Third-party notices in [NOTICE.md](NOTICE.md).
