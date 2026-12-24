#!/usr/bin/env python3
"""Merge a gaps file ({"patches": [{id, resolves, add, set}]}) into the instance's repos/*.json.
Domains merge by name (missing fields filled, entry values kept); other items are appended unless already present.
Resolved strings leave `unknown`. Refuses obvious secrets. Usage: apply_patches.py gaps.json"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_overlay import SECRET  # noqa: E402

from config import HOME, SETTINGS  # noqa: E402

ROOT = HOME / "repos"
RENAMED = SETTINGS["renamed_repos"]
raw = Path(sys.argv[1]).read_text()
if SECRET.search(raw):
    sys.exit("looks like it contains a secret, refused")
done, skipped = 0, []
for pa in json.loads(raw)["patches"]:
    pid = RENAMED.get(pa["id"], pa["id"])
    f = ROOT / (pid.replace("/", "--") + ".json")
    if not f.exists():
        skipped.append(pid); continue
    p = json.loads(f.read_text())
    for k, items in (pa.get("add") or {}).items():
        cur = p.setdefault(k, [])
        for it in items:
            if k == "domains":
                ex = next((d for d in cur if d.get("name", "").split()[0].lower() == it.get("name", "").split()[0].lower()), None)
                if ex:
                    for kk, vv in it.items():
                        if kk == "src" and ex.get("src") and vv not in ex["src"]:
                            ex["src"] = ex["src"] + " ; " + vv
                        elif not ex.get(kk) or str(ex.get(kk)).lower() in ("unknown", "none"):
                            ex[kk] = vv
                    continue
            if it not in cur:
                cur.append(it)
    for k, v in (pa.get("set") or {}).items():
        p[k] = v
    res = set(pa.get("resolves") or [])
    if res:
        p["unknown"] = [u for u in p.get("unknown", []) if u not in res]
        if not p["unknown"]:
            p.pop("unknown")
    f.write_text(json.dumps(p, indent=2, ensure_ascii=False) + "\n"); done += 1
print(f"{done} entries patched; skipped (no entry): {skipped}")
