import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "static" / "app.css").read_text()
JS = (ROOT / "static" / "app.js").read_text()


def decls(selector):
    """Return the declarations of the top-level rule whose selector matches exactly."""
    pat = re.compile(r"(?:^|\n)\s*" + re.escape(selector) + r"\s*\{([^{}]*)\}")
    m = pat.search(CSS)
    if not m:
        return None
    out = {}
    for part in m.group(1).split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip().lower()
    return out


class OpenCanvas(unittest.TestCase):
    def test_sidebar_footer_uses_spacing_not_divider(self):
        d = decls(".side-foot")
        self.assertIsNotNone(d)
        for prop in ("border-top", "border-bottom", "border-top-width", "border-bottom-width"):
            self.assertIn(d.get(prop, "0"), ("0", "0px", "none"), f".side-foot keeps {prop}")

    def test_calm_status_is_inline_dot_not_boxed_banner(self):
        d = decls(".empty.calm")
        self.assertIsNotNone(d)
        self.assertEqual(d.get("display"), "inline-flex")
        self.assertIn(d.get("background", "transparent"), ("transparent", "none"))
        self.assertIn(d.get("background-color", "transparent"), ("transparent", "none"))
        self.assertIn(d.get("border", d.get("border-width", "0")), ("0", "0px", "none"))
        self.assertIn(d.get("box-shadow", "none"), ("none", "0"))
        dot = decls(".empty.calm::before")
        self.assertIsNotNone(dot)
        self.assertIn(dot.get("border-radius", ""), ("50%", "99px"))
        self.assertEqual(dot.get("background"), "currentcolor")

    def test_problems_no_findings_uses_inline_calm_status(self):
        # Problems: a search miss stays a generic empty state; no findings is a calm inline dot line.
        self.assertRegex(JS, r'class="empty calm">Nothing needs you: no dead site')
        self.assertRegex(JS, r'class="empty">Nothing here matches')

    def test_calm_status_spacing_before_other_empty_state(self):
        # Renewals can emit .empty.calm followed by .empty when a filter matches nothing.
        found = False
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", CSS):
            sels = {s.strip().replace(" ", "") for s in m.group(1).split(",")}
            if "main>.empty+.empty" in sels:
                found = True
                body = dict(p.split(":", 1) for p in m.group(2).split(";") if ":" in p)
                body = {k.strip().lower(): v.strip() for k, v in body.items()}
                self.assertEqual(body.get("margin-top"), "16px")
        self.assertTrue(found, "missing spacing rule for .empty.calm followed by .empty")

    def test_headers_and_filters_have_no_divider_bars(self):
        for selector in (".head", ".filters"):
            d = decls(selector)
            self.assertIsNotNone(d)
            for prop in ("border", "border-top", "border-bottom", "border-block-end", "border-block-start"):
                self.assertIn(d.get(prop, "0"), ("0", "0px", "none"), f"{selector} keeps {prop}")

    def test_touch_rules_remain(self):
        self.assertIn("@media (pointer:coarse)", CSS)
        coarse = CSS.split("@media (pointer:coarse)")[-1]
        self.assertIn("min-height:44px", coarse)
        mobile = CSS[CSS.index("@media (max-width:860px)"):]
        self.assertRegex(mobile, r"input\[type=search\]\{[^}]*min-height:44px")
        self.assertRegex(mobile, r"input\[type=search\]\{[^}]*font-size:16px")

    def test_captures_at_required_widths_and_themes(self):
        shots = ROOT / "docs" / "screenshots"
        for width in (1440, 390):
            for theme in ("light", "dark"):
                p = shots / f"open-canvas-{width}-{theme}.png"
                self.assertTrue(p.exists(), f"missing capture {p.name}")
                raw = p.read_bytes()[:24]
                self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
                got_w, got_h = struct.unpack(">II", raw[16:24])
                self.assertEqual(got_w, width)
                self.assertGreater(got_h, 0)


if __name__ == "__main__":
    unittest.main()
