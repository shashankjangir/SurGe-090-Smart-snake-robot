# SURGE 090 — Design System (`DESIGN.md`)

> Tactile robotics telemetry meets the Slush sticker palette and distorted glass: neutral, high-contrast control surfaces carry live hardware data while deliberate sticker accents, pixel-snake display type, and physics-grounded motion mark state and identity.

**Theme:** Light console surfaces (`#f8fafc` / `#ffffff`) with high-contrast ink (`#0f172a` / `#1e293b`), dark spatial viewports (`#03070e`), and Slush sticker accents.
**Single Source of Truth:** `generations/gen3-experimental-3d/backend/web_dashboard/static/tokens.css` (loaded first on every route: `/`, `/phone`). The separate Gen 2.1 website keeps its own copy.

---

## 1. Color Tokens

### Neutral & Console Surfaces
| Role | Token | Value | Usage |
| --- | --- | --- | --- |
| Background | `--color-bg-light` | `#f8fafc` | Page canvas |
| Card Surface | `--color-card-bg` | `#ffffff` | Control panels, cards, modals |
| Soft Mist | `--color-soft-mist` | `#e9e9e9` | Idle fills, scroll edge fades |
| Switch Track | `--color-switch-bg` | `#e9eef5` | Segmented switch background |
| Switch Hover | `--color-switch-hover` | `#dbe4ef` | Unselected switch hover |
| Border | `--color-border` | `#cbd5e1` | Hairline structural borders |
| Border Dark | `--color-border-dark` | `#64748b` | Interactive control borders |
| Ink Primary | `--color-brand-dark` | `#0f172a` | Headings, active labels, hard-edge frames |
| Ink Body | `--color-text-main` | `#1e293b` | Body copy, form values |
| Ink Muted | `--color-text-muted` | `#526176` | Secondary labels (WCAG AA compliant) |

### Slush Sticker & Semantic Accents
| Role | Token | Value | Usage |
| --- | --- | --- | --- |
| Brand Blue | `--color-brand-blue` | `#1d4ed8` | Primary interactive CTA, focus rings |
| Electric Blue | `--color-electric-blue` | `#4da2ff` | Target badges, focus accent |
| Sky Readout | `--color-sky-readout` | `#0369a1` | High-contrast speed/rate readouts |
| Mint Pop | `--color-mint-pop` | `#55db9c` | Running motion state, ticker highlight |
| Sunburst | `--color-sunburst` | `#ffd731` | Stopping state, caution sticker |
| Ember | `--color-ember` | `#fb4903` | Actual badge (black text), ticker highlight |
| Lavender | `--color-lavender` | `#e9ccff` | Sticker surface, ticker highlight |
| Voltage Violet | `--color-voltage-violet` | `#5c4ade` | Secondary spatial accent |
| Success | `--color-success` / `-bg` | `#15803d` / `#dcfce7` | Start CTA, accepted cue |
| Warning | `--color-warning` / `-bg` | `#b45309` / `#fef3c7` | Above-limit warnings |
| Danger / Stop | `--color-stop-danger` / `--color-danger-bg` | `#b91c1c` / `#fee2e2` | Emergency Stop, refused cue |

### Effects & Glass
- `--glass-bg`: `rgba(255, 255, 255, 0.42)`
- `--glass-bg-dark`: `rgba(15, 23, 42, 0.65)`
- `--glass-border`: `rgba(255, 255, 255, 0.75)`
- `--glass-highlight`: `rgba(255, 255, 255, 0.9)`
- `--headlight-glow`: `rgba(2, 132, 199, 0.55)`

---

## 2. Typography
- **Display Face (`--font-lateral`):** `'Bowlby One', 'Antonio', sans-serif` (crushed display, hero headline).
- **UI & Body Face (`--font-aeonik-pro`):** `'Inter', system-ui, sans-serif` (weights `400`, `500`, `600`, `700`, `800`).
- **Telemetry & Code (`--font-mono`):** `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace` with `font-variant-numeric: tabular-nums` on all live counters, joint angles, and rates.
- **Wrapping:** `text-wrap: balance` on headings, `text-wrap: pretty` on prose.

