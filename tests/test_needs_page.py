import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


class NeedsThroughInventory(unittest.TestCase):
    """What the page reads: manual deadline = needs you, dismissed or auto-renewing = not."""
    def run_inventory(self, auto, dismissed):
        day = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=10)).isoformat()
        entry = {"id": "o/r", "name": "r", "renewals": [{"what": "Key K", "type": "key", "date": day, "auto_renew": auto}]}
        hidden = {server.fkey("o/r", {"code": "renewal", "text": "Key K expires in 10 days"}): {}} if dismissed else {}
        with mock.patch.object(server, "load_state", lambda: {}), mock.patch.object(server, "load_dismissed", lambda: hidden), \
                mock.patch.object(server.collect, "load_projects", lambda: [dict(entry)]), \
                mock.patch.object(server.collect, "load_groups", lambda: [{"id": "g", "name": "G", "repos": ["o/r"]}]):
            g = server.inventory()["projects"][0]
        return g["renewals"][0]["needs"], [f["sev"] for f in g["findings"] if f["code"] == "renewal"]

    def test_manual(self):
        self.assertEqual(self.run_inventory(None, False), (True, ["bad"]))

    def test_dismissed(self):
        self.assertEqual(self.run_inventory(None, True), (False, []))

    def test_auto(self):
        self.assertEqual(self.run_inventory(True, False), (False, ["info"]))


if __name__ == "__main__":
    unittest.main()
