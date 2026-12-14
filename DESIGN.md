# VeriKarya Design System Specification (v2.0)

## 1. Visual Theme & Product Identity

**VeriKarya** is an academic integrity and similarity proofing studio engineered for Indonesian and international scholarly manuscripts (*skripsi, tesis, disertasi, artikel jurnal SINTA/internasional*).

**Visual World: Archival Proofing Studio (Operate + Read Hybrid)**
- **Aesthetic Philosophy:** Drawn from Swiss academic press proofreading desks, archival linen rag paper, and calm high-density modern studio software. The interface recedes so the manuscript, inline similarity highlights, and forensic evidence hold complete visual authority.
- **Zero-Slop Structural Discipline:**
  - Full-viewport `100dvh` 3-pane precision application shell (`Left Structure Rail` + `Center Proofing Canvas` + `Right Docked Inspector`) on desktop. Zero outer page scroll, zero marketing hero banners, zero floating developer bars over content.
  - **Surface Ladder Discipline:** Quiet separation by tonal shift and `1px` hairlines (`--border-hairline`). Never white bordered cards stacked on tinted pages, never nested cards inside cards, never one-sided vertical accent bars on rounded boxes, and never decorative eyebrows/kickers above headings.
  - **Restrained Chromatic Budget:** Warm stone/linen neutrals carry 92%+ of pixels. Deep Archival Cobalt (`#1B4B7A` Light / `#7AB3EB` Dark) is reserved strictly for primary actions, active selections, and focus rings. Five non-violet, colorblind-redundant source hues carry inline manuscript annotations.
  - **Zero Violet/Purple:** Violet, purple, and lavender are completely excluded from surfaces, accents, highlights, and charts.

## 2. Color Palette & Semantic Tokens

Every text pair is verified mathematically with `contrast-check.py` [Terverifikasi: local contrast-check.py execution across 28 pairs] to exceed WCAG 2.2 AA (`>= 4.5:1`; most pairs exceed AAA `>= 7.0:1`), and all interactive borders exceed `>= 3.0:1` (`SC 1.4.11`). Token definitions live in [tokens.css](design-system/tokens.css) and interactive layout rules in [styles.css](design-system/styles.css).

### Surface & Neutral Hierarchy

| Token | Light Hex | Light OKLCH | Dark Hex | Dark OKLCH | Role | Verified Ratio |
|---|---|---|---|---|---|---|
| `--surface-sheet` | `#FFFFFF` | `oklch(1 0 0)` | `#16191D` | `oklch(0.213 0.008 258)` | Manuscript paper sheet & inspector panel | Base |
| `--surface-well` | `#EFECE6` | `oklch(0.941 0.009 80)` | `#0B0D10` | `oklch(0.157 0.007 258)` | Center proofing desk well behind sheet | Base |
| `--surface-rail` | `#F7F6F3` | `oklch(0.972 0.005 85)` | `#111316` | `oklch(0.186 0.007 258)` | Left outline rail, hover wells, secondary zones | Base |
| `--surface-elevated` | `#FFFFFF` | `oklch(1 0 0)` | `#1D2127` | `oklch(0.246 0.011 258)` | Floating popovers, command palette, dialogs | Base |
| `--ink-primary` | `#17191C` | `oklch(0.213 0.007 255)` | `#ECEEF2` | `oklch(0.948 0.006 264)` | Primary body copy, manuscript text, scores | `17.61:1` (L) / `15.18:1` (D) |
| `--ink-secondary` | `#4B525C` | `oklch(0.437 0.017 257)` | `#A2AAB6` | `oklch(0.735 0.017 258)` | Metadata, secondary descriptions, inactive tabs | `7.89:1` (L) / `7.53:1` (D) |
| `--ink-muted` | `#555D68` | `oklch(0.478 0.018 257)` | `#949DA9` | `oklch(0.692 0.018 258)` | Rail captions, timestamps, gutter line numbers | `6.16:1` (L) / `6.78:1` (D) |
| `--border-hairline` | `#E4E1DA` | `oklch(0.908 0.009 82)` | `#272C34` | `oklch(0.292 0.014 258)` | Structural 1px pane dividers & row rules | Hairline |
| `--border-control` | `#8C949E` | `oklch(0.662 0.016 254)` | `#636B77` | `oklch(0.526 0.019 258)` | Interactive input/toggle/button boundaries | `3.07:1` (L) / `3.27:1` (D) |

