"""CI state from workflow runs: a newer green run replaces an older red one on the same commit.
Run: python3 -I -m unittest discover -s tests   (from the repo root)"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import collect  # noqa: E402


def run(wid, created, conclusion):
    return {"workflow_id": wid, "created_at": created, "conclusion": conclusion}


class CiFromRuns(unittest.TestCase):
    def test_old_failure_hidden_by_newer_success_of_same_workflow(self):
        runs = [run(1, "2026-12-13T20:00:00Z", "failure"), run(1, "2026-12-15T14:00:00Z", "success")]
        self.assertEqual(collect.ci_from_runs(runs), "SUCCESS")

    def test_latest_run_of_any_workflow_failed_stays_red(self):
        runs = [run(1, "2026-12-15T14:00:00Z", "success"), run(2, "2026-12-17T00:00:00Z", "failure")]
        self.assertEqual(collect.ci_from_runs(runs), "FAILURE")

    def test_no_runs_unknown(self):
        self.assertIsNone(collect.ci_from_runs([]))


if __name__ == "__main__":
    unittest.main()
