# Skillora — Complete Project Documentation & Architecture Guide

---

## 1. Executive Summary & What Skillora Does

### What is Skillora?
**Skillora** is an **Explainable Career Intelligence Platform**. In standard job boards or applicant tracking systems (ATS), job-seekers are usually presented with a single, opaque percentage score (e.g., *"You are an 80% match for this job"*) with zero explanation of why or how that score was computed.

Skillora replaces this "black box" with an **explainable 5-Dimensional (5D) readiness model** and a **10-stage autonomous multi-agent pipeline**. It analyzes a candidate's resume, cross-references it against market job descriptions and an active skills taxonomy, diagnoses high-impact skill gaps with mathematical evidence, allows candidates to test what-if scenarios through interactive sliders, provides personalized learning roadmaps, and generates an audit-ready **Career Readiness PDF Report**.

### The Core Problem It Solves
1. **The Black Box Problem:** Job seekers don't know why they are rejected or where they fall short.
2. **Keyword Guessing:** Candidates guess which keywords to put on their resume rather than understanding true skill depth and required proficiency.
3. **Inefficient Upskilling:** People waste hundreds of hours studying the wrong tools. Skillora ranks gaps by **marginal readiness delta** (which skill gives the greatest score improvement per hour invested).
4. **Hiring Bias & Lack of Auditability:** Traditional algorithms cannot explain their reasoning. Skillora attaches visible evidence notes, verifiable formulas, and reproducible agent audit trails to every score.

---

## 2. Tools & Technologies Used (Complete Tech Stack)

### Frontend Technologies
| Layer / Tool | Version | Purpose |
| :--- | :--- | :--- |
| **Next.js** | `15.5.27` | React meta-framework providing App Router, SSR, middleware, route handling, and optimized asset bundling. |
| **React** | `19.3.0` | Declarative UI library powering modern component state and client-side interactivity. |
| **TypeScript** | `5.9.3` | Strict static type checking across the entire frontend data layer and component contracts. |
| **Tailwind CSS** | `3.4.19` | Utility-first CSS styling, custom color variables, and responsive grid layouts. |
| **Zustand** | `5.0.15` | Minimal, high-performance client state management (manages user roles, UI drawers, audio effects, filters). |
| **TanStack React Query** | `5.104.1` | Asynchronous server-state synchronization, automatic caching, re-fetching, and optimistic mutations. |
| **Framer Motion / Motion**| `14.1.0` | Declarative component animations, layout transitions, and interactive slider morphs. |
| **GSAP** | `3.15.0` | High-fidelity timeline animations and hardware-accelerated motion sequences. |
| **Lenis** | `1.3.26` | Inertial smooth-scrolling experience across modern landing and application views. |
| **Three.js** | `0.186.1` | WebGL 3D rendering engine driving the procedural ambient robotic hero on the landing page. |
| **Recharts** | `3.10.1` | Composable charting library for salary bands, market demand historical trends, and forecast plots. |
| **jsPDF** | `4.2.1` | Client-side vector PDF generation for instantly downloading career readiness audit reports. |
| **Lucide React** | `1.54.0` | Clean, accessible SVG iconography unified across all screens. |
| **React Hook Form & Zod** | `7.89.0` / `4.6.5` | Form state management and schema validation for signup, signin, manual job analysis, and profile forms. |

### Backend Technologies
| Layer / Tool | Version | Purpose |
| :--- | :--- | :--- |
| **FastAPI** | `0.115+` | Modern, high-performance asynchronous web framework for Python with native async/await and OpenAPI 3.0 docs. |
| **Python** | `3.11+` | Primary backend language utilizing typing, async IO, and modern data structures. |
| **SQLAlchemy** | `2.0+` | Enterprise Object-Relational Mapper (ORM) configured with async `psycopg` drivers for asynchronous database queries. |
| **Pydantic** | `v2` | High-speed data parsing, strict input validation, and automatic schema generation. |
| **Alembic** | `1.13+` | Relational database schema migration management. |
| **Celery** | `5.4+` | Distributed asynchronous task queue for running multi-agent parsing, scoring, and analysis jobs. |
| **Redis** | `7.2` | In-memory key-value store used as Celery message broker, rate limiter store, and real-time pub/sub event bus. |
| **SlowAPI** | Latest | Redis-backed sliding-window rate limiting on sensitive routes (auth, uploads, API keys). |
| **Casbin** | Latest | Attribute- and Role-Based Access Control (RBAC) engine enforcing candidate vs recruiter vs admin permissions. |
| **Uvicorn** | `0.30+` | Lightning-fast ASGI web server implementation. |
| **Structlog** | Latest | Production JSON structured logging with contextual request IDs and automated PII scrubbing. |
| **Prometheus Instrumentator** | Latest | Real-time HTTP metrics exposed on `/metrics` for system monitoring. |