### Interactive Brand & Semantic Status Tokens

| Token | Light Ink | Light Surface | Dark Ink | Dark Surface | Role | Verified Ratio |
|---|---|---|---|---|---|---|
| `--accent` | `#1B4B7A` | `#EBF3FA` | `#7AB3EB` | `#142A42` | Primary action, active tab, focus ring | `9.00:1` (L) / `7.96:1` (D) |
| `--accent-on` | `#FFFFFF` (on `#1B4B7A`) | N/A | `#0B141F` (on `#7AB3EB`) | N/A | Text on primary button fill | `9.00:1` (L) / `8.35:1` (D) |
| `--status-safe` | `#165E42` | `#E8F6F0` | `#5CC99B` | `#113026` | Safe similarity (`<= 20%`), verified DOI, No-Repo | `7.74:1` (L) / `8.63:1` (D) |
| `--status-warn` | `#8A4B08` | `#FCF2E3` | `#F0B45A` | `#382711` | Needs review (`21-35%`), year mismatch | `6.79:1` (L) / `9.56:1` (D) |
| `--status-danger` | `#A62626` | `#FDECEF` | `#F28482` | `#3A191D` | High risk (`> 35%`), homoglyph tampering, 404 DOI | `7.18:1` (L) / `7.05:1` (D) |

### Five Colorblind-Redundant Source Highlight Tokens (Zero Violet)

Each matched source uses three simultaneous cues: distinct editorial wash, high-contrast ink + underline style (`solid`, `dashed`, `dotted`, `double`, `wavy`), and an inline numeric rank badge (`1`..`5`).

| Source Rank | Hue Family | Light Ink / Wash | Dark Ink / Wash | Underline Style | Verified Ratio |
|---|---|---|---|---|---|
| `[1]` | Oxblood Crimson | `#8C1D24` on `#FDECEF` | `#FFB5B9` on `#3A191D` | `solid` (`2px`) | `7.95:1` (L) / `9.40:1` (D) |
| `[2]` | Archival Cobalt | `#144675` on `#EBF3FA` | `#9ECEFF` on `#142A42` | `dashed` (`2px`) | `8.66:1` (L) / `8.84:1` (D) |
| `[3]` | Burnt Ochre | `#784208` on `#FCF2E3` | `#FFD08A` on `#382711` | `dotted` (`2px`) | `7.34:1` (L) / `9.98:1` (D) |
| `[4]` | Pine Teal | `#12543F` on `#E8F6F0` | `#7CE0BA` on `#113026` | `double` (`3px`) | `7.98:1` (L) / `8.97:1` (D) |
| `[5]` | Warm Bronze | `#6A3C20` on `#F6EDE6` | `#F0BEA0` on `#332218` | `solid` (`1.5px` + offset) | `7.97:1` (L) / `9.10:1` (D) |

## 3. Typography & Hierarchy

Three purposeful voices with clear functional boundaries:
1. **UI Chrome & Data (`Plus Jakarta Sans`):** Clean geometric humanist sans-serif for navigation, inspector labels, controls, buttons, and tables. Fixed `rem` scale (no fluid `clamp()` jitter inside fixed tool panes).
2. **Academic Manuscript (`Newsreader`):** Optical-size editorial serif reserved strictly for the proofing sheet body, thesis title, and chapter headings at a comfortable reading measure of `64ch-68ch` (`line-height: 1.78`).
3. **Forensic & Telemetry Values (`JetBrains Mono`):** Used strictly for real technical identifiers (`SHA-256`, Unicode codepoints `U+0430`, DOIs, line anchors `¶1`, and keyboard shortcut keys). Never used decoratively.

### Fixed Studio Type Scale

