#!/usr/bin/env python3
"""Split overlay arrays (one JSON array per org, written by research agents) into the instance's repos/<org>--<name>.json.
Refuses any value that looks like a secret. Usage: import_overlay.py file.json [...]"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import HOME  # noqa: E402

OUT = HOME / "repos"
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{16,}|sk_live_|sk_test_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{20,}|github_pat_|eyJ[A-Za-z0-9_-]{20,}\.|AKIA[0-9A-Z]{16}|-----BEGIN|xox[bp]-|AIza[0-9A-Za-z_-]{30,})")
ORDER = ["id","name","repo","kind","status","summary","machines","links","hosting","domains","services","emails","secrets","deploy","notes","unknown"]
def main():
  OUT.mkdir(parents=True, exist_ok=True)
  n = 0
  for f in sys.argv[1:]:
      raw = Path(f).read_text()
      if SECRET.search(raw):
          sys.exit(f"{f}: looks like it contains a secret ({SECRET.search(raw).group(0)[:8]}…), refused")
      for p in json.loads(raw):
          p = {k: p[k] for k in ORDER if k in p and p[k] not in ([], None, "")} | {k: v for k, v in p.items() if k not in ORDER}
          (OUT / (p["id"].replace("/", "--") + ".json")).write_text(json.dumps(p, indent=2, ensure_ascii=False) + "\n")
          n += 1
  print(f"{n} entries written to {OUT}")


if __name__ == "__main__":
    main()
