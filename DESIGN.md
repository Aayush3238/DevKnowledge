# DevKnowledge — Design Specification

## Principles

1. **Developer tool, not marketing page.** Dense, information-rich surfaces; short labels; tabular data; no decorative empty cards.
2. **Restraint over decoration.** Hairline 1px borders, flat neutral surfaces, one restrained blue accent. No gradients, neon, glassmorphism, drop shadows, or emojis.
3. **Typographic hierarchy.** Geist Sans for interface, Geist Mono for paths, symbols, line numbers and scores. Uppercase 10–11px micro-labels with letter-spacing; 12–13px body; 20–28px headings.
4. **8px grid, crisp corners.** 4–6px radius maximum on controls, 0 on panels and tables; consistent 16/24/32px spacing.
5. **Every element earns its place.** Navigation, counts, status, evidence and source references are visible without hunting.

## Palette (dark-first, OKLCH tokens in `app/globals.css`)

| Token | Purpose |
|---|---|
| `--background` | Page canvas (~#0b0d10) |
| `--card` | Panels (~#111418) |
| `--secondary` / `--muted` | Hover / inset surfaces |
| `--border` | 1px dividers and panel edges |
| `--foreground` | Primary text |
| `--muted-foreground` | Labels, secondary text |
| `--primary` | Single accent (#7aa2f7) for active states and primary actions |
| `--destructive` | Errors only |

Semantic status colors (indexed / warn / failed / source claim) are muted and used sparingly.

## Layout grammar

- **App shell:** 48px top bar with product mark, primary navigation, workspace switcher, account controls.
- **Dashboard:** compact metrics strip → repository table (status, branch, last indexed, actions) → two-column activity panel.
- **Repository workspace:** persistent left file/endpoint explorer (240px), main tabbed work area, optional right evidence/code drawer.
- **Tables & lists:** row hairlines, no card-per-row, tabular numbers, truncated paths with full title tooltip.
- **Code:** Monaco with line numbers, read-only; cited line ranges highlighted via jump-to-line affordance.
- **Graph:** layered DAG layout (dagre), edge-type filter, node selection showing source evidence.

## Interaction rules

- Keyboard-first: Enter to submit, Escape to close drawers, focus rings on all controls.
- Real loading, empty and error states; never show placeholder metrics.
- Citations are clickable chips that open the exact file/line range.
- Streaming answers render tokens progressively, then settle into structured claims with source/inference/unknown labels.
