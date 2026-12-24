"""Settings of one installation, kept outside the engine (see docs/instance.md).

PROJECT_INVENTORY_HOME (older name, still read: INVENTORY_HOME; default ~/.config/project-inventory) is the instance
folder: config.toml or config.json, projects/, repos/ and inventory-state/. PROJECT_INVENTORY_CONFIG names another
file. Each setting below can be set in the file or with INVENTORY_<NAME> in the environment
(the environment wins; lists and tables are written as JSON there). HOST and PORT are read too.
"""
import json
import os
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("PROJECT_INVENTORY_HOME") or os.environ.get("INVENTORY_HOME")
            or os.path.join(os.environ.get("XDG_CONFIG_HOME") or "~/.config", "project-inventory")).expanduser()

DEFAULTS = {
    "host": "127.0.0.1",
    "port": 8490,
    "allowed_hosts": [],       # extra Host names the server answers to (localhost and `host` are always accepted)
    "embed_origin": "",        # origin of a page allowed to show the app in an iframe and to set its theme
    "public_url": "",          # address you open, written in calendar reminders (default: http://host:port)
    "refresh_hours": 6.0,      # 0: collect only on "Check now"
    "auto_pull": False,        # `git pull --ff-only` in the instance folder every 10 minutes, on a clean tree
    "repos_dir": "~/repos",    # local clones, one folder per entry id (owner/name)
    "index_file": "",          # list of local repos, to report those without an entry (default: repos_dir/INDEX.md)
    "index_command": "",       # program that regenerates index_file before each collection
    "index_types": {"project": "project", "local pilot": "local pilot", "local study": "local study",
                    "folder without git": "folder without git"},   # type in the index -> label; other types are ignored
    "index_skip": [],          # id prefixes never reported as missing an entry
    "own_prefixes": [],        # id prefixes of your own tools: live without a production link is fine
    "machine_name": "this machine",
    "calendar_url": "",        # calendar API base address; empty: no calendar reminders, no request
    "calendar_id": "dashboard",
    "calendar_page": "",       # page of your calendar, linked from the Renewals view
    "timezone": "UTC",
    "provider_aliases": [],    # [[regex on the lowercased provider, short name]], tried before the built-in ones
    "dns_aliases": {},         # {lowercased prefix: short name} for domain registrar and dns
    "renamed_repos": {},       # {old entry id: new entry id}, used by tools/apply_patches.py
}


def config_file():
    """PROJECT_INVENTORY_CONFIG, else config.toml or config.json of the instance."""
    named = os.environ.get("PROJECT_INVENTORY_CONFIG")
    if named:
        return Path(named).expanduser()
    toml, old = HOME / "config.toml", HOME / "config.json"
    # config.json is the older format and stays read; a config.toml next to it wins only if it sets something
    if old.is_file() and not (toml.is_file() and read(toml)):
        return old
    return toml


def read(f):
    """A .toml or .json settings file; {} when it does not exist."""
    if not f.is_file():
        return {}
    if f.suffix == ".toml":
        import tomllib  # Python 3.11
        return tomllib.loads(f.read_text())
    return json.loads(f.read_text())


def _load():
    out = dict(DEFAULTS)
    f = config_file()
    data = read(f)
    unknown = sorted(k for k in data if k not in DEFAULTS and not k.startswith("_"))
    if unknown:
        raise ValueError(f"{f}: unknown setting(s) {', '.join(unknown)}")
    out.update({k: v for k, v in data.items() if k in DEFAULTS})
    env = {"HOST": "host", "PORT": "port"} | {f"INVENTORY_{k.upper()}": k for k in DEFAULTS}
    for name, key in env.items():
        v = os.environ.get(name)
        if v is None:
            continue
        kind = type(DEFAULTS[key])
        out[key] = v if kind is str else v.strip().lower() in ("1", "true", "yes") if kind is bool else \
            json.loads(v) if kind in (list, dict) else kind(v)
    return out


SETTINGS = _load()


def path(value):
    """A path from the settings: ~ and environment variables expanded, relative paths start at the instance."""
    p = Path(os.path.expandvars(str(value))).expanduser()
    return p if p.is_absolute() else HOME / p