---

## 3. Spacing, Radii & Elevation
- **4 px Grid:** `--spacing-4` (4 px) through `--spacing-80` (80 px). Inside groups: `4–8px`; between groups: `16px`; between cards: `24px`; card padding: `16px`.
- **Nested Radius Rule:** `inner = outer - border - gap` (cards `--radius-cards: 20px`, pills/buttons `--radius-pills: 999px`, elevated `--radius-cards-elevated: 40px`).
- **Z-Index Layers:** `--z-base` (1), `--z-sticky` (20), `--z-dropdown` (100), `--z-dock` (900), `--z-modal` (1000), `--z-overlay` (9999).

---

## 4. Motion & Transitions
- **Durations:** `--dur-instant: 90ms`, `--dur-fast: 150ms`, `--dur-base: 220ms`, `--dur-slow: 360ms`.
- **Easings:** `--ease-out: cubic-bezier(0.16, 1, 0.3, 1)` (entrances/switches), `--ease-in-out: cubic-bezier(0.4, 0, 0.2, 1)`, `--ease-spring: cubic-bezier(0.34, 1.56, 0.64, 1)`.
- **Tactile Press:** `--press-scale: 0.96` on active buttons.
- **Portable `t-*` Utilities (`components.css`):** `t-card-lift`, `t-panel-reveal`, `t-badge-pop`, `t-error-shake`, `t-success-ring` (all guarded by `@media (prefers-reduced-motion: reduce)`).
- **Never `transition: all`:** Always list explicit composited properties (`transform`, `opacity`, `background-color`, `border-color`, `box-shadow`, `color`).

---

## 5. Signature Effects (Preserved)
1. **Distorted Glass** (`distorted-glass.js`) on the top navigation bar and hero ribbon.
2. **Pixel-Snake Headline** (`pixel-snake-heading.js`) for "SURGE 090".
3. **Announcement Ticker** (`announcement-ticker.js`) with explicit Play/Pause control.
4. The snake-strike generation transition was removed on 26 December 2026, when Gen 2.1 became a separate website.
5. **GridBeam & Liquid Grid** (`grid-beam.js`, `liquid-grid.js`) pausing when hidden, offscreen, or under reduced motion.
6. **Rolling Numbers** (`rolling-number.js`) and **Telemetry Wiggle** (`.telem-box:hover`, disabled under reduced motion).
7. **Gen 3 State Effects** (`pages/gen3-effects.js` + the "Gen 3 effects" block in `gen3.css`): directional tab slide, heading wipe, card and row rise, delete fold, record toast, disclosures, simulator link-up with camera settle, status tick, stale hatch, dialog entrance and training flow. `/gen3` only. Do not use `document.startViewTransition` there: it makes the STOP dock unclickable while it plays. `tests/test_gen3_effects.cjs` enforces this.

---

## 6. Interactive Design-System Utilities
- **Live Tweakpane Token & Motion Inspector** (`static/components/ds-tweakpane.js`): Optional floating/toggleable inspector (`?ds=1` or Design System button) to tune live CSS tokens (glass opacity, radius, motion speed, accent) in real time.
- **GSAP Staged Choreography** (`static/components/ds-gsap.js` with local/CDN fallback): Staggered hero/panel entrance timelines respecting `prefers-reduced-motion`.
- **Hairline Isometric Snake Figure** (`static/hairline-snake.html`): Single-stroke pointer-reactive isometric snake segment figure in `@lucasmarkes/hairline` style.
- **Design System & Architecture Diagram** (`templates/pages/design_system.html` / `/design-system` or embedded reference): Interactive token/component map built with editorial diagram-design principles.

---

## 7. Do's & Don'ts
- **Do** declare every color, radius, spacing step, and motion curve in `tokens.css`.
- **Do** keep `:focus-visible` outlines (`3px solid var(--color-focus-ring)`) and `40–44px` minimum hit targets.
- **Do** guard every animation with `@media (prefers-reduced-motion: reduce)`.
- **Don't** use `transition: all`, raw hex colors in page CSS, or remove existing DOM IDs/selectors wired to JS or `tests/test_*.cjs`.