### Database & Storage
| Tool | Configuration | Purpose |
| :--- | :--- | :--- |
| **PostgreSQL 16** | Relational Database | ACID-compliant persistent storage with Row-Level Security (RLS) for true multi-tenancy. |
| **pgvector** | Extension (`Vector(384)`) | Vector database extension for storing sentence embeddings and running HNSW cosine similarity queries. |
| **pgcrypto** | Extension | PostgreSQL cryptographic primitives supporting native UUID generation and hashing. |
| **PgBouncer** | Connection Pooler | Transaction-mode connection pooling supporting high concurrent API throughput. |

### Machine Learning & Vector Search
| Component | Implementation | Details |
| :--- | :--- | :--- |
| **Sentence Transformers** | `all-MiniLM-L6-v2` | 384-dimensional dense sentence embeddings for semantic resume-to-job matching. |
| **Fuzzy Matching** | `RapidFuzz` | Sub-millisecond Levenshtein and token ratio matching for taxonomy skill entity resolution. |
| **Time Series Forecasting** | Holt-Winters / ARIMA | Market trend forecasting over 12-month historical job postings and 6-month projections. |

---

## 3. The Core Concept: Explainable 5D Career Readiness

Skillora’s hallmark is its **Five-Dimensional (5D) Career Readiness Model**. Instead of an unexplained score, the overall readiness $R \in [0, 100]$ is calculated as a weighted linear combination of five distinct, explainable compatibility dimensions:

$$R = 0.35 \cdot S_{\text{skill}} + 0.30 \cdot S_{\text{critical}} + 0.15 \cdot S_{\text{semantic}} + 0.10 \cdot S_{\text{exp}} + 0.10 \cdot S_{\text{market}}$$

### The 5 Dimensions Broken Down:

#### 1. Skill Coverage ($S_{\text{skill}}$, Weight: 35%)
- **What it measures:** The percentage of all skills requested in the job description (both required and optional) that the candidate possesses.
- **Why it matters:** Breadth of skills ensures the candidate can collaborate across technical boundaries and perform secondary duties.

#### 2. Critical Coverage ($S_{\text{critical}}$, Weight: 30%)
- **What it measures:** The coverage of **must-have, non-negotiable** core requirements (e.g., SQL for a Data Engineer, React for a Frontend Engineer).
- **Why it matters:** Missing a critical skill is a blocker, even if the candidate possesses 20 optional skills.

#### 3. Semantic Alignment ($S_{\text{semantic}}$, Weight: 15%)
- **What it measures:** The cosine similarity between the dense vector embedding of the candidate's resume text and the job description text:
  $$\text{sim}(u, v) = \frac{u \cdot v}{\|u\| \|v\|}$$
- **Why it matters:** Two candidates may have identical skill lists, but one candidate's project descriptions may describe high-scale distributed systems while the other describes basic school projects. Semantic embeddings capture contextual relevance and domain depth.

#### 4. Experience Fit ($S_{\text{exp}}$, Weight: 10%)
- **What it measures:** Candidate years of relevant experience compared to the job's minimum required years:
  $$\text{Ratio} = \min\left(1.5, \frac{\text{Candidate Experience Years}}{\text{Job Minimum Years}}\right), \quad S_{\text{exp}} = \min(100, \text{Ratio} \times 75)$$
- **Why it matters:** Evaluates seniority fit without over-penalizing high-aptitude candidates.

