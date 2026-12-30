# Cyrrus Web Dashboard — Design Notes

## Visual Identity
Combines the **Breezy Labs** sky-blue / deep-navy palette with the monochrome restraint of the **Cyrrus / Breezy Trace** terminal UI: rounded panels, uppercase small section labels, heat-ramp activity sparklines, inverse toasts, and a keyboard-hint footer.

## Palette & Contrast Ratios (WCAG AA)

### Light Theme (default)
| Token | Hex | Role | Contrast on `#ffffff` |
|---|---|---|---|
| `--bg-page` | `#f5f7fa` | Page canvas | — |
| `--bg-surface` | `#ffffff` | Panels, cards, dialogs | — |
| `--bg-inset` | `#e8edf3` | Code boxes, kbd badges, tracks | — |
| `--text-primary` | `#0c1a2e` | Primary headings & body | ~17.5:1 (AAA) |
| `--text-secondary` | `#3d5169` | Descriptions & subtitles | ~8.0:1 (AAA) |
| `--text-muted` | `#4f667d` | Section labels, hints, dates | ~5.8:1 (AA) |
| `--color-sky` | `#0b6fa8` | Primary actions, active tabs, focus | ~5.3:1 (AA) |
| `--color-sky-accent` | `#3e9fd8` | Decorative accents & heat ramp | — |
| `--color-success` | `#0f6b43` | Running, included, current | ~6.6:1 (AA) |
| `--color-warning` | `#8f5600` | Embedding privacy note | ~6.2:1 (AA) |
| `--color-danger` | `#b3241b` | Dropped, forget, errors | ~6.4:1 (AA) |

### Dark Theme (`prefers-color-scheme: dark` / `[data-theme="dark"]`)
| Token | Hex | Role | Contrast on `#152030` |
|---|---|---|---|
| `--bg-page` | `#0c1420` | Page canvas | — |
| `--bg-surface` | `#152030` | Panels, cards, dialogs | — |
| `--bg-inset` | `#0a1018` | Code boxes, kbd badges, tracks | — |
| `--text-primary` | `#e8edf3` | Primary headings & body | ~13.9:1 (AAA) |
| `--text-secondary` | `#a0b8d0` | Descriptions & subtitles | ~7.8:1 (AAA) |
| `--text-muted` | `#849bb3` | Section labels, hints, dates | ~5.6:1 (AA) |
| `--color-sky` | `#5ab8e8` | Primary actions & active tabs (with `#0c1a2e` text) | ~7.5:1 (AAA) |

## Type Scale
- **Font stack**: System sans (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, ...`) and system mono (`"SF Mono", "Cascadia Code", "Fira Code", Consolas, ...`). Zero external font requests.
- `--text-xs`: `0.6875rem` (11px) — uppercase section labels (`letter-spacing: 0.08em`), kbd hints, table headers
- `--text-sm`: `0.8125rem` (13px) — table cells, buttons, form controls, descriptions
- `--text-base`: `0.9375rem` (15px) — body text
- `--text-lg`: `1.125rem` (18px) — brand, dialog titles, session IDs
- `--text-xl`: `1.5rem` (24px) — page titles, stat numbers
- `--text-2xl`: `2rem` (32px) — setup success icon

## Spacing & Radii
- 4px base grid: `--sp-1` (4px), `--sp-2` (8px), `--sp-3` (12px), `--sp-4` (16px), `--sp-6` (24px), `--sp-8` (32px), `--sp-16` (64px).
- Radii: `--radius-sm` (6px) inputs/buttons, `--radius-md` (10px) panels/cards, `--radius-lg` (14px) dialogs, `--radius-full` (9999px) status pills.

## Components
- **Topbar**: Brand button, Home/Settings nav links (`aria-current="page"`), system-aware theme toggle.
- **Stat Cards**: 4-up grid (2x2 on narrow screens) for Sessions, Active facts, Superseded, Tokens/turn.
- **Responsive Data Tables**: Full table on desktop/tablet; collapses into labeled cards (`data-label`) below `600px`.
- **Sparkline**: 30-day activity bar chart using a 6-step heat ramp (`--heat-0` to `--heat-5`).
- **Trace Candidates**: Ranked rows separating Included vs Dropped with plain-language reasons (`Why was this not sent?`).
- **Timeline**: Vertical supersession timeline with current vs struck-through superseded versions.
- **Dialogs & Toasts**: Focus-trapped modal dialogs (`role="alertdialog"`/`"dialog"`) for confirmations and add-fact; inverse bottom-right toasts inside an `aria-live="polite"` region.

## Keyboard Map
| Key | Action |
|---|---|
| `Tab` / `Shift+Tab` | Move through controls in logical order |
| `↑` / `↓` | Move between rows in Sessions and Facts tables |
| `←` / `→` | Switch tabs in Session view |
| `Enter` / `Space` | Open selected session or activate focused control |
| `/` | Focus fact search box |
| `n` | Open "Add a fact" dialog (Session Facts tab) |
| `Delete` / `Backspace` | Forget focused fact row (with confirmation) |
| `?` | Open keyboard shortcuts help dialog |
| `t` | Toggle light / dark theme |
| `r` | Refresh current view |
| `g h` / `g s` | Go to Home / Go to Settings |
| `Esc` | Close active dialog or blur search input |
