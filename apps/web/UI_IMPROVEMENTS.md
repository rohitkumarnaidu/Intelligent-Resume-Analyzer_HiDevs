# Web UI implementation

The production UI is a React, TypeScript, and Vite app deployed through Nginx. It uses the existing FastAPI service for analysis, batch, and saved history. A server-side same-origin proxy injects the recruiter API key.

## Workflows

1. Set a role brief and inspect its active context while reviewing one resume.
2. Analyze multiple resumes, scan and sort candidates, inspect selected evidence, and export ranking CSV.
3. Search and sort saved reviews, inspect candidate evidence, and export an individual report or archive.

## Product decisions

- Keep scoring and API response contracts unchanged.
- Keep the browser free of API secrets and remote font or script requirements.
- Use restrained GSAP transitions with reduced-motion support.
- Keep the result recommendation paired with explicit human-review guidance.

Build with `npm ci && npm run build` in `apps/web`. Run the complete local API and frontend with the commands in `README.md`.
