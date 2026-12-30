import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "static" / "app.css").read_text()


def rule(selector):
    pat = r"(?:^|[}\n])\s*" + re.escape(selector) + r"\{([^}]*)\}"
    m = re.search(pat, CSS)
    if not m:
        raise AssertionError(f"missing CSS rule {selector}")
    return m.group(1)


def declarations(body):
    """Parse a CSS rule body into ordered (property, value) pairs."""
    out = []
    for part in body.split(";"):
        if ":" not in part:
            continue
        prop, value = part.split(":", 1)
        out.append((prop.strip().lower(), value.strip().lower()))
    return out


def normalized(value):
    return re.sub(r"\s+", " ", value.strip().lower())


def is_none_or_zero(value):
    value = normalized(value)
    tokens = value.split()
    if any(tok in {"none", "hidden"} for tok in tokens):
        return True
    return any(re.fullmatch(r"0(?:\.0+)?(?:px|rem|em)?", tok) for tok in tokens)


def last_border_edge(decls, edge):
    """Return the effective value of the top/bottom border from declarations."""
    effective = "0"
    for prop, value in decls:
        value = normalized(value)
        if prop == "border":
            effective = value
        elif prop == f"border-{edge}":
            effective = value
        elif prop == f"border-{edge}-width":
            effective = value
        elif prop == f"border-{edge}-style":
            effective = value
        elif prop == "border-width":
            parts = value.split()
            edge_index = 0 if edge == "top" else 2 if len(parts) > 2 else 0
            effective = parts[min(edge_index, len(parts) - 1)]
        elif prop == "border-style":
            parts = value.split()
            edge_index = 0 if edge == "top" else 2 if len(parts) > 2 else 0
            effective = parts[min(edge_index, len(parts) - 1)]
    return effective


def has_divider(decls, edge):
    value = last_border_edge(decls, edge)
    if is_none_or_zero(value):
        return False
    return True


def effective_value(decls, props):
    result = None
    for prop, value in decls:
        if prop in props:
            result = normalized(value)
    return result


def is_transparent_background(value):
    if value is None:
        return True
    if value in {"transparent", "none"}:
        return True
    if re.fullmatch(r"rgba\([^)]*,\s*0(?:\.0+)?\s*\)", value):
        return True
    parts = value.split()
    return bool(parts) and parts[0] in {"transparent", "none"}


class OpenCanvas(unittest.TestCase):
    def test_no_divider_bars_around_headers_and_bottom_bar(self):
        for sel in (".card", ".side-foot", ".head", ".filters"):
            decls = declarations(rule(sel))
            for edge in ("top", "bottom"):
                self.assertFalse(
                    has_divider(decls, edge),
                    f"{sel} still has a border-{edge} divider: {last_border_edge(decls, edge)}",
                )

    def test_calm_status_is_inline_dot_not_boxed_banner(self):
        decls = declarations(rule(".empty.calm"))
        background = effective_value(decls, {"background", "background-color"})
        self.assertTrue(
            is_transparent_background(background),
            f".empty.calm should be transparent, got background={background!r}",
        )
        merged = declarations(rule(".empty")) + decls
        for edge in ("top", "right", "bottom", "left"):
            self.assertFalse(
                has_divider(merged, edge),
                f".empty.calm should have no border box on {edge}",
            )
        dot = declarations(rule(".empty.calm::before"))
        dot_bg = effective_value(dot, {"background", "background-color"})
        self.assertEqual(dot_bg, "currentcolor", ".empty.calm dot must use currentColor")
        radius = effective_value(dot, {"border-radius"})
        self.assertIn(radius, {"50%", "99px", "999px", "9999px"}, ".empty.calm dot must be round")

    def test_touch_rules_intact(self):
        self.assertRegex(CSS, r"@media \(pointer:coarse\)\{[^}]*min-height:44px")
        self.assertIn("input[type=search]{font-size:16px}", CSS)
        self.assertIn("@media (prefers-reduced-motion:reduce)", CSS)


if __name__ == "__main__":
    unittest.main()
