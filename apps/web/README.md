# Resume Analyzer frontend

The recruiter workspace is a React, TypeScript, and Vite application. It uses the existing FastAPI service for analysis, batch ranking, and history. GSAP supplies short interface transitions and the interface disables those transitions when reduced motion is requested.

## Local development

Start the API on port 8000, then run:

```bash
cd apps/web
npm ci
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` to `http://127.0.0.1:8000`; set `API_PROXY_TARGET` to use another local API address. The browser never receives the API key.

## Production stack

```bash
docker compose up --build
```

Open `http://localhost:8501`. The frontend is served by Nginx, which proxies `/api/*` to the API service and injects `WEB_API_KEY` server-side. Set `WEB_API_KEY` to a recruiter role key when API authentication is enabled. Production deployment should terminate TLS at the hosting ingress or reverse proxy.

## Workflows

- **Single review:** upload PDF, DOCX, or TXT, or paste resume text; inspect score evidence and export the candidate JSON.
- **Batch ranking:** submit multiple resumes, inspect ranked candidates and per-file failures, and export a CSV.
- **History:** browse saved analyses, select a candidate, and export the candidate JSON.

Scores are decision support. A human reviewer must inspect the resume and evidence before making a hiring decision.
