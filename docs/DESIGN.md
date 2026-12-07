---
name: "PDF-Ops"
description: "Local, privacy-first adaptive PDF workbench built in Modern Slate Utility style with Material 3 ergonomics."
colors:
  primary-solid: "#2563EB"
  primary-hover: "#1D4ED8"
  primary-dark-fg: "#60A5FA"
  primary-container-dark: "#172554"
  primary-container-light: "#DBEAFE"
  cyan-solid: "#0E7490"
  cyan-dark-fg: "#22D3EE"
  cyan-light-fg: "#155E75"
  cyan-container-dark: "#083344"
  cyan-container-light: "#CFFAFE"
  emerald-solid: "#047857"
  emerald-dark-fg: "#34D399"
  emerald-container-dark: "#064E3B"
  emerald-container-light: "#D1FAE5"
  amber-solid: "#B45309"
  amber-dark-fg: "#FBBF24"
  amber-light-fg: "#92400E"
  amber-container-dark: "#451A03"
  amber-container-light: "#FEF3C7"
  crimson-solid: "#DC2626"
  crimson-dark-fg: "#F87171"
  crimson-light-fg: "#B91C1C"
  crimson-container-dark: "#450A0A"
  crimson-container-light: "#FEE2E2"
  dark-canvas: "#0B0F17"
  dark-surface: "#111827"
  dark-card: "#1A2333"
  dark-hover: "#263348"
  dark-border: "#1F2937"
  dark-border-muted: "#334155"
  dark-text-primary: "#F8FAFC"
  dark-text-secondary: "#CBD5E1"
  dark-text-muted: "#94A3B8"
  light-canvas: "#F8FAFC"
  light-surface: "#FFFFFF"
  light-card: "#F1F5F9"
  light-hover: "#E2E8F0"
  light-border: "#E2E8F0"
  light-border-muted: "#CBD5E1"
  light-text-primary: "#0F172A"
  light-text-secondary: "#334155"
  light-text-muted: "#475569"
  on-solid-accent: "#FFFFFF"
typography:
  headline:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "18px"
    fontWeight: 700
    lineHeight: 1.3
  title:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "12px"
    fontWeight: 500
    lineHeight: 1.45
  label:
    fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.3
  label-mono:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.3
    fontFeature: '"tnum"'
rounded:
  xs: "6px"
  sm: "8px"
  md: "12px"
  lg: "16px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  2xl: "24px"
components:
  button-primary:
    backgroundColor: "{colors.primary-solid}"
    textColor: "{colors.on-solid-accent}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "12px 18px"
  button-primary-hover:
    backgroundColor: "{colors.primary-hover}"
  button-outlined:
    backgroundColor: "transparent"
    textColor: "{colors.dark-text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "12px 14px"
  card-surface:
    backgroundColor: "{colors.dark-surface}"
    textColor: "{colors.dark-text-primary}"
    rounded: "{rounded.md}"
    padding: "16px"
  card-elevated:
    backgroundColor: "{colors.dark-card}"
    textColor: "{colors.dark-text-primary}"
    rounded: "{rounded.md}"
    padding: "14px"
  badge-semantic:
    backgroundColor: "{colors.emerald-container-dark}"
    textColor: "{colors.emerald-dark-fg}"
    typography: "{typography.label}"
    rounded: "{rounded.xs}"
    padding: "4px 8px"
  status-banner-info:
    backgroundColor: "{colors.primary-container-dark}"
    textColor: "{colors.dark-text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "10px 12px"
  nav-item:
    backgroundColor: "transparent"
    textColor: "{colors.dark-text-primary}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "9px 10px"
    width: "212px"
  nav-item-active:
    backgroundColor: "{colors.primary-container-dark}"
    textColor: "{colors.primary-dark-fg}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "9px 10px"
  document-bar:
    backgroundColor: "{colors.dark-surface}"
    textColor: "{colors.dark-text-primary}"
    rounded: "{rounded.md}"
    padding: "10px 14px"
---

# Design System: PDF-Ops

## Overview

**Creative North Star: "The Local Document Workbench"**

