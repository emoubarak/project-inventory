---
name: project-inventory
mode: operate
colors:
  bg-canvas: { light: "#f5f5f6", dark: "#141414" }
  bg-sidebar: { light: "#efeff1", dark: "#141414" }
  bg-surface: { light: "#ffffff", dark: "#1a1a1a" }
  border-hairline: { light: "rgba(20,20,20,0.075)", dark: "rgba(255,255,255,0.065)" }
  text-primary: { light: "#1c1c1e", dark: "#f2f2f2" }
  text-muted: { light: "#5f5f64", dark: "#a3a3a7" }
  action-primary: { light: "#1a1a1a", dark: "#f0f0f0" }
  action-primary-ink: { light: "#ffffff", dark: "#141414" }
  accent: { light: "#0071e3", dark: "#2f8fff" }
  ok: { light: "#186f3b", dark: "#4cc38a" }
  warn: { light: "#9a4d00", dark: "#e8a13d" }
  danger: { light: "#bd261f", dark: "#ff6b63" }
typography:
  body: "InterVar, -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif"
  mono: "ui-monospace, SFMono-Regular, Menlo, monospace"
  weights: [400, 500, 600]
  scale: "title 28/600, section 18/600, body 14/400, meta 12/400-500"
spacing: [4, 8, 10, 12, 14, 16, 20, 24, 32]
radii: { control: "8px", card: "14px", modal: "16px" }
icons: "inline Lucide-style SVG · 1.6px stroke · 14/16px · currentColor"
---

# Design System: project-inventory

## North Star
A calm directory: neutral surfaces, one filet between rows, state dots and quiet status pills; only broken or expiring things and the project icon carry color.

## Chrome vs Moments
- **Chrome (95 %)**: light canvas `#f5f5f6` / surface `#ffffff`, dark `#141414` / `#1a1a1a`, borders 6.5–13 %, zero shadows on cards, primary buttons and checked switches in blue `accent`.
- **Signature**: severity dots and status pills (ok/warn/danger), project app icon, tabular figures.

## Token Intent
- `action-primary`: one primary action per view (Retry, Back to projects, empty reset) in blue `accent`, with its ink and hover.
- `accent`: primary buttons, checked switches, filter chips, links and focus ring; card and nav row surfaces stay neutral.
- `ok` / `warn` / `bad` / `run`: real state only (live, running, broken, expiring); quiet tinted pill with dot.
- `mono`: paths, commands, project file only.

## Controls & Components
- Buttons 36 px desktop (44 touch), radius 8. Search 36 px (44 touch), border + accent focus ring. Segment tabs neutral raised selected state.
- Toggles: visible switch track with a full-size transparent checkbox covering the row (label click, 44 px touch, aria/label native).
- Rows and cards: flat surface with hairline border, no nested cards, no colored left stripe. Folded details use a CSS chevron, not a glyph.
- Copy: English sentence case, commas, no middle-dot chains or em-dashes.

## Non-negotiables
- Zero raw color or font outside token blocks; zero Unicode glyph/emoji as icon; zero shadow on cards.
- Nothing below 12 px; muted ≥ 4.5:1 both themes; touch targets 44 px; reduced motion respected.
