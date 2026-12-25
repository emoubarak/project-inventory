import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent
TOOL = str(ENGINE / "project-inventory")


class Cli(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        fake = self.home / "fake-bin" / "systemctl"   # never the live user manager
        fake.parent.mkdir()
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INVENTORY_", "PROJECT_INVENTORY_", "XDG_"))}
        env.pop("HOST", None)
        env.pop("PORT", None)
        self.env = dict(env, HOME=str(self.home), PATH=f"{fake.parent}{os.pathsep}{env['PATH']}")

    def run_tool(self, *args, **env):
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=60)

    def test_install_keeps_your_config(self):
        self.assertEqual(self.run_tool("install").returncode, 0)
        config = self.home / ".config/project-inventory/config.toml"
        config.write_text("port = 9999\n")
        self.run_tool("install")
        self.assertEqual(json.loads(self.run_tool("config").stdout)["port"], 9999)

    def test_doctor_names_entries_the_page_cannot_read(self):
        repos = self.home / ".config/project-inventory/repos"
        repos.mkdir(parents=True)
        (repos / "me--good.json").write_text(json.dumps({"id": "me/good", "deploy": {"how": "push", "src": "README"},
                                                         "services": [{"provider": "Mail", "use": "alerts"}]}))
        rows = {r["name"]: r for r in json.loads(self.run_tool("doctor", "--json").stdout)}
        self.assertEqual(rows["entry keys"]["status"], "ok")
        (repos / "me--bad.json").write_text(json.dumps({"id": "me/bad", "deploy": "by hand",
                                                        "services": [{"name": "Mail", "use": "alerts"}],
                                                        "secrets": [{"path": "~/x", "what": "KEY"}]}))
        rows = {r["name"]: r for r in json.loads(self.run_tool("doctor", "--json").stdout)}
        detail = rows["entry keys"]["detail"]
        self.assertEqual(rows["entry keys"]["status"], "warning")
        self.assertNotIn("me--good", detail)
        for text in ("me--bad.json", "services: no provider", "services: unknown name", "secrets: no holds", "deploy: no how"):
            self.assertIn(text, detail)

    def test_the_older_variable_and_json_keep_working(self):
        old = self.home / "instance"
        old.mkdir()
        (old / "config.json").write_text('{"port": 8123}')
        env = {"INVENTORY_HOME": str(old)}
        self.run_tool("install", **env)
        self.assertEqual(self.run_tool("config", "--path", **env).stdout.strip(), str(old / "config.json"))
        self.assertEqual(json.loads(self.run_tool("config", **env).stdout)["port"], 8123)
        new = self.home / "other"
        self.assertEqual(self.run_tool("config", "--path", PROJECT_INVENTORY_HOME=str(new), **env).stdout.strip(),
                         str(new / "config.toml"))

    def test_doctor_reports_an_unknown_setting(self):
        self.assertEqual(self.run_tool("doctor", "--json").returncode, 0)
        config = self.home / ".config/project-inventory/config.json"
        config.parent.mkdir(parents=True)
        config.write_text('{"calender_url": "x"}')
        done = self.run_tool("doctor", "--json")
        self.assertEqual(done.returncode, 1)
        self.assertIn("unknown setting", " ".join(r["detail"] for r in json.loads(done.stdout) if r["status"] == "failure"))


if __name__ == "__main__":
    unittest.main()