PDF-Ops is a dependable, calm slate studio engineered for rapid offline document completion across desktop monitors and Android devices. Operating in Material 3 **Operate Mode**, the visual system puts tool clarity, deterministic feedback, and zero-leakage privacy ahead of decoration: deep nocturnal slate surfaces by default, crisp paper surfaces in light mode, disciplined cobalt-blue primary actions, and consistent Material Symbols (`ft.Icons`) replace fragmented legacy panels and promotional clutter.

Every workspace follows the same predictable rhythm—select a document from the persistent top bar, adjust focused parameters inside hairline-bordered surface cards, and monitor progress in the docked footer—so operators handling legal, financial, or confidential PDFs can move through all 12 tools without visual friction or cloud ambiguity.

**Key Characteristics:**
- **Dual-theme slate parity:** Deep Slate Dark Mode (default) and Crisp Paper Light Mode share one Material 3 token architecture tuned for >= 4.5:1 WCAG text and button contrast.
- **Tool-first surface discipline:** Grouped 4-shelf navigation, uniform `page_header` framing, and `section_card` containers keep all 12 tools visually coherent.
- **Tonal layering without drop shadows:** Surface hierarchy comes from stepped slate tones and 1px hairline borders rather than fuzzy shadow halos.
- **Tabular precision:** File sizes, page dimensions, page numbers, and keyboard shortcuts switch to monospace (`11px`) for clean vertical scanning.
- **Adaptive desktop-to-mobile parity:** The 3-pane desktop workbench (`>= 780px`) collapses smoothly into a top AppBar, 5-slot bottom `NavigationBar`, full 12-tool `NavigationDrawer`, and slide-over Inspector `EndDrawer` (`< 780px`).

## Colors

A disciplined slate neutral foundation paired with Electric Cobalt (`#2563EB`) for primary workflow actions and four theme-tuned semantic accents for verification, automation, caution, and destructive locks.

### Primary
- **Electric Cobalt** (`#2563EB`): Solid fill for primary CTA buttons (`primary_button`), the sidebar brand badge, and progress indicators, paired with Pure White (`#FFFFFF`) text (5.17:1 contrast).
- **Deep Cobalt Hover** (`#1D4ED8`): Hover state for solid primary actions and primary foreground accent in Light Mode (`ACCENT_PRIMARY_LIGHT`), delivering 5.13:1 contrast on Ice Blue Wash (`#DBEAFE`) and 6.70:1 on Pure White (`#FFFFFF`).
- **Luminous Sky Blue** (`#60A5FA`): Primary interactive foreground accent in Dark Mode (`ACCENT_PRIMARY_DARK_FG`), used for active rail item labels/icons, active outlines, and icon badges (6.76:1 on Midnight Cobalt Wash `#172554`, 8.55:1 on Deep Slate Canvas `#0B0F17`).
- **Midnight Cobalt Wash** (`#172554`): Tonal container background for active navigation pills, icon badges, and info status banners in Dark Mode.
- **Ice Blue Wash** (`#DBEAFE`): Tonal container background for active navigation pills, icon badges, and info status banners in Light Mode.

### Secondary
- **Deep Teal Cyan** (`#0E7490`) / **Bright Automation Cyan** (`#22D3EE` dark fg, `#155E75` light fg): Secondary Material 3 scheme accent reserved for OCR, Page Manager, Batch Pipeline automation, and image extraction presets, paired with `#083344` (dark) and `#CFFAFE` (light) container washes.
- **Verified Emerald** (`#047857`) / **Bright Mint Emerald** (`#34D399` dark fg): Semantic success and local-privacy verification accent (`"100% On-Device • Zero Cloud"` badge, loaded Active Document Bar border, `"Accessible"` security badge), paired with `#064E3B` (dark) and `#D1FAE5` (light) washes.
- **Ochre Amber** (`#B45309`) / **Warm Gold Amber** (`#FBBF24` dark fg, `#92400E` light fg): Semantic warning and encryption-prompt accent (AES-256 Quick Protect card, warning banners), paired with `#451A03` (dark) and `#FEF3C7` (light) washes.
- **Alert Crimson** (`#DC2626`) / **Soft Coral Crimson** (`#F87171` dark fg, `#B91C1C` light fg): Semantic danger and permanent-action accent (Redaction, Security locks, `"Encrypted"` badge, error banners), paired with `#450A0A` (dark) and `#FEE2E2` (light) washes.

