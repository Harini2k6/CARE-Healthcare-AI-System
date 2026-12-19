---
name: "CARE Lavender Clay"
description: "Soft 3D claymorphism design system for CARE (Clinical Anemia Risk Evaluator), pairing lavender-purple depth with warm cream surfaces and high-contrast clinical typography."
---

## Overview

CARE (Clinical Anemia Risk Evaluator) is a clinical machine-learning research application for predicting post-partum anemia risk. The interface combines approachable **Soft 3D Claymorphism** with clinical clarity: tactile, pillowy warm-cream cards float above a soft lavender-ivory canvas, anchored by confident pastel-purple actions, blush-pink accents, and unmistakable semantic status indicators.

The design system is built for obstetricians, clinical researchers, and maternity care teams. Every surface, chart, and form field prioritizes immediate scannability, calm confidence, and strict data integrity—never fabricating predictions or metrics, and reserving dedicated, spacious containers for the future 3D Blender mascot.

## Colors

The palette pairs rich lavender-purple primary actions with warm cream and soft ivory card surfaces, deep plum-navy typography, blush-pink highlights, and clear semantic colors for clinical risk states.

- **Primary:** Pastel-rich lavender purple (`#6233BA` / `#7B4FD4`) for active navigation, primary CTAs, and model highlights.
- **Secondary:** Light lavender (`#EAE1FF`) for mascot stage containers, metric sub-cards, and icon badges.
- **Background & Surfaces:** Warm cream and soft ivory (`#FBF6FD` canvas, `#FFFDFB` elevated clay cards) for a calm, approachable healthcare feel.
- **Accent:** Blush pink (`#D9468F` / `#FCE7F3`) used sparingly for secondary highlights and chart segments.
- **Semantic Status:** Soft green for *No Anemia Detected*, warm amber for *Anemia Detected* / warnings, and soft red for validation or system errors.

```yaml
colors:
  accent: "#D9468F"
  on-accent: "#161616"
  accent-container: "#FCE7F3"
  on-accent-container: "#831843"
  success: "#2E7D32"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  light:
    primary: "#6233BA"
    on-primary: "#FFFFFF"
    primary-container: "#7B4FD4"
    on-primary-container: "#FFFFFF"
    secondary: "#66558B"
    on-secondary: "#FFFFFF"
    secondary-container: "#EAE1FF"
    on-secondary-container: "#2D1B4E"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FBF6FD"
    on-background: "#231942"
    surface: "#FFFDFB"
    on-surface: "#231942"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F8F1FD"
    surface-container: "#F1E8FA"
    surface-container-high: "#E7DCF7"
    on-surface-variant: "#554B6E"
    outline: "#7B7485"
    outline-variant: "#D6CBE8"
  dark:
    primary: "#D2BCFF"
    on-primary: "#3E008F"
    primary-container: "#7B4FD4"
    on-primary-container: "#F2E8FF"
    secondary: "#D1BDF9"
    on-secondary: "#372759"
    secondary-container: "#504074"
    on-secondary-container: "#EADDFF"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#15121A"
    on-background: "#E7E0EC"
    surface: "#1D1924"
    on-surface: "#E7E0EC"
    surface-container-lowest: "#0F0D15"
    surface-container-low: "#211D29"
    surface-container: "#282332"
    surface-container-high: "#332D3F"
    on-surface-variant: "#CCC3D5"
    outline: "#958E9F"
    outline-variant: "#4A4453"
```

## Typography

**Plus Jakarta Sans** leads headlines, navigation, and metric values with friendly geometric warmth. **Instrument Sans** handles clinical descriptions, form labels, and table cells with crisp legibility. **Source Code Pro** formats dataset filenames, timestamps, and numeric clinical units. All numerical metrics use `tabular-nums` so values align cleanly across cards and tables.

```yaml
typography:
  display-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 36px
    fontWeight: 800
    lineHeight: 44px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 28px
    fontWeight: 800
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 24px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 20px
    fontWeight: 700
    lineHeight: 28px
    letterSpacing: -0.15px
  title-md:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 16px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Instrument Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Instrument Sans"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Plus Jakarta Sans"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 20px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Instrument Sans"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.2px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop uses a **12-column Fixed-Max-Width Grid** (`max-w-[1360px]` centered) with `24px` page padding and `20px–24px` card gutters. On the Dashboard, the left 4 columns are reserved for the spacious 3D Mascot Stage, while the right 8 columns house the welcome header, input cards, primary Run Analysis CTA, and results/metrics grid. Below `lg`, the layout reflows cleanly into stacked single-column or 2-column grids with zero horizontal overflow.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
```

## Elevation & Depth

CARE uses **Soft 3D Claymorphism** rather than flat borders or harsh drop shadows:
- **Clay Cards:** Warm cream surfaces (`surface`) with a soft outer ambient lavender-tinted shadow (`0 14px 32px -8px rgba(98, 51, 186, 0.12), 0 4px 10px -2px rgba(35, 25, 66, 0.05)`) paired with a subtle top-left inner highlight (`inset 0 2px 4px rgba(255, 255, 255, 0.9)`) and a soft bottom inner lip (`inset 0 -3px 6px rgba(98, 51, 186, 0.06)`).
- **3D Clay Buttons:** Elevated pill buttons with soft purple gradients, a tactile bottom inner shadow, and a gentle `-1px` lift on hover (`translateY(-1px)`) that presses down on active (`translateY(1px)`).
- **Recessed Containers:** Dropzones, input fields, and mascot placeholder stages use subtle inset shadows (`inset 0 2px 6px rgba(98, 51, 186, 0.08)`) on `surface-container-low` to feel softly carved into the surface.

## Shapes

Generous, pillowy corner radii define the 3D claymorphism aesthetic. Cards use `24px` (`xl`), inner metric tiles and inputs use `16px` (`lg`), and navigation pills and primary buttons use `9999px` (`full`).

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 16px
  lg: 20px
  xl: 24px
  2xl: 32px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are smooth, cushioned, and restrained—animating only `transform`, `opacity`, and `color` (never layout geometry). Hovering a clay card or button gives a gentle lift; pressing gives tactile compression. All motion respects `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0.8, 0.2, 1)
  surface-enter:
    duration: 280ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of voice:** Warm, clinically trustworthy, and plain-spoken. Address clinicians and researchers directly without hype or buzzwords.
- **Capitalisation:** Sentence case for descriptions, form helpers, and status messages; Title Case for page titles, navigation items, and card headings.
- **Clinical integrity:** Never fabricate predictions, model accuracy scores, class distributions, or patient history records. When backend data is not yet present, display clear, helpful awaiting-analysis or unavailable states.
- **Mascot constraint:** Never render placeholder robots, doctors, or illustrations inside mascot containers; keep them clean, spacious, and ready for the future Blender 3D GLB integration.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
