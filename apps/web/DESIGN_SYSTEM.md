# Resume Analyzer design system

The web app is a candidate review desk, designed around readable evidence rather than dashboard decoration. React and TypeScript provide the interface; the existing API remains responsible for parsing, scoring, batches, and persistence.

## Visual foundations

- **Work surface:** warm mineral paper (`#eae8e0`) with a quiet paper panel (`#f7f5ef`).
- **Ink:** deep pine (`#18352d`) for the role rail and assessment, near-black green for text.
- **Signal:** muted rust (`#ba5237`) for primary actions and small emphasis. Teal-green marks evidence and fit tracks.
- **Type:** system sans serif for controls and reading; Georgia for a small number of editorial headings and score figures.
- **Shape:** square corners, fine rules, compact spacing. Use panels to group evidence and interaction, not to decorate every element.

## Interaction patterns

- Keep the active role and criteria visible at the point of review; configure the role in a dedicated rail.
- Make upload, paste, progress, validation, and retry states explicit.
- Present candidate identity, fit, recommendation, and human-review context before detailed evidence.
- Put matched and missing skills side by side on wide screens and in sequence on narrow screens.
- Use a searchable, sortable candidate list with a persistent selected-candidate detail panel for batch and history.
- Use GSAP only for brief transitions. Core meaning and controls remain visible without motion; reduced-motion preference disables transitions.

## Accessibility and implementation

Controls retain labels, keyboard focus is visible, icons have text or accessible names, and status is not conveyed by color alone. The API key is injected by the same-origin Nginx proxy and is never bundled into browser assets. Avoid remote font or script dependencies.