### Neutral
- **Dark Slate Neutrals (Default Theme):**
  - **Abyssal Slate Canvas** (`#0B0F17`): Root application stage, thumbnail scroll well, and page backdrop.
  - **Charcoal Slate Surface** (`#111827`): Elevated AppBar, left navigation rail, right Document Inspector pane, section cards, and docked progress footer.
  - **Elevated Slate Card** (`#1A2333`): Nested inputs, tool directory tiles, metadata summary rows, empty-state panels, and output folder card.
  - **Muted Slate Hover** (`#263348`): Interactive hover surfaces, progress bar track, and neutral badge fills.
  - **Dark Hairline Border** (`#1F2937`): Pane dividers (`right`/`left`/`top`/`bottom` 1px borders) and header horizontal rules.
  - **Dark Control Outline** (`#334155`): Card, button, and dropzone 1px structural borders and scrollbar thumbs.
  - **Dark Text Hierarchy:** Crisp Paper White (`#F8FAFC`) for primary headings/titles (>= 14:1 on canvas), Cool Silver (`#CBD5E1`) for secondary descriptions (>= 9.5:1 on card), and Slate Mist (`#94A3B8`) for muted hints and group captions (>= 5.2:1 on card).
- **Crisp Paper Light Neutrals:**
  - **Crisp Paper Canvas** (`#F8FAFC`): Root application stage and thumbnail well.
  - **Pure White Surface** (`#FFFFFF`): Navigation rail, inspector pane, AppBar, and primary `section_card` surfaces.
  - **Soft Slate Card** (`#F1F5F9`): Nested cards, empty-state panels, tool directory tiles, and metadata rows.
  - **Cool Slate Hover** (`#E2E8F0`): Interactive hover backgrounds and light hairline dividers (`LIGHT_BORDER` `#E2E8F0`).
  - **Light Control Outline** (`#CBD5E1`): Card and control 1px structural borders and scrollbar thumbs.
  - **Light Text Hierarchy:** Deep Ink Slate (`#0F172A`) for primary text (>= 16:1 on white), Graphite Slate (`#334155`) for secondary copy (>= 9.5:1 on card), and Steel Slate (`#475569`) for muted captions (>= 6.5:1 on card).
- **Pure White On-Accent** (`#FFFFFF`): Text and icon color placed on solid primary, success, warning, or danger fills.

### Named Rules
**The Theme-Tuned Contrast Rule.** Never reuse a single accent hex verbatim for text across both themes: foreground accents switch between luminous dark-mode tints (`#60A5FA`, `#34D399`, `#FBBF24`, `#F87171`, `#22D3EE`) and deep light-mode inks (`#1D4ED8`, `#047857`, `#92400E`, `#B91C1C`, `#155E75`) so every label meets >= 4.5:1 contrast.
**The Rare Cobalt Rule.** Reserve Electric Cobalt (`#2563EB`) strictly for primary execution CTAs, active navigation state, and the brand mark—never use it to decorate passive containers or secondary metadata.

## Typography

**Body & UI Font:** System UI Sans (`system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif`) via Flet Material 3 defaults.
**Tabular / Code Font:** System Monospace (`ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace`) with tabular alignment for metrics and shortcuts.

**Character:** Compact, utilitarian, and scannable—tight size steps between `11px` and `18px` rely on weight (`W_500` to `W_700`, plus `W_800` on the `"PDF-Ops"` brand wordmark) and slate tone separation rather than oversized display scales.

