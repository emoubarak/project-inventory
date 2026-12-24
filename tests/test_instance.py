"""The instance folder, the settings, and what stays off by default. Each case runs the engine in a fresh process.
Run: python3 -m unittest discover -s tests   (from the repo root)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(code, home, **env):
    base = {k: v for k, v in os.environ.items() if not k.startswith("INVENTORY_") and k not in ("HOST", "PORT")}
    script = f"import sys, json; sys.path.insert(0, {str(ROOT)!r})\n{code}"
    r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60,
                       env={**base, "INVENTORY_HOME": str(home), **env})
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.splitlines()[-1])


SERVE = """
import threading, urllib.request, urllib.error, server
from http.server import ThreadingHTTPServer
srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
def get(path, host=None):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", headers={"Host": host} if host else {})
    try:
        with urllib.request.urlopen(req) as r:
            return [r.status, r.read().decode(), r.headers.get("Content-Security-Policy")]
    except urllib.error.HTTPError as e:
        return [e.code, "", ""]
print(json.dumps([get("/api/inventory"), get("/config.js"), get("/api/status", "other.example"), get("/../config.py")]))
"""


class Instance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        sys.path.insert(0, str(ROOT))
        import demo
        demo.write(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def test_demo_instance_is_served_with_neutral_defaults(self):
        inv, conf, other, escape = run(SERVE, self.home)
        data = json.loads(inv[1])
        self.assertEqual([p["id"] for p in data["projects"]], ["shop", "garden", "backup"])
        self.assertEqual([x["name"] for x in data["released_domains"]], ["example.org"])
        self.assertEqual([x["id"] for x in data["uncatalogued"]], ["acme/new-idea"])
        self.assertIn('"embed": ""', conf[1])
        self.assertTrue(inv[2].endswith("frame-ancestors 'self'"))
        self.assertEqual((other[0], escape[0]), (421, 404))

    def test_config_file_sets_hosts_embed_and_machine_name(self):
        (self.home / "config.json").write_text(json.dumps(
            {"allowed_hosts": ["other.example"], "embed_origin": "https://hub.example", "machine_name": "box"}))
        inv, conf, other, _ = run(SERVE, self.home)
        self.assertTrue(inv[2].endswith("frame-ancestors 'self' https://hub.example"))
        self.assertIn('"machine": "box"', conf[1])
        self.assertEqual(other[0], 200)

    def test_environment_wins_and_unknown_setting_is_refused(self):
        (self.home / "config.json").write_text(json.dumps({"port": 1111}))
        code = "import config; print(json.dumps([config.SETTINGS['port'], config.SETTINGS['auto_pull']]))"
        self.assertEqual(run(code, self.home, PORT="2222", INVENTORY_AUTO_PULL="1"), [2222, True])
        (self.home / "config.json").write_text(json.dumps({"calender_url": "x"}))
        with self.assertRaisesRegex(AssertionError, "unknown setting"):
            run(code, self.home)

    def test_calendar_and_index_command_are_off_by_default(self):
        code = ("import collect, reminders\n"
                "print(json.dumps([reminders.sync(collect.load_projects(), {}), collect.refresh_index()]))")
        self.assertEqual(run(code, self.home), [{"disabled": True}, {"ok": True, "skipped": True}])

    def test_wrong_instance_folder_never_touches_the_calendar(self):
        code = ("import reminders\nreminders._call = lambda *a: sys.exit('called')\n"
                "print(json.dumps(reminders.sync([], {})['error']))")
        self.assertIn("left untouched", run(code, self.home / "nowhere", INVENTORY_CALENDAR_URL="http://127.0.0.1:9"))

    def test_tools_work_on_the_instance_with_its_aliases(self):
        (self.home / "config.json").write_text(json.dumps({"provider_aliases": [["^my box", "box (self-hosted)"]]}))
        entry = self.home / "repos" / "acme--backup-tool.json"
        entry.write_text(json.dumps({"id": "acme/backup-tool", "hosting": [{"provider": "My box in the hall"}]}))
        subprocess.run([sys.executable, str(ROOT / "tools" / "normalize.py")], check=True, capture_output=True,
                       env={**os.environ, "INVENTORY_HOME": str(self.home)})
        self.assertEqual(json.loads(entry.read_text())["hosting"], [{"provider": "box (self-hosted)"}])

    def tool(self, name, payload):
        f = self.home / "batch.json"
        f.write_text(json.dumps(payload))
        return subprocess.run([sys.executable, str(ROOT / "tools" / name), str(f)], capture_output=True, text=True,
                              env={**os.environ, "INVENTORY_HOME": str(self.home)})

    def test_import_and_patch_tools_write_the_instance_and_refuse_secrets(self):
        entry = self.home / "repos" / "acme--new.json"
        r = self.tool("import_overlay.py", [{"id": "acme/new", "name": "new", "unknown": ["Host"]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(entry.read_text())["name"], "new")
        (self.home / "config.json").write_text(json.dumps({"renamed_repos": {"acme/old": "acme/new"}}))
        r = self.tool("apply_patches.py", {"patches": [{"id": "acme/old", "resolves": ["Host"],
                                                        "add": {"hosting": [{"provider": "Hetzner"}]}}]})
        self.assertEqual(r.returncode, 0, r.stderr)
        after = json.loads(entry.read_text())
        self.assertEqual((after["hosting"], "unknown" in after), ([{"provider": "Hetzner"}], False))
        fake = "gh" + "p_" + "a1" * 12   # built here so that no scanner reads it in this file
        for name, payload in (("import_overlay.py", [{"id": "acme/x", "name": fake}]),
                              ("apply_patches.py", {"patches": [{"id": "acme/new", "set": {"summary": fake}}]})):
            self.assertNotEqual(self.tool(name, payload).returncode, 0, name)
        self.assertFalse((self.home / "repos" / "acme--x.json").exists())


if __name__ == "__main__":
    unittest.main()
