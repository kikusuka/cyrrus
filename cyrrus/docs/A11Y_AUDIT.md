# Dashboard accessibility audit (M5.3)

Scope: `cyrrus/web/` — index.html, app.js, style.css. Method: static review
of markup patterns, ARIA usage, keyboard handling, CSS contrast tokens,
and motion/media queries. No screen reader or axe-core run — findings are
code-level, marked accordingly.

## What is already solid

- **Keyboard**: skip link (`skip-link` → `#main-content`), `:focus-visible`
  rings on every interactive element, full shortcut map (`/ ? n t r g h
  g s Esc`, arrows in tables), Escape closes dialogs and blurs inputs,
  `g`-chord navigation.
- **Semantics**: `role="alertdialog"` + `aria-modal` + focus trap +
  focus restore on dialogs; `role="status" aria-live` toast region;
  `aria-current="page"` on nav; `scope="col"` on table headers;
  `aria-label`/`aria-hidden` on icon-only controls; `<label for>` on
  form fields; `lang`, `viewport`, document `<title>`.
- **Motion**: `prefers-reduced-motion` media query disables transitions.
- **Theming**: `prefers-color-scheme` dark palette + manual `data-theme`
  override + `color-scheme` meta so form controls match.
- **Contrast (by inspection)**: light theme `--text-muted #4f667d` on
  `#f5f7fa` ≈ 5.9:1; dark `--text-muted #849bb3` on `#0c1420` ≈ 7:1 —
  both above WCAG AA for normal text. Semantic colors (success/warning/
  danger) are paired with text labels, not color alone.

## Fixed in this pass (2026-12-29)

The M4.1 Knowledge page initially shipped without keyboard parity:

1. `/` shortcut only focused `#fact-search` (session screen) — now falls
   back to `#knowledge-search` on the Knowledge screen.
2. `r` refresh ignored the Knowledge screen — now reloads sources.
3. `n` did nothing on Knowledge — now focuses the ingest path input.
4. No `g k` chord — added, plus a row in the `?` shortcuts dialog.

## Remaining gaps (honest list)

- **No automated a11y test** — no axe/playwright in the suite; the audit
  is manual. A `pa11y`/`axe-core` CI job against the mock screens would
  catch regressions cheaply (mock mode needs no backend).
- **Tables use `role="link"` rows** — works, but a real `<a>` or
  `role="button"` semantics review per table would be more correct for
  screen readers announcing "link" on non-navigation rows.
- **Dynamic toasts** rely on `aria-live="polite"` — rapid successive
  toasts may be dropped; acceptable, noted.
- **Contrast verified by computation on two tokens only** — a full
  token-pair sweep (badges, heatmap cells, disabled states) needs a
  contrast tool run.
- **No visible focus style on `outline: none` base** — mitigated by
  `:focus-visible` box-shadow rings everywhere checked; any new component
  must reuse `.btn`/`.form-input` classes to inherit it.
- **The `?` shortcut dialog and theme toggle lack visible text labels** —
  they have `aria-label`s; a visible-label pass is a design decision.

## Verdict

Above-average for a hand-rolled dashboard: the foundations (skip link,
focus management, live regions, reduced motion, AA-ish palette) are all
present. The M4.1 page briefly broke keyboard parity — fixed above and
now covered by the shortcut map. Biggest remaining item is an automated
a11y check in CI rather than more manual review.
