import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import server  # noqa: E402


def rn(**k):
    return {"type": "domain", "days": 10, "recurring": False, "let_expire": None, "auto": None, **k}


class NeedsYou(unittest.TestCase):
    """Badge and "Needs you" count only deadlines that wait for a gesture."""
    def test_soon_and_manual(self):
        self.assertTrue(server.needs_you(rn()))
        self.assertTrue(server.needs_you(rn(auto=False)))
        self.assertTrue(server.needs_you(rn(days=-2, auto=True)))   # expired despite auto-renew

    def test_nothing_to_do(self):
        for k in ({"auto": True}, {"recurring": True}, {"let_expire": True}, {"type": "tls"}, {"days": 60}, {"days": None}):
            self.assertFalse(server.needs_you(rn(**k)), k)


if __name__ == "__main__":
    unittest.main()