#### 5. Market Alignment ($S_{\text{market}}$, Weight: 10%)
- **What it measures:** Alignment of the candidate's skills with current market velocity and industry growth curves (calculated from job posting volume trends).
- **Why it matters:** Rewards mastery of modern, rising technologies over deprecated legacy frameworks.

### The Skill Proficiency Calibration Formula
A unique feature of Skillora is that having a skill on your resume does not grant 100% credit unless your proficiency meets the role's required bar. Skillora uses a **proficiency calibration curve with a guaranteed floor ($\alpha = 0.40$)**:

$$c_{\text{eff}} = c \cdot \left(\alpha + (1 - \alpha) \cdot \min\left(1, \frac{p}{r}\right)\right)$$

Where:
- $c$ = Base credit for matching the skill ($1.0$).
- $p$ = Candidate's self-rated or measured proficiency ($0.0 \le p \le 1.0$).
- $r$ = Required proficiency level set by the role (default $0.70$).
- $\alpha$ = Floor credit ($0.40$). Even if you are a beginner ($p \approx 0.1$), having baseline familiarity grants at least $40\%$ credit, while mastering it ($p \ge r$) yields the full $100\%$.

---

## 4. Multi-Agent Orchestration Architecture (The 10 AI Agents)

Skillora’s backend execution is modeled as a pipeline of **10 specialized autonomous agents**. When a candidate triggers an analysis run (via `/workspace` or `/agents/run`), the `AgentOrchestrator` runs them sequentially, passing an immutable state dictionary (`AgentState`) while publishing live progress events to Redis Pub/Sub:

```
[Resume File / Input]
         │
         ▼
 1. Resume Agent          ── Extracts raw text, sections, and structural blocks
         │
         ▼
 2. Skill Agent           ── Extracts raw skill entities via NER & fuzzy matcher
         │
         ▼
 3. Job Agent             ── Parses job description into required & optional sets
         │
         ▼
 4. Gap Agent             ── Computes exact skill gaps (Critical / Partial / Missing)
         │
         ▼
 5. Market Agent          ── Pulls real-time demand & salary benchmarks
         │
         ▼
 6. Recommendation Agent  ── Ranks optimal target roles & learning priorities
         │
         ▼
 7. Learning Agent        ── Builds personalized chronological milestone roadmap
         │
         ▼
 8. Explainability Agent  ── Generates human-readable "Why" evidence notes
         │
         ▼
 9. Report Agent          ── Assembles the complete Career Readiness Report payload
         │
         ▼
10. Validation Agent      ── Verifies cryptographic signatures, constraints & audit trail
```

### Detailed Agent Responsibilities:
1. **Resume Agent (`ResumeAgent`):** Ingests raw PDF, TXT, or DOCX documents, cleans typography, extracts work experience paragraphs, education records, and projects.
2. **Skill Agent (`SkillAgent`):** Scans extracted text against the active canonical taxonomy (`TAXONOMY_SKILLS`). Resolves synonyms and abbreviations (e.g., "k8s" $\rightarrow$ "Kubernetes", "py" $\rightarrow$ "Python").
3. **Job Agent (`JobAgent`):** Analyzes target job postings, distinguishing hard requirements from preferred "nice-to-haves".
4. **Gap Agent (`GapAgent`):** Calculates the difference between candidate proficiencies and target job expectations. Tags each skill as:
   - `MATCHED`: Candidate proficiency $\ge$ required level.
   - `PARTIAL`: Candidate has the skill, but proficiency $< 70\%$.
   - `CRITICAL`: Missing a non-negotiable core requirement.
   - `MISSING`: Missing an optional or secondary requirement.
5. **Market Agent (`MarketAgent`):** Evaluates salary bands, regional hiring velocity, and skill co-occurrence (e.g., pairs like "React + TypeScript" or "FastAPI + Docker").
6. **Recommendation Agent (`RecommendationAgent`):** Suggests 3–5 alternative job roles where the candidate's existing skill overlap is highest, minimizing upskilling friction.
7. **Learning Agent (`LearningAgent`):** Constructs a directed acyclic learning graph (DAG) outlining which skills should be learned first based on prerequisite dependencies (e.g., Learn SQL before distributed databases).
8. **Explainability Agent (`ExplainabilityAgent`):** Synthesizes natural language explanations. Explains *why* a gap exists and what quantifiable score gain the candidate can expect by closing it.
9. **Report Agent (`ReportAgent`):** Consolidates all agent outputs into a standardized, tamper-proof JSON data contract ready for UI visualization and PDF generation.
10. **Validation Agent (`ValidationAgent`):** Enforces platform integrity. Validates that readiness scores fall within $[0, 100]$, checks RBAC compliance, and records an immutable audit log entry.

