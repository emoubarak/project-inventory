# Instance

Your data and settings live in one folder that this repository never holds, set by `INVENTORY_HOME`
(default `~/.config/project-inventory`). A private git repository works well for it. The clone's own `instance/` folder is
ignored by git, so your data can also sit there: link it once with `ln -s "$PWD/instance" ~/.config/project-inventory`.
`project-inventory doctor` names the entries whose keys the page does not read.

| Path in the folder | Holds | Written by |
|---|---|---|
| `config.json` | settings (optional) | you |
| `projects/<slug>.json` | one real project and the repositories it groups | you |
| `repos/<owner>--<name>.json` | the facts of one repository | you, or `tools/` |
| `inventory-state/` | last collected checks and dismissed alerts (ignore it in git) | the app |

`PROJECT_INVENTORY_HOME` moves the instance folder (`INVENTORY_HOME` still works) and `PROJECT_INVENTORY_CONFIG` names
another settings file. Settings are read from `config.toml` or `config.json`, the same keys; with both, a `config.toml`
that sets at least one key wins.

## Settings

Each key of `config.json` can also be set as `INVENTORY_<KEY>` in the environment, which wins. `HOST` and `PORT` are read
too. An unknown key in the file stops the start. Keys starting with `_` are ignored (use them as comments).

| Key | Default | Meaning |
|---|---|---|
| `host`, `port` | `127.0.0.1`, `8490` | listening address |
| `allowed_hosts` | `[]` | extra `Host` names accepted (a reverse proxy or tailnet name) |
| `public_url` | `http://host:port` | address written in calendar reminders |
| `embed_origin` | empty | origin of a page allowed to frame the app and set its theme |
| `refresh_hours` | `6` | collection interval, `0` to collect only on "Check now" |
| `auto_pull` | `false` | fast-forward the instance repository every 10 minutes when its tree is clean |
| `repos_dir` | `~/repos` | local clones, at `<repos_dir>/<entry id>` |
| `index_file` | `<repos_dir>/INDEX.md` | list of local repositories, to report those without an entry |
| `index_command` | empty | program run before each collection to rebuild `index_file` |
| `index_types` | `project`, `local pilot`, `local study`, `folder without git` | index type to label; other types are not reported |
| `index_skip` | `[]` | id prefixes never reported |
| `own_prefixes` | `[]` | id prefixes of your own tools, live without a production link |
| `machine_name` | `this machine` | used in alert texts |
| `calendar_url` | empty | calendar API, empty means no reminders |
| `calendar_id`, `calendar_page` | `dashboard`, empty | calendar to write to, and its page to link |
| `timezone` | `UTC` | day boundary of reminders |
| `provider_aliases` | `[]` | `[["^regex", "Name"]]` for `tools/normalize.py` |
| `dns_aliases` | `{}` | `{"prefix": "Name"}` for registrar and DNS names |
| `renamed_repos` | `{}` | `{"old/id": "new/id"}` for `tools/apply_patches.py` |

Paths accept `~` and `$VARS`; relative ones start at the instance folder. Restart after editing.

Changing `machine_name` changes the text of two alerts, so an alert you had dismissed with the old name shows again.

## Entry format

Everything but `id` (repository) or `id`, `name`, `repos` (project) is optional. `src` says where a fact comes from.
The page reads these keys; others are kept in the file but not shown.

```json
{"id": "acme/shop", "name": "shop", "repo": "acme/shop", "kind": "saas", "status": "live", "summary": "",
 "links": [{"label": "Website", "kind": "prod", "url": "https://shop.example.com/", "check": true, "src": ""}],
 "hosting": [{"provider": "", "what": "", "account": "", "plan": "", "cost": "", "src": ""}],
 "domains": [{"name": "example.com", "registrar": "", "dns": "", "account": "", "expires": "2030-01-31",
              "auto_renew": false, "track": true, "let_expire": false, "released": null, "src": ""}],
 "services": [{"provider": "", "use": "", "account": "", "src": ""}],
 "emails": [{"address": "", "use": "", "src": ""}],
 "secrets": [{"path": "where the file is", "holds": "variable names, never values", "src": ""}],
 "renewals": [{"what": "", "type": "domain|hosting|subscription|key|account", "date": "2030-01-31", "cost": "",
               "provider": "", "auto_renew": false, "src": ""}],
 "deploy": {"how": "", "src": ""},
 "notes": [], "unknown": []}
```

More fields: `released` is a date (`"2030-01-31"`) that lists the domain under Released domains, with optional
`released_note` and `released_project` (name shown when the domain sits in a shared repository). `track: false` and
`let_expire: true` work on `renewals` items as they do on domains. A renewal that is not a domain, certificate or key and
whose `cost` contains `/month` is recurring: it never counts as expired and its date rolls forward to the next charge.

`kind`: `saas`, `site`, `client-site`, `mobile-app`, `tool`. `status`: `live`, `in-progress`, `paused`, `stopped`,
`archived`. Link `kind`: `prod`, `staging`, `admin`, `console`, `store`, `repo`, `docs`, `analytics`, `other`.

A project: `{"id": "shop", "name": "Shop", "summary": "", "section": "business", "order": 1, "repos": ["acme/shop"]}`,
with `section` `business` or `tools`.

`index_file` is a Markdown table with rows `| owner/name | type | origin | last change |`.

## Calendar API

Reminders need a server that answers:

- `GET /api/events?from=YYYY-MM-DD&to=YYYY-MM-DD` with `{"events": [{"title", "note", "start", "calId", "href", "etag"}]}`
- `POST /api/events` with `{"calId", "title", "note", "where", "repo", "allDay", "start", "end"}`
- `DELETE /api/events` with `{"href", "etag"}`

Requests carry `X-Dashboard: 1`. [agentdesk](https://github.com/mahdidaemon/agentdesk) provides this API.

## Embedding

With `embed_origin` set, the framed page posts `{hub: "ready"}` to that origin and applies `{hub: "theme", theme}`
messages from it.
