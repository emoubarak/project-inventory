#!/usr/bin/env python3
"""Calendar reminders for every deadline the inventory knows (domains, subscriptions, keys, hosting).

Off unless `calendar_url` is set. Called by collect.py after each collection; also usable by hand:
  python3 reminders.py            sync now (uses the last inventory-state/collected.json)
  python3 reminders.py --dry-run  show what would be created or removed, touch nothing

Rules:
  - one all-day event in the calendar `calendar_id`, linked to the repo, 30 days and 7 days before a deadline
    that does not renew by itself; 7 days before for the others (auto-renew on, a monthly charge, something left to expire on purpose);
  - TLS certificates are not deadlines (they renew themselves, the audit flags a stuck renewal), an undated or past deadline has nothing to remind;
  - a reminder date already past, with the deadline still ahead, is created for today (nobody is told "too late" silently);
  - no duplicate: every event carries a marker line in its note ("inventory-reminder:<id>:<days>"); an event with the marker
    is left alone wherever it was moved, and an event written by hand for the same subject close to the deadline counts as the 7-day reminder;
  - created 90 days ahead at most (the collection runs every 6 h, so a distant deadline gets its reminders when they come near,
    and a date corrected in the meantime leaves nothing stale);
  - a deadline that moved or disappeared (renewed, entry corrected) removes its own upcoming reminders, never anything else; a deadline
    whose date could not be read this time (RDAP down) keeps its reminders until the date is back.
The calendar API is GET, POST and DELETE on /api/events (docs/instance.md). An unreachable calendar creates nothing and is
reported in collected.json ("agenda"); it never breaks the collection. With no entry loaded (wrong instance folder), nothing
is removed."""
import datetime as dt
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python3 -I drops the script folder from the path
from config import SETTINGS  # noqa: E402

ZONE = ZoneInfo(SETTINGS["timezone"])
DASH = SETTINGS["calendar_url"].rstrip("/")
CALENDAR = SETTINGS["calendar_id"]
HORIZON = dt.timedelta(days=90)   # a reminder is created when its day is less than 90 days away (the collection runs every 6 h)
PAGE = (SETTINGS["public_url"] or f"http://{SETTINGS['host']}:{SETTINGS['port']}").rstrip("/") + "/#/renewals"
MARK = "inventory-reminder:"
MARK_RX = re.compile(r"inventory-reminder:([0-9a-f]{10}):(\d+)")
DOMAIN_RX = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}")