---

## 5. Security & Multi-Tenancy Architecture

Skillora is built to enterprise compliance standards:

1. **Row-Level Security (RLS) Multi-Tenancy:**
   - Every workspace belongs to a `Tenant`.
   - Each database transaction executes `SELECT set_config('app.current_tenant', :tid, true)`.
   - PostgreSQL RLS policies (`ENABLE ROW LEVEL SECURITY`) prevent one tenant from reading another tenant's user profiles, resumes, or analyses.
2. **PII Column-Level Encryption at Rest:**
   - Personally Identifiable Information (such as candidate emails and full names) is encrypted using **AES-256-GCM** before being saved to PostgreSQL (`EncryptedText`).
3. **Deterministic Blind Indexing:**
   - Because encrypted fields cannot be searched using standard SQL indexes, Skillora computes a deterministic **HMAC-SHA256 blind index** (`compute_blind_index(email)`) stored in `email_index`. User lookups execute via $O(1)$ indexed equality checks on the HMAC digest without ever decrypting the column.
4. **Argon2id Cryptography:**
   - User passwords are salted and hashed using Argon2id with 64MB memory cost, 3 iterations, and 4 parallel threads.
5. **Role-Based Access Control (RBAC):**
   - Managed via Casbin with 3 distinct roles:
     - `candidate`: Can view their own profile, upload resumes, run analyses, chat with Copilot.
     - `recruiter`: Can view candidate benchmarks, search roles, inspect talent readiness.
     - `admin`: Has access to tenant analytics, system health, audit logs, and user management.

---

## 6. Database Schema & Data Models

The database contains 17 relational entities:

```
┌──────────────┐       1:N       ┌──────────────┐
│   Tenants    │ ─────────────── │    Users     │
└──────────────┘                 └──────────────┘
                                        │ 1:N
                        ┌───────────────┼───────────────┐
                        ▼               ▼               ▼
                 ┌──────────────┐┌──────────────┐┌──────────────┐
                 │   Resumes    ││  UserSkills  ││   ApiKeys    │
                 └──────────────┘└──────────────┘└──────────────┘
                        │ 1:N           │
                        ▼               │
                 ┌──────────────┐       │
                 │  Analyses    │ ◄─────┘
                 └──────────────┘
                  │ 1:N   │ 1:N
                  ▼       ▼
           ┌───────────┐ ┌───────────────┐
           │ SkillGaps │ │Roadmap/Report │
           └───────────┘ └───────────────┘
```

### Key Models:
- **`Tenant`**: Isolates workspaces (`id`, `name`, `status`, `created_at`).
- **`User`**: Account records (`id`, `tenant_id`, `email_index`, `email_encrypted`, `hashed_password`, `role`, `is_active`).
- **`Resume`**: Document records (`id`, `user_id`, `filename`, `raw_text`, `parsed_sections`, `status`).
- **`Skill`**: Active taxonomy catalog (`id`, `name`, `category`, `description`, `aliases`).
- **`UserSkillProficiency`**: Calibrated ratings (`user_id`, `skill_id`, `proficiency` [0–100], `verified`).
- **`Job`**: Market roles (`id`, `title`, `company`, `required_skills`, `optional_skills`, `experience_years`, `salary_range`).
- **`Analysis`**: 5D readiness calculations (`id`, `user_id`, `job_id`, `overall_readiness`, `dimension_breakdown`).
- **`SkillGap`**: Actionable gaps (`id`, `analysis_id`, `skill_id`, `gap_state`, `impact_score`, `evidence_note`).
- **`Roadmap`**: Milestone schedule (`id`, `user_id`, `milestones`, `target_role`).
- **`Outcome`**: Application tracking (`id`, `user_id`, `job_id`, `status` [Applied/Interview/Offered/Rejected]).
- **`Report`**: Audit-ready report metadata (`id`, `user_id`, `title`, `content_json`, `created_at`).
- **`ApiKey`**: Developer API keys (`id`, `tenant_id`, `key_hash`, `prefix`, `expires_at`).
- **`AuditLog`**: Compliance trail (`id`, `tenant_id`, `actor_id`, `action`, `resource`, `timestamp`).