### Hierarchy
- **Headline** (`W_700`, `18px`, `1.3` line-height): Workspace `page_header` titles across all 12 tools. (AppBar and compact drawer titles step to `16px` `W_700`/`W_800`; left-rail `"PDF-Ops"` brand mark sits at `15px` `W_800`.)
- **Title** (`W_600`, `14px`, `1.35` line-height): `section_card` titles, Quick Action card titles, `empty_state_panel` headings, and Inspector panel headers (`"Document Inspector"`, `"Document Details"`). Modal dialog titles use `15px` `W_600`.
- **Body** (`W_500`, `12px`, `1.45` line-height): Card descriptions, `page_header` subtitles, `status_banner` callouts, `empty_state_panel` body copy, navigation rail labels, and button text. The Active Document Bar filename and prompt title step slightly up to `13px` `W_600`.
- **Label** (`W_600`, `11px`, `1.3` line-height): Semantic `make_badge` pills, `section_card` subtitles, tool-tile subtitles, and status captions. Left-rail shelf group headers (`"WORKSPACE"`, `"TRANSFORM & COMPOSE"`, `"EXTRACT & INSPECT"`, `"PROTECT & AUTOMATE"`) use uppercase `10px` `W_700`.
- **Label Mono** (`W_600`, `11px`, `1.3` line-height, monospace): File sizes, page counts, point dimensions (`612 x 792 pt`), rendered preview counts, output folder path, and keyboard shortcuts (`Ctrl+O`, `Ctrl+D`, `Ctrl+I`, `Escape`).

### Named Rules
**The Monospace Metrics Rule.** File sizes, page dimensions, rendered page counts, output directory labels, and keyboard shortcut bindings always render in `11px` monospace so columns of technical document data align cleanly without jumping.

## Layout

PDF-Ops adapts continuously around a single breakpoint at `780px` (window bounds: minimum `360px x 600px`, default desktop launch `1240px x 840px`):

- **Desktop 3-Pane Workbench (`>= 780px`):**
  - **Left Navigation Rail (`236px` fixed width, `12px` padding):** Brand header (`"PDF-Ops"` + `"v1.0"` badge), scrollable 4-shelf tool directory (`WORKSPACE`, `TRANSFORM & COMPOSE`, `EXTRACT & INSPECT`, `PROTECT & AUTOMATE`) covering all 12 tools, Output Folder quick-open card, and `"100% On-Device • Zero Cloud"` privacy pill. *(Note: the surface brief drafted `232px`; the shipped `main.py` implementation uses `236px`.)*
  - **Center Flex Stage (`expand=True`):** Stacked vertically with zero outer gutter—persistent Active Document Bar (`20px` horizontal, `10px` vertical padding), scrollable tool stage (`20px` horizontal, `16px` vertical padding) anchored by `page_header` and 12-column `ResponsiveRow` grids (`12px` spacing/run-spacing for 2-column `md: 6` Quick Action cards; `10px` spacing for 3-column `md: 4` studio tool tiles), and a docked `4px` progress footer (`20px` horizontal, `4px` vertical padding).
  - **Right Contextual Inspector (`300px` fixed width, toggleable via `Ctrl+I`):** Header with `"Accessible"` / `"Encrypted"` badge and AcroForm field-count pill, filename chip, 4 tabular metadata rows, and an inner scroll well rendering up to 12 in-memory page thumbnails with click-to-zoom modal preview.
- **Compact / Android Adaptive Mode (`< 780px`):**
  - Top Material 3 `AppBar` (`elevation=0`) exposing the left `NavigationDrawer` trigger (all 12 tools grouped by shelf), `"PDF-Ops"` title + active tool badge, Inspector `EndDrawer` trigger (`320px` width), theme toggle (`Ctrl+D`), and About dialog button.
  - Center stage wrapped in `ft.SafeArea` with single-column (`xs: 12`) responsive cards and a 5-slot bottom `NavigationBar` (`Quick`, `Convert`, `Merge`, `Security`, `All Tools`).

## Elevation & Depth

PDF-Ops is **flat and tonally layered—there are zero drop shadows** (`AppBar` explicitly sets `elevation=0`, and containers omit `shadow` props). Depth is communicated strictly through stepped surface values and crisp `1px` borders:

1. **Level 0 — Root Canvas:** `#0B0F17` (dark) / `#F8FAFC` (light) forms the recessed stage behind the Active Document Bar, workspace scroll stage, and thumbnail preview well.
2. **Level 1 — Structural Panes & Primary Cards:** `#111827` (dark) / `#FFFFFF` (light) lifts the Navigation Rail, Document Inspector, AppBar, Active Document Bar, and `section_card` containers, separated from neighboring panes by `1px` hairline dividers (`#1F2937` / `#E2E8F0`).
3. **Level 2 — Nested Controls & Interactive Tiles:** `#1A2333` (dark) / `#F1F5F9` (light) distinguishes nested metadata rows, tool directory tiles, empty-state wells, and output folder cards, framed by `1px` muted outlines (`#334155` / `#CBD5E1`).
4. **Level 3 — Tonal Active & Hover States:** `#263348` (dark) / `#E2E8F0` (light) marks hover backgrounds, while semantic container washes (`#172554` / `#DBEAFE`, etc.) highlight active navigation pills and icon badges.

### Named Rules
**The Flat-By-Default Rule.** Never introduce fuzzy drop-shadow halos on cards, rails, or toolbars; convey separation solely through tonal surface steps and `1px` hairline borders.

## Shapes

Every interactive element and container draws from a 4-step rounded corner scale (`ThemeTokens.RADIUS_*`) paired with `1px` structural strokes:

- **`6px` (`RADIUS_XS`):** Compact semantic status badges (`make_badge`), Inspector metadata rows, and page thumbnail image frames.
- **`8px` (`RADIUS_SM`):** Primary and outlined buttons, navigation rail items, `page_header` icon badge (`40x40px`), Active Document Bar icon badge (`38x38px`), studio tool tiles, `status_banner` callouts, and thumbnail cards.
- **`12px` (`RADIUS_MD`):** `section_card` containers, Quick Action cards (`168px` height), Active Document Bar shell, and `empty_state_panel` boxes (`56x56px` inner icon well).
- **`16px` (`RADIUS_LG`):** Reserved scale step for larger modal containers and bottom sheets.
- **Scrollbars:** Custom `6px` thickness with `4px` corner radius (`ScrollbarTheme`), transparent track, and `#334155` (dark) / `#CBD5E1` (light) interactive thumb.

## Components

Every tool screen composes shared primitives from `pdf_ops/core/theme.py` so controls share uniform padding, radii, and contrast across all 12 workspaces.

### Buttons
- **Shape:** Gently rounded rectangle (`8px` radius via `RADIUS_SM`).
- **Primary (`primary_button`):** Solid Electric Cobalt (`#2563EB`) fill, Pure White (`#FFFFFF`) text and optional icon, `12px 18px` padding (`44px+` vertical hit target), `12px` `W_500` label. Supports semantic overrides (e.g., danger/success actions) via `bgcolor`.
- **Hover / Focus:** Transitions to Deep Cobalt (`#1D4ED8`) on hover with Material 3 focus-visible outline ring.
- **Secondary (`outlined_button`):** Transparent fill with `1px` muted outline (`#334155` dark / `#CBD5E1` light), `12px 14px` padding, `8px` radius, shifting to `#263348` / `#E2E8F0` on hover.

### Chips
- **Style (`make_badge`):** Compact semantic status pill (`6px` radius, `4px 8px` padding) combining an optional `12px` Material icon and `11px` `W_600` text.
- **Variants:** Tonal wash badges (e.g., `"100% Local"` on `#064E3B` / `#34D399`), solid high-emphasis Inspector badges (`"Encrypted"` on `#DC2626` / `#FFFFFF`, `"Accessible"` on `#047857` / `#FFFFFF`), and neutral metadata tags (`"P.1"`, `"PDF"` on `#263348` / `#CBD5E1`).