def _call(method, path, body=None):
    req = urllib.request.Request(DASH + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Dashboard": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def today():
    return dt.datetime.now(ZONE).date()


def subject(what):
    """What identifies a deadline in a hand-written event title: a domain name, else the first two words."""
    m = DOMAIN_RX.search((what or "").lower())
    return m.group(0) if m else " ".join((what or "").lower().split()[:2])


def wanted(projects, state, now, unknown=None):
    """{marker: reminder} for every future deadline; one entry per (what, date) even when several repos list it.
    `unknown` (a set, filled in): the `what` of rows that exist but have no readable date this run (an RDAP lookup that failed),
    so that their reminders are kept instead of being taken for removed deadlines."""
    import server  # lazy: server imports collect, collect imports this module
    seen, out = set(), {}
    for p in projects:
        for r in server.renewals(p, state):
            if r.get("type") == "tls":
                continue
            try:
                day = server.parse_date(r["date"]).astimezone(dt.timezone.utc).date() if r.get("date") else None
            except Exception:
                day = None
            if day is None:
                if unknown is not None:
                    unknown.add(r["what"])
                continue
            if day < now:
                continue
            k = (r["what"], day.isoformat())
            if k in seen:
                continue
            seen.add(k)
            h = hashlib.sha1(f"{r['what']}|{day.isoformat()}".encode()).hexdigest()[:10]
            alone = bool(r.get("recurring") or r.get("let_expire") or r.get("auto") is True)
            for n in ([7] if alone else [30, 7]):
                at = day - dt.timedelta(days=n)
                if at < now:
                    if n != 7:
                        continue
                    at = now   # too late for the 7-day reminder but the deadline is ahead: say it today
                verb = "is left to expire on" if r.get("let_expire") else "renews on" if r.get("auto") is True or r.get("recurring") else "expires on"
                cost = f" Cost: {r['cost']}." if r.get("cost") else ""
                prov = f" Provider: {r['provider']}." if r.get("provider") else ""
                auto = {True: "on", False: "off"}.get(r.get("auto"), "unknown")
                out[f"{MARK}{h}:{n}"] = {
                    "title": f"{r['what']} {verb} {day:%d %b %Y}", "day": at, "deadline": day, "n": n, "id": h,
                    "repo": p.get("repo") or p["id"], "subject": subject(r["what"]),
                    "note": (f"Reminder {n} days before the deadline.{prov}{cost} Auto-renew: {auto}. "
                             f"Source of the date: {r.get('source') or 'inventory entry'}. All dates: {PAGE}\n{MARK}{h}:{n}")}
    return out


def sync(projects, state, dry_run=False):
    """Create the missing reminders, remove the stale ones. Returns a summary dict (stored in collected.json)."""
    now = today()
    res = {"at": dt.datetime.now(dt.timezone.utc).isoformat(), "created": [], "kept": 0, "covered": [], "removed": [], "error": None}
    if not DASH:
        return {"disabled": True}
    if not projects or all(p.get("_error") for p in projects):
        res["error"] = "no inventory entry loaded: calendar left untouched"
        return res
    try:
        unknown = set()
        want = wanted(projects, state, now, unknown)
        last = max([w["deadline"] for w in want.values()] + [now + dt.timedelta(days=400)]) + dt.timedelta(days=1)
        events = _call("GET", f"/api/events?from={now - dt.timedelta(days=45)}&to={last}").get("events", [])
        mine, others = {}, []
        for e in events:
            m = MARK_RX.search(e.get("note") or "")
            if m:
                mine[MARK + m.group(1) + ":" + m.group(2)] = e
            else:
                others.append(e)
        for key, w in sorted(want.items(), key=lambda kv: (kv[1]["day"], kv[1]["title"])):
            if key in mine:
                res["kept"] += 1
                continue
            if w["day"] > now + HORIZON:
                res["later"] = res.get("later", 0) + 1
                continue
            lo, hi = w["deadline"] - dt.timedelta(days=10), w["deadline"] + dt.timedelta(days=1)
            hand = next((e for e in others if w["subject"] and w["subject"] in (e.get("title") or "").lower()
                         and lo <= dt.date.fromisoformat(e["start"][:10]) <= hi and e.get("start", "")[:10] >= str(now)), None)
            if hand and w["n"] == 7:
                res["covered"].append(f"{w['title']} (existing event “{hand['title']}” on {hand['start'][:10]})")
                continue
            line = f"{w['day']} {w['title']}"
            if not dry_run:
                _call("POST", "/api/events", {"calId": CALENDAR, "title": w["title"], "note": w["note"], "where": "", "repo": w["repo"],
                                              "allDay": True, "start": w["day"].isoformat(), "end": (w["day"] + dt.timedelta(days=1)).isoformat()})
            res["created"].append(line)
        for key, e in mine.items():
            if key not in want and e.get("calId") == CALENDAR and e["start"][:10] >= str(now):
                if any((e.get("title") or "").startswith(w) for w in unknown):
                    res["undated_kept"] = res.get("undated_kept", 0) + 1   # date unreadable this run: not a removed deadline
                    continue
                if not dry_run:
                    _call("DELETE", "/api/events", {"href": e["href"], "etag": e.get("etag")})
                res["removed"].append(f"{e['start'][:10]} {e['title']}")
        res["wanted"] = len(want)
    except urllib.error.HTTPError as e:
        res["error"] = f"calendar refused ({e.code}): {e.read().decode(errors='replace')[:160]}"
    except Exception as e:
        res["error"] = f"calendar unreachable ({str(getattr(e, 'reason', e))[:120]})"
    return res


if __name__ == "__main__":
    import collect
    import server
    r = sync(collect.load_projects(), server.load_state(), dry_run="--dry-run" in sys.argv)
    print(json.dumps(r, indent=1, ensure_ascii=False))
