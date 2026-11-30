---
name: Ad Studio
description: Aurora. A dark stage where finished ads float in light.
colors:
  ink-ground: "#05040a"
  surface: "#0d0b16"
  raised: "#14111f"
  raised-2: "#1c1829"
  raised-3: "#272236"
  rule: "#1f1b2d"
  rule-strong: "#332d47"
  ink: "#f4f2fb"
  ink-2: "#bcb7cf"
  ink-3: "#8f89a8"
  aurora-violet: "#7c3aed"
  aurora-magenta: "#db2777"
  aurora-cyan: "#22d3ee"
  aurora-orange: "#f97316"
  violet-text: "#b9a3ff"
  violet-wash: "#160f2b"
  cta-start: "#c2187a"
  cta-mid: "#d63a4a"
  cta-end: "#e0531c"
  danger: "#ff6b81"
  warning: "#fbbf24"
typography:
  display:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(2.6rem, 0.9rem + 4.5vw, 5.1rem)"
    fontWeight: 700
    lineHeight: 0.98
    letterSpacing: "-0.03em"
  heading:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(2.1rem, 1.4rem + 3vw, 4rem)"
    fontWeight: 700
    lineHeight: 1.02
    letterSpacing: "-0.025em"
  lead:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(1.2rem, 1.08rem + 0.6vw, 1.45rem)"
    fontWeight: 400
    lineHeight: 1.42
  body:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(1.0625rem, 1rem + 0.25vw, 1.1875rem)"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.2
rounded:
  sm: "8px"
  md: "12px"
  panel: "18px"
  pill: "999px"
spacing:
  gap: "8px"
  tile-gap: "16px"
  bar: "64px"
  section: "clamp(112px, 11vw, 168px)"
components:
  button-action:
    backgroundColor: "{colors.cta-mid}"
    textColor: "#ffffff"
    rounded: "{rounded.pill}"
    padding: "0 18px"
    height: "40px"
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ink-ground}"
    rounded: "{rounded.pill}"
    padding: "0 18px"
    height: "40px"
  button-secondary:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "0 18px"
    height: "40px"
  input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "10px 14px"
    height: "44px"
  glass-panel:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "32px"
---

# Design System: Ad Studio

## Overview

Ad Studio turns one brand link into a campaign of image and video ads. The interface is a dark stage where finished ads float in light: a deep ink ground, a slow aurora of violet, magenta and cyan behind the hero and the big section breaks, translucent glass panels with a bright top edge, and real ads fanned out in tilted frames. One action per view wears the magenta-to-orange gradient.

Adopted 2026-11-30 at the user's request ("premium & techy, gradients & dark mode"), replacing a short-lived light Contact Sheet pass. The direction was pinned by the user, not rolled.

Files: `static/css/system.css` (tokens, aurora, glass, controls; loads first everywhere), `static/css/site.css` (landing, pricing, campaign, checkout), `static/css/style.css` (the /app studio), `static/pricing/pricing.css`, `static/js/render_loader.js` (the aurora-coloured render matrix). Font: Archivo variable (weight 100–900, width 62–125%), self-hosted in `static/fonts/`.

## Colors

### Primary
- **Action gradient** `#c2187a → #d63a4a → #e0531c` (`--cta`): Make my ads, Generate, Upgrade, sign-in submit. Carries a soft magenta glow cast downward.

### Secondary
- **Aurora** violet `#7c3aed`, magenta `#db2777`, cyan `#22d3ee`: blurred light only (the `.aurora` blobs, panel washes, the selection ring `--spectrum`). Cyan also marks live status.
- **Violet** `#7c3aed` as a fill for selection; `#b9a3ff` when violet is text on the ground.

### Neutral
- Ground `#05040a`; surfaces `#0d0b16`, `#14111f`, `#1c1829`, `#272236`; rules `#1f1b2d`, `#332d47`.
- Ink `#f4f2fb`, ink 2 `#bcb7cf`, ink 3 `#8f89a8` (4.5:1 on `#1c1829`).

### Named Rules
- **One gradient action.** Only the main action per view uses `--cta`; secondary controls are glass or light.
- **Aurora is light, not paint.** The aurora sits behind content as blurred blobs; text never sits on a saturated gradient without a glass or dark layer under it.

## Typography

One family, Archivo. Display and headings 700 at 118% width with tight tracking (-0.025 to -0.03em); reading text at normal width, 400. Sentence case, no tracked capitals, no labels above headings. The hero's second line is set in soft violet `#cbbcff` (a colour, not gradient text).

### Hierarchy
- Display clamp(2.6rem → 5.1rem); statement band up to 7rem.
- Heading clamp(2.1rem → 4rem); card titles clamp(1.7rem → 2.6rem).
- Lead 1.2–1.45rem; body 17–19px on public pages, 15–16px in the studio; label 14px/600.

## Layout

Public pages: a 1200px column on a 12-column grid; section heads split heading left, one sentence right; 112–168px between sections. The hero is centred over the aurora with the ad fan below, fading into the page. Studio: bar with tool tabs and mega-menus, composer, library sidebar, unchanged in structure.

## Elevation & Depth

Depth comes from glass over the aurora and from light. Glass panels: `rgba(22,18,36,.58)` with `backdrop-filter: blur(22px) saturate(140%)`, a 1px `rgba(255,255,255,.09)` edge and a bright inset top line.

### Shadow Vocabulary
- **Float** `0 24px 60px -12px rgba(0,0,0,.7), 0 2px 8px rgba(0,0,0,.4)`: dialogs, menus.
- **Glass** `inset 0 1px 0 rgba(255,255,255,.16), 0 20px 50px -20px rgba(0,0,0,.8)`: panels.
- **Action glow** `0 10px 30px -8px rgba(219,39,119,.55)`: the gradient action only.

## Shapes

Pills for every control (buttons, chips, toggles, the link field). Panels 18px, inner cards 12–14px, thumbnails 10px, fields 8px.

## Components

### Buttons
Gradient action (one per view), light primary, glass secondary, ghost. Hover lifts the glow; pressed scales to 0.97.

### Cards / Containers
Glass panels; never a glass panel inside a glass panel. The Pro plan gets a 1px gradient border and a violet wash.

### Inputs / Fields
Translucent fill, `#332d47` rule; focus turns the rule violet with a 3px violet ring.

### Navigation
Glass bar (blurred) over the page; current page is a light pill.

### Ad fan (signature)
`.fan` / `.fan-card`: seven real ads (4:5 and 9:16) fanned with rotation, the centre largest; they lean toward the pointer (`--mx`, `--my` set by `landing.js`) and rise in once on load.

### Selection ring (signature)
A 2px `--spectrum` gradient ring (mask-composite) around the picked ad, the Pro plan and the spec-row thumbnail.

## Do's and Don'ts

### Do:
- Show real ads; let them carry the colour.
- Put the credit cost on every button that spends credits.
- Keep motion to the aurora drift, the fan's rise and lean, and results coming into focus.

### Don't:
- Use gradient text or gradient fills on body panels.
- Use more than one gradient action per view.
- Put tracked-caps labels or eyebrows above headings.
- Fade sections in on scroll; content is visible by default.
