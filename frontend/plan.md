1. Scope: deliver the supplied Skillora marketing site, mock-authenticated product screens, 10-agent workspace, complete demo interactions, and handoff archive; default to mock mode because no backend is supplied.
2. Stack: Next.js App Router, React 19, strict TypeScript, Tailwind, pnpm, Framer Motion, GSAP/ScrollTrigger, Lenis, Three.js, Recharts, TanStack Query, React Hook Form and Zod where appropriate; avoid unavailable chart registries by implementing the ring API locally.
3. Structure: `app/` owns marketing, auth and protected product routes; `components/effects` houses the verbatim supplied MatrixRain/TextMorph and robot; `components/charts` owns score visualization; `components/layout` owns navigation and shell; `lib/` owns mock fixtures, API mode selection, auth state, utils and schemas.
4. Design movement: cyber-sophistication with editorial instrument-panel clarity; Core principles: explainable metrics, calm density, accessible contrast and motion that clarifies state.
5. Color philosophy: near-black surfaces keep focus on decisions; blue signifies readiness/action, teal marks evidence and completion, lavender and amber distinguish dimension families; error coral is reserved for real failures.
6. Layout paradigm: cinematic centered landing hero and robot framed by flanking content; app uses a 280px collapsible sidebar with spacious reading canvas, responsive overlays and responsive data panels.
7. Signature elements: neural-node S logo, fine matrix-rain/noise layer, five concentric readiness rings paired with evidence chips.
8. Interaction philosophy: every score can explain itself; controls produce visible, reversible simulation updates; all menus, buttons, sliders, uploads and traces have keyboard-accessible feedback.
9. Animation: use the supplied easing, reduced-motion support, gentle section reveals and controlled ring/agent transitions; throttle the matrix layer and do not animate layout or cover controls.
10. Typography: Bebas Neue only (as required), weight 400 without synthesis, fluid uppercase display hierarchy, minimum readable body sizing and generous line height.
11. Brand essence: career intelligence that explains fit, gaps and the next learning step; personality: precise, candid, capable.
12. Brand voice: plain-English and evidence-led; examples: “See the skills behind your readiness score.” and “Find the next step with the greatest impact.”
13. Wordmark/logo: create `public/brand/logo.svg`—a circular S made from two linked neural paths in electric blue and teal, with white-inverted circular favicon.
14. Signature brand color: electric blue `#2E5BFF`, balanced by teal `#00DFC1` as the evidence/completion accent.
15. Delivery: preserve all uploaded assets, expose public/auth/app routes and route manifest, keep demo data explicitly labelled, provide `.env.example`, Dockerfile, README, build/check scripts, live preview and requested zip.