| Role | Family | Size | Weight | Line Height | Tracking | Extras |
|---|---|---|---|---|---|---|
| Similarity Score | Plus Jakarta Sans | `2.25rem` (`36px`) | `700` | `1.0` | `-0.035em` | `tabular-nums` |
| Manuscript Title | Newsreader | `1.5rem` (`24px`) | `600` | `1.28` | `-0.015em` | `text-wrap: balance` |
| Chapter Heading | Newsreader | `1.125rem` (`18px`) | `600` | `1.35` | `-0.01em` | `margin-top > margin-bottom` |
| Manuscript Prose | Newsreader | `1.03125rem` (`16.5px`) | `400` | `1.78` | `0` | `max-width: 66ch` |
| Panel Section Heading | Plus Jakarta Sans | `0.875rem` (`14px`) | `600` | `1.3` | `-0.01em` | No kickers above |
| UI Control / Row Title | Plus Jakarta Sans | `0.8125rem` (`13px`) | `500` | `1.4` | `0` | Crisp contrast |
| Metadata / Caption | Plus Jakarta Sans | `0.75rem` (`12px`) | `400` | `1.4` | `0.005em` | `tabular-nums` where numeric |
| Forensic Code / DOI | JetBrains Mono | `0.75rem` (`12px`) | `500` | `1.4` | `0` | `font-variant-ligatures: none` |

## 4. Component Architecture & Interaction Signatures

1. **Three-Pane Full-Viewport Studio Shell (`100dvh`)**
   - Top Bar (`52px`): Rail collapse toggle, VeriKarya monogram + document switcher breadcrumb, underline view tabs (`Laporan Kemiripan`, `Audit Sitasi`, `Unggah & Repositori`, `Design System`), `⌘K` Command Palette button, `No Repository` trust indicator, `Pratinjau` state popover menu, Light/Dark theme toggle, and `Ekspor PDF` CTA.
   - Left Rail (`240px`, collapsible): Interactive Document Switcher (2 complete real scholarly papers), Chapter Outline with inline match-density bars, Zoom selector (`85%` / `100%` / `115%`), and Keyboard Shortcut footer.
   - Center Proofing Canvas (`flex: 1`): Desk well (`--surface-well`) framing the crisp paper sheet (`--surface-sheet`), margin paragraph markers (`¶1`..`¶7`), inline `<mark role="button">` highlights, **Anchored In-Context Proofing Popover**, and a right-edge **Interactive Document Minimap Heat-Rail**.
   - Right Docked Inspector (`388px`): Live `tabular-nums` similarity score + **3-Corpus Stacked Composition Bar with Vertical `20%` Campus Threshold Line** (interactive corpus filter), plus 3 Turnitin Enhanced sub-tabs:
     - `Grup Cocok` (4 Turnitin Match Groups: *Tanpa Sitasi & Kutipan*, *Tanpa Tanda Kutip*, *Tanpa Rujukan*, *Tersitasi & Dikutip*).
     - `Sumber` (Hairline-separated ranked sources with `Tampilkan tumpang-tindih` toggle, inline side-by-side diff, occurrence jumper, and Exclude trigger).
     - `Filter & Flag` (Real-time Interval-Union exclusion switches, custom `−` `8` `+` stepper, Forensic Unicode Homoglyph side-by-side glyph comparator, and Excluded Audit Trail with Restore).
2. **Anchored In-Context Proofing Popover (Signature Interaction)**
   - Clicking any highlighted passage inside the manuscript opens a crisp elevated proofing card right beside the text showing matched vs. source excerpts, match group badge, `←/→` occurrence stepping, and direct `Kecualikan` action. Escapes container overflow cleanly via fixed/viewport positioning and clamps safely inside viewport bounds.
3. **Interactive Live-Scan Simulator & 2s Asymmetric Hold-to-Delete**
   - In `Unggah & Repositori`, reviewers can pick a sample file, drop a document, or paste custom text and trigger a realistic 4-stage live scan pipeline (`Ekstraksi & OCR` -> `Deteksi Homoglyph` -> `Pencocokan 3 Korpus` -> `Interval-Union`) that generates a live interactive report immediately.
   - Destructive deletion enforces a 2-second continuous press-and-hold (pointer or keyboard `Space`) with smooth linear fill and zero accidental triggers, aligned with UU PDP Right to Erasure.
4. **Command Palette (`Ctrl+K` / `⌘K`)**
   - Native `<dialog>` overlay searching documents, chapters, matched sources, exclusion filters, and theme controls with full keyboard navigation (`↑`, `↓`, `Enter`, `Escape`).

## 5. Layout, Spacing & Elevation Principles