### Cards / Containers
- **Corner Style:** `12px` radius (`RADIUS_MD`) for `section_card`, `empty_state_panel`, and Quick Action cards; `8px` radius (`RADIUS_SM`) for nested tool directory tiles and thumbnail cards.
- **Background:** `#111827` (dark) / `#FFFFFF` (light) for primary `section_card` and Quick Action cards; `#1A2333` (dark) / `#F1F5F9` (light) for `empty_state_panel` and callout cards.
- **Shadow Strategy:** None (see Elevation & Depth).
- **Border:** `1px` solid muted outline (`#334155` dark / `#CBD5E1` light), shifting to `#047857` / `#34D399` on the loaded Active Document Bar.
- **Internal Padding:** `16px` default on `section_card` and Quick Action cards (`14px` on compact callouts, `24px` on `empty_state_panel`).

### Inputs / Fields
- **Style:** Inherited Material 3 outlined/filled `TextField` geometry styled by `build_flet_theme`, using `RADIUS_SM` (`8px`) visual rhythm, `#1A2333` / `#F1F5F9` container fill, and `#334155` / `#CBD5E1` outline.
- **Focus:** Material 3 primary ring in Luminous Sky Blue (`#60A5FA` dark) or Deep Cobalt (`#1D4ED8` light).
- **Error / Disabled:** Semantic Crimson (`#F87171` dark / `#B91C1C` light) border and helper text on invalid input; reduced opacity and muted label when disabled.

### Navigation
- **Desktop Left Rail:** `236px` wide `#111827` / `#FFFFFF` pane with `1px` right border. Grouped uppercase `10px` `W_700` shelf headers, `9px 10px` padded items with `8px` radius (`18px` icon + `12px` label). Active item receives tonal container fill (`#172554` / `#DBEAFE`), `1px` primary border, and `W_600` primary foreground text/icon.
- **Mobile Navigation (`< 780px`):** `NavigationBar` with 5 destinations (`Quick`, `Convert`, `Merge`, `Security`, `All Tools`) and tonal indicator pill, paired with a full 12-tool `NavigationDrawer` triggered from the AppBar menu icon.

### Signature Component: Active Document Bar & Page Header
- **Active Document Bar:** Full-width interactive drop/select bar at the top of the center stage (`10px 14px` padding, `12px` radius). In its idle state, clicking anywhere opens the native file picker (`Ctrl+O`). Once loaded, its border turns semantic Emerald (`#34D399` dark / `#047857` light), displays a `38x38px` success icon badge, extension pill, `11px` monospace `"Active Document • {size} • 100% On-Device"` line, clear icon button (`Esc`), and `"Change"` outlined button.
- **Unified `page_header`:** Top framing strip across all 12 tools combining a `40x40px` primary-tinted icon badge (`8px` radius, `1px` outline), `18px` `W_700` title + `12px` subtitle, optional trailing status badge, and a `1px` bottom hairline divider.

## Do's and Don'ts

### Do:
- **Do** use `ThemeTokens` color methods (`bg_app`, `bg_surface`, `bg_card`, `text_primary`, `primary`, etc.) and shared helpers (`page_header`, `section_card`, `status_banner`, `empty_state_panel`, `primary_button`, `outlined_button`, `make_badge`) so all 12 tools stay synchronized across Dark and Light themes.
- **Do** pair every primary CTA with `44px+` vertical hit height (`12px` vertical padding) on desktop and `>= 48dp` targets inside responsive `xs: 12` single-column cards on mobile (`< 780px`).
- **Do** keep `font_family="monospace"` at `11px` for file sizes, page counts, point dimensions, and keyboard shortcuts.
- **Do** expose every tool in both the desktop grouped rail and the compact `NavigationDrawer` so mobile users retain 100% feature parity.

### Don't:
- **Don't** add drop shadows or blur glows to cards, navigation rails, or AppBars; rely on surface tone step-ups and `1px` hairline borders.
- **Don't** place raw emojis in headers, buttons, or navigation labels—use Material Symbols (`ft.Icons`) exclusively.
- **Don't** hardcode light-only or dark-only text hex values inside tool views, and don't hardcode fixed desktop pixel widths on form inputs inside responsive columns.
- **Don't** introduce decorative marketing copy, cloud upload prompts, or external telemetry badges; keep copy crisp, technical, and 100% local.
