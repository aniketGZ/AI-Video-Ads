# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: self-serve founders (DTC and small software brands) who run Meta ads and need many creatives without a designer or agency. They paste their own brand link, leave the run going and come back to a finished campaign.

Secondary: agencies running the same flow for several client brands.

## Product Purpose

Ad Studio turns one brand link plus product photos into a launch-ready Meta campaign: at least 25 static ads and 25 video ads, each with copy, placements (1:1, 4:5, 9:16), targeting and a test plan. Success is a user who pastes a link, approves the run's cost, and leaves with ads they can upload to Ads Manager without rework.

## Positioning

Every claim, colour, word and visual traces back to the user's own website, and concepts come from the competitors' ads that are live on Meta right now (ranked by days running). It is a research-to-render pipeline, not a blank prompt box.

## Operating Context

- Routes: `/` landing, `/app` (also `/studio`) studio, `/pricing`, `/upgrade/campaign`, `/upgrade/checkout` (with `?topup=<credits>`).
- Studio tools: Campaign (brand link → research → ads), Image, Video, Templates & Library (format and industry filters, per-template URLs `/app?template=<id>#library`), saved creatives, inpaint editing.
- Usage is metered in credits; the cost is shown before a run starts. Free accounts get starter credits; paid plans are Free, Starter, Pro and Studio, plus top-up packs.
- Sign-in is Supabase (email; Google sign-in exists but may be switched off). New accounts get a one-time "What will you make?" step.
- Runs take minutes; results arrive progressively while the user watches or comes back later.

## Capabilities and Constraints

- Static HTML/CSS/JS served by a FastAPI app (`app.py`); no front-end framework or build step. Shared styles: `static/css/system.css` (loads first), `site.css` (marketing pages), `style.css` (studio).
- Video formats: UGC, product demo, motion graphics. No cinematic brand films.
- Market is global; nothing defaults to one country, language or currency.
- `static/generated/` is gitignored and must never be referenced from pages.
- Undecided: launch offers, social-proof counts, community feed (not to be shown until decided).

## Brand Commitments

- The name "Ad Studio" stays.
- Everything else visual (logo, colours, type, dark or light) may change in the 2026-11-30 redesign.

## Evidence on Hand

- Real run output: the Woodland demo run in `static/demo/woodland` and the files in `static/showcase_images`, `static/showcase_videos`, `static/landing/videos`.
- Tool thumbnails in `static/menu/`.
- No customer testimonials, customer counts, logo walls or performance metrics exist. Do not invent them.
- `static/landing/creatives` resemble competitor ads; do not present them as Ad Studio output.

## Product Principles

1. Show the ads. The output is the proof; real run output beats any description of it.
2. Price before press. Every action that spends credits says what it costs first.
3. One link is enough. The default path asks for a URL and nothing else; options are there for those who want them.
4. Traceable, never invented. Copy and claims come from the brand's site and live competitor ads, and the interface says where things came from.

## Accessibility & Inclusion

WCAG 2.2 AA as the working standard: 4.5:1 text contrast, visible focus, keyboard reachable controls, reduced-motion support.