---

## 7. Complete API Reference

All backend endpoints are prefixed with `/api/v1`:

### Authentication & Sessions (`/auth`)
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/auth/register` | Provisions a new candidate account + tenant workspace. |
| `POST` | `/auth/login` | Authenticates email & password; returns 8-hour JWT Bearer token. |
| `POST` | `/auth/refresh` | Refreshes session without requiring credentials. |
| `POST` | `/auth/logout` | Clears auth tokens and session cookies. |
| `POST` | `/auth/password-reset/request` | Requests a password reset token. |
| `POST` | `/auth/password-reset/confirm` | Confirms password change using token. |

### Candidates & Profiles (`/users`, `/resumes`, `/skills`)
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/users/me` | Fetches current user profile and role details. |
| `POST` | `/resumes` | Uploads resume file; triggers parsing pipeline. |
| `GET` | `/resumes` | Lists uploaded resumes. |
| `GET` | `/resumes/{id}` | Fetches extracted skills, experience blocks, and sections. |
| `POST` | `/resumes/{id}/skills/{s_id}/proficiency` | Calibrates proficiency slider for a specific skill. |
| `GET` | `/skills` | Returns the canonical skills taxonomy. |
| `GET` | `/skills/{id}/assessment` | Generates quiz questions for skill verification. |
| `POST` | `/skills/{id}/assessment` | Submits answers and updates verified proficiency. |

### Jobs & Market Analysis (`/jobs`, `/analyses`, `/market`, `/gaps`)
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/jobs` | Lists market benchmark roles with filters. |
| `GET` | `/jobs/{id}` | Detailed job requirements and required proficiency levels. |
| `POST` | `/jobs/manual` | Parses raw custom job text for immediate matching. |
| `POST` | `/jobs/compare` | Compares up to 4 roles side-by-side. |
| `POST` | `/analyses` | Computes full 5D readiness score for candidate vs role. |
| `POST` | `/analyses/{id}/simulate` | Runs "What-If" slider simulation. |
| `GET` | `/gaps` | Returns categorized skill gaps (Critical / Partial / Missing). |
| `GET` | `/market` | Returns 12-month demand series, ARIMA growth forecasts, and salary distributions. |

### Multi-Agent Pipeline, Roadmaps & Reports (`/agents`, `/roadmaps`, `/reports`, `/chat`)
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/agents/run` | Triggers the asynchronous 10-stage multi-agent run. |
| `GET` | `/agents/status/{id}` | Polls stage-by-stage agent execution progress. |
| `GET` | `/roadmaps` | Returns personalized learning milestone schedule. |
| `GET` | `/reports` | Lists generated career readiness snapshots. |
| `POST` | `/reports` | Creates a new audit-ready report snapshot. |
| `GET` | `/reports/{id}/download` | Downloads formatted PDF or plain-text report file. |
| `POST` | `/chat` | Queries the explainable Copilot with citation tracing. |
| `GET` | `/outcomes` | Tracks job application outcomes and response times. |
| `GET` | `/health` / `/health/ready` | Liveness and readiness system health probes. |

---

## 8. Frontend Architecture & Design System

### Layouts & User Navigation
The frontend provides two distinct environments:
1. **Public Marketing & Documentation Layer:**
   - Landing page (`/`), Documentation (`/docs`), Authentication (`/signin`, `/signup`, `/forgot-password`).
   - Features procedural 3D ambient graphics, interactive 5D ring charts, text morphing, and live sliders.
2. **Authenticated Career Platform Layer:**
   - Structured around a persistent topbar, breadcrumb path, and collapsible navigation sidebar:
     - **Intelligence:** `/dashboard`, `/workspace`, `/reports`
     - **Profile & Assets:** `/resume`, `/profile`, `/assessment`
     - **Market & Opportunities:** `/jobs`, `/jobs/compare`, `/analyzer`, `/market`
     - **Upskilling & Strategy:** `/gaps`, `/simulator`, `/roadmap`, `/copilot`
     - **Management:** `/outcomes`, `/settings`, `/admin`

