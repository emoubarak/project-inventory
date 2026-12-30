---
name: project-inventory
mode: operate
design_system: "Harness Design System v2.1 — Monochrome Precision"
colors:
  bg-rail: { light: "#f5f5f5", dark: "#050505" }
  bg-canvas: { light: "#fcfcfc", dark: "#09090b" }
  bg-surface: { light: "#f1f1f2", dark: "#121215" }
  bg-control: { light: "rgba(9,9,11,0.06)", dark: "#1b1b1f" }
  border-hairline: { light: "rgba(9,9,11,0.08)", dark: "rgba(255,255,255,0.08)" }
  border-strong: { light: "rgba(9,9,11,0.15)", dark: "rgba(255,255,255,0.15)" }
  text-primary: { light: "#09090b", dark: "#fafafa" }
  text-muted: { light: "#52525b", dark: "#a1a1aa" }
  text-dim: { light: "#63636e", dark: "#82828c" }
  action-primary: { light: "#09090b", dark: "#fafafa" }
  action-primary-ink: { light: "#fafafa", dark: "#09090b" }
  focus: { light: "rgba(9,9,11,0.35)", dark: "rgba(250,250,250,0.35)" }
  ok: { light: "#166534", dark: "#22c55e" }
  warn: { light: "#92400e", dark: "#f59e0b" }
  danger: { light: "#b91c1c", dark: "#f87171" }
typography:
  body: '"Geist", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'
  mono: '"Geist Mono", ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, monospace'
  weights: [400, 500, 600]
  scale: "title 28/600, section 18/600, body 14/400, meta 12/400-500"
spacing: [4, 8, 10, 12, 14, 16, 20, 24, 32]
radii: { control: "8px", surface: "12px", modal: "14px" }
icons: "inline Lucide-style SVG, 1.6px stroke, 14/16px, currentColor"
---

# Design System: project-inventory

## North Star
A calm monochrome directory (Harness Design System v2.1 — Monochrome Precision): deep rail and open
canvas, hairline-separated list sections, visual project cards on `--bg-surface`, zero decorative blue;
only broken or expiring states and the project icon carry color.

## Chrome vs Moments
- **Chrome (95 %)**: light rail `#f5f5f5`, canvas `#fcfcfc`, surface `#f1f1f2`; dark rail `#050505`,
  canvas `#09090b`, surface `#121215`, control `#1b1b1f`; hairline borders at 8% / 15% opacity; monochrome
  primary actions (`#fafafa` / `#09090b` inverted per theme).
- **Open Canvas**: headers and filters sit directly on the canvas without divider rules; the sidebar
  footer separates with spacing, not a `border-top`. Flat list sections, tables, and folded accordions
  keep hairline section separators (no heavy bordered outer boxes). The `--card` surface token (same
  value as `--bg-surface`) is reserved for project cards (`.pcard`), KPI stat tiles (`.stat`), generic
  empty states, and toasts. Status messages such as "Nothing needs you" are discreet inline dot plus
  text, never full-width boxed banners. No text composer or working card is present in this UI, so the
  floating composer pattern does not apply.
- **Signature**: semantic severity dots and status pills (ok/warn/danger), project app icon, `Geist Mono`
  tabular figures.

## Token Intent
- `action-primary` / `acc`: monochrome primary buttons, checked switches, active filter chips, links, and
  focus ring; zero decorative blue.
- `ok` / `warn` / `bad`: real state only (live, expiring, broken); quiet tinted pill with dot.
- `Geist Mono` (`tabular-nums`): counts, KPI stats, dates, paths, commands, project file names.

## Controls & Components
- Buttons 36 px desktop (44 touch), radius 8. Search 36 px (44 touch), border + monochrome focus ring.
  Segment tabs neutral raised selected state.
- Toggles: visible switch track with a full-size transparent checkbox covering the row (label click, 44 px
  touch, aria/label native).
- Folded details use a CSS chevron, not a glyph.
- Copy: English sentence case, commas, no middle-dot chains or em-dashes.

## Non-negotiables
- Zero raw color or font outside token blocks; zero decorative blue; zero Unicode glyph/emoji as icon;
  zero shadow on cards.
- Nothing below 12 px; muted >= 4.5:1 both themes; touch targets 44 px; reduced motion respected.
