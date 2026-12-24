"""Calendar reminders (reminders.py) against a fake calendar API kept in memory.
Run: python3 -I -m unittest discover -s tests   (from the repo root)"""
import datetime as dt
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import reminders  # noqa: E402

EVENTS = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _out(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    def do_GET(self):
        self._out({"enabled": True, "events": EVENTS})

    def do_POST(self):
        d = self._body()
        EVENTS.append({"title": d["title"], "note": d.get("note", ""), "repo": d.get("repo", ""), "start": d["start"], "calId": d["calId"],
                       "href": f"/demo/calendar/{len(EVENTS)}-{d['start']}.ics", "etag": "e"})
        self._out({"ok": True})

    def do_DELETE(self):
        h = self._body()["href"]
        EVENTS[:] = [e for e in EVENTS if e["href"] != h]
        self._out({"ok": True})


def inv(*renewals, repo="Org/proj"):
    return [{"id": repo.lower(), "repo": repo, "domains": [], "links": [], "renewals": list(renewals)}]


def ren(what, days, **kw):
    return {"what": what, "type": kw.pop("type", "domain"), "date": (reminders.today() + dt.timedelta(days=days)).isoformat(), "src": "test", **kw}


class Reminders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        reminders.DASH = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        EVENTS.clear()

    def days(self, e):
        return (dt.date.fromisoformat(e["start"]) - reminders.today()).days

    def test_30_and_7_days_before_then_no_duplicate(self):
        p = inv(ren("Domain shop.example", 40, auto_renew=False))
        r = reminders.sync(p, {})
        self.assertEqual((len(r["created"]), r["error"]), (2, None))
        self.assertEqual(sorted(self.days(e) for e in EVENTS), [10, 33])
        self.assertTrue(all(e["repo"] == "Org/proj" and e["calId"] == "dashboard" and "inventory-reminder:" in e["note"] for e in EVENTS))
        again = reminders.sync(p, {})
        self.assertEqual((len(again["created"]), again["kept"], len(EVENTS)), (0, 2, 2))

    def test_auto_renew_recurring_and_left_to_expire_get_only_7_days(self):
        p = inv(ren("Domain a.example", 40, auto_renew=True), ren("Plan b", 40, type="subscription", cost="5 EUR/month"),
                ren("Domain c.example", 40, let_expire=True))
        reminders.sync(p, {})
        self.assertEqual(sorted(self.days(e) for e in EVENTS), [33, 33, 33])
        self.assertTrue(any("is left to expire on" in e["title"] for e in EVENTS))

    def test_too_late_for_7_days_is_told_today(self):
        reminders.sync(inv(ren("Domain near.example", 3, auto_renew=False)), {})
        self.assertEqual([self.days(e) for e in EVENTS], [0])   # the 30-day one is not created in the past, the 7-day one lands today
        reminders.sync(inv(ren("Domain near.example", 3, auto_renew=False)), {})
        self.assertEqual(len(EVENTS), 1)

    def test_not_a_deadline(self):
        p = inv(ren("TLS certificate x.example", 20, type="tls"), ren("Domain past.example", -3), {"what": "No date", "type": "domain"},
                ren("Domain dropped.example", 20, track=False))
        r = reminders.sync(p, {})
        self.assertEqual((len(EVENTS), r["wanted"] if "wanted" in r else 0), (0, 0))

    def test_hand_written_event_counts_as_the_7_day_reminder(self):
        d = reminders.today() + dt.timedelta(days=12)
        EVENTS.append({"title": "Renew mything.com", "note": "", "start": (d - dt.timedelta(days=2)).isoformat(), "calId": "dashboard", "href": "/x.ics"})
        r = reminders.sync(inv(ren("Domain mything.com", 12, auto_renew=False)), {})
        self.assertEqual(len(r["covered"]), 1)
        self.assertEqual(sum("mything" in e["title"] and "inventory-reminder" in e["note"] for e in EVENTS), 0)   # the 30-day one is in the past, the 7-day one is covered

    def test_a_deadline_that_moves_replaces_its_reminders(self):
        reminders.sync(inv(ren("Domain moved.example", 40, auto_renew=False)), {})
        self.assertEqual(len(EVENTS), 2)
        r = reminders.sync(inv(ren("Domain moved.example", 70, auto_renew=False)), {})
        self.assertEqual(len(r["removed"]), 2)
        self.assertEqual(sorted(self.days(e) for e in EVENTS), [40, 63])

    def test_hand_written_events_are_never_removed(self):
        EVENTS.append({"title": "My meeting", "note": "inventory-reminder", "start": reminders.today().isoformat(), "calId": "dashboard", "href": "/y.ics"})
        reminders.sync(inv(), {})
        self.assertEqual(len(EVENTS), 1)

    def test_a_date_unreadable_this_run_keeps_its_reminders(self):
        reminders.sync(inv(ren("Domain blur.example", 40, auto_renew=False)), {})
        before = sorted(e["href"] for e in EVENTS)
        self.assertEqual(len(before), 2)
        undated = inv({"what": "Domain blur.example", "type": "domain", "src": "test", "auto_renew": False})   # RDAP failed: row without date
        r = reminders.sync(undated, {})
        self.assertEqual((r["removed"], r["created"], r.get("undated_kept")), ([], [], 2))
        self.assertEqual(sorted(e["href"] for e in EVENTS), before)   # same events, not deleted and recreated
        r = reminders.sync(inv(), {})   # the row is really gone: now they go
        self.assertEqual(len(r["removed"]), 2)

    def test_far_deadline_waits_for_its_turn(self):
        r = reminders.sync(inv(ren("Domain far.example", 300, auto_renew=False)), {})
        self.assertEqual((len(EVENTS), r["later"]), (0, 2))

    def test_unreachable_calendar_is_reported_not_raised(self):
        before = reminders.DASH
        reminders.DASH = "http://127.0.0.1:9"
        try:
            r = reminders.sync(inv(ren("Domain x.example", 10, auto_renew=False)), {})
        finally:
            reminders.DASH = before
        self.assertIn("unreachable", r["error"])
        self.assertEqual(r["created"], [])



class Days(unittest.TestCase):
    def test_a_deadline_dated_today_is_not_expired(self):
        import server
        t = dt.datetime.now(dt.timezone.utc).date()
        self.assertEqual(server.days_until(t.isoformat()), 0)
        self.assertEqual(server.days_until((t + dt.timedelta(days=3)).isoformat()), 3)
        self.assertEqual(server.days_until((t - dt.timedelta(days=1)).isoformat()), -1)
        self.assertIsNone(server.days_until("not a date"))


if __name__ == "__main__":
    unittest.main()
