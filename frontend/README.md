# Skillora — Career Intelligence

A responsive Next.js 15 / React 19 demo implementing the supplied Skillora landing and career-readiness product brief. It defaults to **mock mode**: every number and organization shown is illustrative, not a live market feed, production user record, hiring probability, or endorsement.

## Quick start

```bash
corepack enable
pnpm install
cp .env.example .env.local
pnpm api:types:local
pnpm dev
```

Open `http://localhost:3000`. `GET /manus-routes.json` returns the public page-route manifest.

## Demo access

- Candidate: `demo@skillora.ai` / `DemoSecurePassword2026!`
- Admin: `admin@skillora.ai` / `AdminSecurePassword2026!`
- Reset-form example token: `DEMO-RESET-2026`

The mock role cookie is an 8-hour **demo-only client-side switch**, not production authentication. In HTTPS Preview it is issued `SameSite=None; Secure` for cross-site iframe navigation; plain-HTTP local development uses `SameSite=Lax`. Live mode does not write or trust this cookie; it restores the role in memory from FastAPI. The UI role is for navigation only: the connected backend must enforce authentication and RBAC on every protected endpoint. This repository includes no production identity service or server-side authorization layer.

## Two-minute product walkthrough

1. Sign in as the candidate and inspect the five readiness dimensions, evidence note, role card, and skill gaps.
2. Open **Agent workspace**, start the local run, and follow all ten stages through Validation.
3. Open **Resume**, select a small PDF or TXT, inspect its local preview, then run the clearly labelled sample parse. Visit **Profile** to adjust a proficiency slider and see the illustrative delta.
4. Open **Jobs** or **Market intel**, then ask the **Copilot** why SQL is a high-impact example gap.
5. Sign out and sign in as the admin demo to inspect sample-only service health, audit, user, tenant, and outcomes panels.

## Routes

Marketing: `/`, `/docs`. Public auth: `/signup`, `/signin`, `/forgot-password`, `/reset-password?token=...`, `/auth/callback`. Candidate application: `/dashboard`, `/resume`, `/profile`, `/jobs`, `/jobs/compare`, `/jobs/:id`, `/analyzer`, `/gaps`, `/workspace`, `/roles`, `/roles/:id`, `/simulator`, `/assessment`, `/roadmap`, `/market`, `/reports`, `/copilot`, `/outcomes`, `/settings`. Admin: `/admin`. Branded special states: `/403`, `/404`, `/500` plus Next's not-found route.

## Mock and live API

`NEXT_PUBLIC_USE_MOCKS=true` is the safe default. Mock fixtures include 18 taxonomy skills, 12 fictional roles, a 5D score model, roadmap, demand/forecast samples, synthetic outcome/admin records and a timed ten-stage analysis trace. Switch to a configured API with `NEXT_PUBLIC_USE_MOCKS=false`, `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL`. The API adapter adds request IDs, in-memory bearer access tokens, cookie credentials, a one-time refresh attempt, parsed error envelopes, binary report downloads, and rate-limit events. Dashboard, resume/profile, jobs, manual analysis, gaps, recommendations, simulation, assessment, roadmap state, market, reports, copilot, outcomes, settings/API keys and admin reads are wired to the corresponding endpoints. It never uses browser `localStorage` for tokens.

`openapi.json` is a **frontend-development contract** synthesized only from the endpoint list in the supplied prompt; it is not a backend schema. Generate the local types with `pnpm api:types:local`. To trust an available FastAPI schema instead, set `NEXT_PUBLIC_API_URL` and run `pnpm api:types`; review the generated diff before using it. Optional Grafana linking uses `NEXT_PUBLIC_GRAFANA_URL`. Live OAuth, backend persistence, server-side role authorization, websocket/SSE streams and API-key issuance require that FastAPI service and its matching OpenAPI schema; the demo does not claim these backend services are running.

## Assets

- `components/effects/matrix-rain.tsx`: supplied MatrixRain source copied verbatim; globally layered at low opacity, disabled for reduced motion/hidden tabs.
- `components/effects/text-morph.tsx`: supplied TextMorph source copied verbatim; used in the main marketing heading/section headings.
- `public/assets/3d_robot.spline`: supplied Spline **editor** export, preserved verbatim. Spline's browser runtime needs an exported `.splinecode` scene; the bundled file is not that export.
- The current robot source is the built-in procedural Three.js fallback. Spline is used only when `NEXT_PUBLIC_SPLINE_SCENE` explicitly points to a real `.splinecode` URL; the supplied editor project itself is not silently requested as an incompatible runtime asset. When configured, the app loads the pinned Spline viewer browser component on demand; viewer-load errors return to the fallback. The fallback lazily renders a cursor-following bot and gracefully degrades when WebGL is unavailable.
- `components/charts/ring-chart.tsx`: locally implemented Bklit-compatible API because the registry component was not available in the supplied project.
- `public/brand/logo.svg`: original neural-path S mark; favicons are served from the brand assets.
- `components/layout/ambient-effects.tsx`: uses the exact supplied CloudFront MP4 on the landing page only.

## Commands

```bash
pnpm dev             # Next.js development server
pnpm build           # production compilation
pnpm start           # production server, PORT or 3000
pnpm lint            # ESLint
pnpm typecheck       # strict TypeScript
pnpm api:types       # generate from the live FastAPI /openapi.json
pnpm api:types:local # generate from the included prompt-derived contract
pnpm test:e2e        # Playwright specs
pnpm format:check    # Prettier check (verbatim supplied effects excluded)
```

Use `Dockerfile` for a container build. No database or real secrets are bundled; runtime values belong in deployment configuration. Do not use the local OpenAPI file as a substitute for the actual backend contract, and do not interpret illustrative analytics as measured results.