- **Spacing Scale (`4px` base):** `4px`, `8px`, `12px`, `16px`, `20px`, `24px`, `32px`, `48px`, `64px`.
- **Elevation Levels (Offset + Soft Blur Only, Zero Colored Glows):**
  - Level 0 (`--surface-well` / `--surface-rail`): Flat tonal plane.
  - Level 1 (`--shadow-sheet`): `0 1px 2px rgba(23, 25, 28, 0.05), 0 8px 24px -8px rgba(23, 25, 28, 0.08)` for the manuscript paper sheet.
  - Level 2 (`--shadow-popover`): `0 4px 12px rgba(23, 25, 28, 0.08), 0 16px 36px -12px rgba(23, 25, 28, 0.14)` for the in-context proofing popover, dropdown menus, and command palette.
  - Level 3 (`--shadow-dialog`): `0 12px 32px rgba(23, 25, 28, 0.16), 0 28px 64px -16px rgba(23, 25, 28, 0.22)` for native `<dialog>` audit modals.
- **Browser Surfaces Craft:** Themed `::selection`, custom hairline scrollbars, `2px` `--accent` `:focus-visible` outlines with `2px` offset, `text-underline-offset: 3px`, and `font-variant-numeric: tabular-nums` across all numerical readouts.

## 6. Motion & Micro-Interaction Discipline

- **Product Speed (`150ms-240ms`):** Fast, crisp exponential ease-out (`cubic-bezier(0.22, 1, 0.36, 1)`) for popovers, drawers, tabs, and state transitions. No theatrical page-load choreography.
- **Tactile Feedback:** Buttons apply `transform: scale(0.97)` on `:active`; switches slide cleanly via `transform: translateX(...)` (composite-only); stacked corpus bar segments animate smoothly on filter recalculation.
- **Reduced Motion:** `@media (prefers-reduced-motion: reduce)` collapses transitions and disables pulse animations immediately.

## 7. Responsive Breakpoints & Touch Ergonomics

- **Desktop Studio (`>= 1180px`):** Full 3-pane layout (`240px` Left Rail + Fluid Center Canvas with Minimap + `388px` Right Inspector).
- **Compact Desktop / Tablet (`768px - 1179px`):** Left Rail collapses into an on-demand slide-over drawer; Right Inspector stays docked (`340px`) on `>= 960px` or converts to a Bottom Sheet on `< 960px`.
- **Mobile (`<= 767px`):** Single-column full-height proofing canvas, streamlined 2-row or compact top bar with scrollable tab strip, floating bottom pill `Inspektor (24%)` opening a responsive Bottom Sheet (`max-height: 82dvh`, drag handle, `Escape` & backdrop dismiss), and `>= 44px x 44px` minimum tap targets on all interactive controls. Zero horizontal overflow across `1440px`, `1024px`, `820px`, and `390px`.

## 8. Content States & Resilience

Every core workspace supports five testable states cleanly accessible via the top-bar `Pratinjau` menu:
- **Normal:** Full real academic manuscript, live interval-union scoring, forensic homoglyph audit, and citation table.
- **Worst Case (Stress Test):** 140+ character unbreakable titles, extreme long domains, 99.4% score edge case, `0` matches edge case, verifying truncation (`overflow-wrap: anywhere`, `text-overflow: ellipsis`, zero clipped pills).
- **Kosong (Empty):** Teaches the workflow with a clear direct upload CTA and sample manuscript launcher.
- **Memindai (Loading):** Structural document & inspector skeletons matching final dimensions (zero CLS layout shift, no bare centered spinner).
- **Error 429 (Quota / Rate Limit):** Explains the exact limit, displays retry countdown, and offers a working `Muat Ulang Laporan` recovery button.

## 9. Recommended Production Stack Mapping (Verified 2026-12-09)

All package versions and license/OSV status below are [Terverifikasi: npm registry & OSV.dev audit 2026-12-09] and implemented in the interactive prototype at [index.html](design-system/index.html) and [app.js](design-system/app.js):

- Framework: `next@16.5.1` + `react@19.3.1` + `tailwindcss@4.3.5`
- Accessible Headless Primitives: `@base-ui/react@1.9.0` (Dialog, Popover, Switch, Tabs, Drawer) + `cmdk@1.1.1` (Command Palette) + `sonner@2.0.8` (Undoable Audit Toasts)
- PDF Coordinate Proofing: `pdfjs-dist@6.5.438` (text layer + exact quad highlight overlay)
- Motion & Icons: `motion@15.0.2` + `@phosphor-icons/react@2.1.10` (`regular` `1.75px` stroke consistency)
