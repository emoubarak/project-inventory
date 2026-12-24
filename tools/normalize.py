#!/usr/bin/env python3
"""Keep provider names short and canonical so the Providers view groups them; details move to `what`/`use`.
Idempotent. Usage: normalize.py (rewrites the instance's repos/*.json)."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import HOME, SETTINGS  # noqa: E402

CANON = [tuple(x) for x in SETTINGS["provider_aliases"]] + [  # (pattern on the lowercased name, canonical name)
    (r"^hetzner storage box", "Hetzner Storage Box"), (r"^hetzner", "Hetzner"),
    (r"^cloudflare", "Cloudflare"), (r"^ovh", "OVH"), (r"^aws", "AWS"), (r"^vercel", "Vercel"),
    (r"^openrouter", "OpenRouter"), (r"^telegram", "Telegram"), (r"^uptime kuma", "Uptime Kuma"),
    (r"^youtube", "YouTube"), (r"^tiktok", "TikTok"), (r"^tailscale", "Tailscale"),
    (r"^google analytics", "Google Analytics"), (r"^google cloud", "Google Cloud"),
    (r"^google ads", "Google Ads"), (r"^google tag manager", "Google Tag Manager"), (r"^google recaptcha", "Google reCAPTCHA"),
    (r"^github actions", "GitHub Actions"), (r"^namecheap", "Namecheap"),
]
DNS = {"cloudflare": "Cloudflare", "ovh": "OVH", **SETTINGS["dns_aliases"]}
DETAIL_KEY = {"hosting": "what", "services": "use"}

def canon(name):
    low = name.lower().strip()
    for pat, c in CANON:
        if re.search(pat, low):
            return c
    return re.sub(r"\s*\(.*\)\s*$", "", name).strip()

def short_dns(v):
    low = (v or "").lower()
    return next((name for k, name in DNS.items() if low.startswith(k)), None)

n = 0
for f in sorted(HOME.glob("repos/*.json")):
    p = json.loads(f.read_text()); before = json.dumps(p)
    for sec, dk in DETAIL_KEY.items():
        for h in p.get(sec, []):
            raw = h.get("provider") or ""
            c = canon(raw)
            if c != raw:
                extra = raw[len(c):].strip(" -/") if raw.lower().startswith(c.lower()) else raw
                extra = extra.strip("() ")
                if extra and extra.lower() not in (h.get(dk) or "").lower() and not c.endswith("(self-hosted)"):
                    h[dk] = f"{extra}: {h[dk]}" if h.get(dk) else extra
                h["provider"] = c
    for d in p.get("domains", []):
        for k in ("registrar", "dns"):
            v = d.get(k)
            if v is None:
                continue
            if str(v).strip().lower() in ("unknown", "none", ""):
                d.pop(k); continue
            s = short_dns(v)
            if s and s != v:
                d[k] = s
                d.setdefault(k + "_note", v)
            elif k == "dns" and not s:
                d.pop(k); d.setdefault("dns_note", v)
    if json.dumps(p) != before:
        f.write_text(json.dumps(p, indent=2, ensure_ascii=False) + "\n"); n += 1
print(f"{n} files normalized")