### Design Aesthetics & Tokens
- **Design Language:** Neural Minimalist Cyber-Glassmorphism.
- **Palette Tokens:**
  - Background: `#0A0A0C` (Deep void black)
  - Surface Glass: `rgba(24, 24, 29, 0.82)` with `backdrop-filter: blur(18px)`
  - Primary Accent (Teal): `#00DFC1` (Growth, readiness, match indicator)
  - Core Blue: `#2E5BFF` (Critical coverage, action states)
  - Purple: `#D0BCFF` (Semantic match)
  - Amber: `#F5B544` (Partial skills, warnings)
  - Coral / Danger: `#FFB4AB` (Missing skills, critical gaps)
- **Typography:**
  - Body & Form Elements: **Inter** (`--font-inter`) for legible reading and input alignment.
  - Display Headings & Large Numbers: **Bebas Neue** (`--font-bebas`) for high-contrast titles.
  - Code, Badges, Metrics: **JetBrains Mono** (`--font-mono`) for monospace precision.

---

## 9. End-to-End User Walkthrough (Step-by-Step)

Here is how a user interacts with the entire system from start to finish:

```
[1. Sign In] ────► [2. Dashboard: 5D Score] ────► [3. Upload Resume] 
                                                         │
[6. Explore Jobs] ◄─── [5. View Skill Gaps] ◄─── [4. Calibrate Profile]
       │
       ▼
[7. Multi-Agent Run] ──► [8. Copilot & Roadmap] ──► [9. Download Report PDF]
```

1. **Sign In:** User enters credentials (`demo@skillora.ai` / `DemoSecurePassword2026!`). Frontend sets session token and redirects to `/dashboard`.
2. **Review Readiness:** The 5D concentric ring chart displays candidate readiness across Skill Coverage, Critical Coverage, Semantic Match, Experience Fit, and Market Alignment.
3. **Upload Resume:** Candidate uploads a resume on `/resume`. The parser extracts skills, education, and bullet points.
4. **Calibrate Proficiencies:** Candidate visits `/profile` to adjust proficiency sliders (e.g., raising SQL from 50 to 80), observing the live delta on the readiness gauge.
5. **Inspect Gaps:** On `/gaps`, the candidate reviews the Skill Gap Matrix and clicks **Why** to read the exact mathematical rationale for closing specific gaps.
6. **Compare Roles:** On `/jobs`, the candidate views matching roles and compares two jobs side-by-side on `/jobs/compare`.
7. **Run Agent Workspace:** On `/workspace`, candidate clicks **Start Run** to watch all 10 AI agents process their profile step-by-step.
8. **Consult Copilot & Roadmap:** Candidate consults `/copilot` to ask *"Why is SQL ranked higher than Docker for this role?"* and follows the milestone roadmap on `/roadmap`.
9. **Download Audit Report:** On `/reports`, the candidate selects the Career Readiness Snapshot and clicks **Download Export** to generate a clean, official report PDF.

---

## 10. How to Run Locally

### Running with Mock Mode (Instant Frontend Demo)
To run the complete frontend immediately with full mock fixtures (no database required):

```bash
# 1. Install dependencies
pnpm install

# 2. Configure mock mode in .env.local
NEXT_PUBLIC_USE_MOCKS=true

# 3. Start development server
pnpm dev
```
Open **`http://localhost:3000`** in your browser.

### Running with Full Live Backend (FastAPI + PostgreSQL)
To run the live Python backend alongside the frontend:

```bash
# Backend Setup
cd backend
python -m venv venv
venv\Scripts\activate          # On Windows
pip install -r requirements.txt

# Run FastAPI backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

In the root directory, configure `.env.local`:
```env
NEXT_PUBLIC_USE_MOCKS=false
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws
```
Start the frontend:
```bash
pnpm dev
```
The frontend will communicate directly with the live FastAPI backend on `http://localhost:8000/api/v1`.
