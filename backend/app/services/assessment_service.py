"""Curated & rubric-backed skill validation checks without leaking answer keys or conflating evidence."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.taxonomy import taxonomy_service
from app.models.models import AuditLog, SkillAssessmentAttempt, User
from app.services.profile_service import ensure_tenant_rls


ASSESSMENT_DISCLAIMER = (
    "Practice assessment checks produce assessment_evidence only. They stay separate from "
    "resume-extracted work experience and do NOT issue accredited certifications."
)

CURATED_QUESTION_BANKS: Dict[str, List[Dict[str, Any]]] = {
    "python": [
        {
            "id": "py-q1",
            "prompt": "Why should mutable objects like `[]` or `{}` NEVER be used as default function parameter values in Python?",
            "options": [
                "Python raises a SyntaxError on mutable defaults",
                "Default arguments are evaluated once at function definition time and shared across calls",
                "Mutable defaults bypass type hints during compilation",
                "They cannot be garbage-collected after process exit",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Default values bind once when `def` executes, so mutating them persists state across future calls.",
        },
        {
            "id": "py-q2",
            "prompt": "When building async database request handlers in FastAPI, what blocks the event loop?",
            "options": [
                "Awaiting an asyncpg query",
                "Calling `time.sleep()` or synchronous blocking I/O inside an `async def` coroutine",
                "Returning a Pydantic BaseModel",
                "Using `asyncio.gather()` on independent coroutines",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Synchronous blocking calls inside `async def` stall the single-threaded event loop for all concurrent requests.",
        },
        {
            "id": "py-q3",
            "prompt": "Which built-in construct guarantees deterministic cleanup of files or locks even if an exception is raised?",
            "options": [
                "Relying on `__del__` during GC",
                "Using a `with` / `async with` context manager",
                "Wrapping imports inside try/except",
                "Calling `gc.collect()` manually",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Context managers execute `__exit__` / `__aexit__` deterministically upon block exit.",
        },
    ],
    "sql": [
        {
            "id": "sql-q1",
            "prompt": "Why does PostgreSQL enforce `FORCE ROW LEVEL SECURITY` in addition to `ENABLE ROW LEVEL SECURITY` on tenant tables?",
            "options": [
                "It disables foreign key validation for faster writes",
                "It ensures table owners and privileged roles remain subject to policies when `NOBYPASSRLS` applies",
                "It replaces primary key indexes automatically",
                "It caches query plans across tenants",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "`ENABLE` alone exempts table owners unless `FORCE ROW LEVEL SECURITY` is enabled.",
        },
        {
            "id": "sql-q2",
            "prompt": "When filtering a large table by `(tenant_id, created_at)` in sorted order, which index structure matches the query most directly?",
            "options": [
                "Separate single-column index on `created_at` only",
                "Composite B-tree index on `(tenant_id, created_at)`",
                "Hash index on `created_at`",
                "Full-text GIN index on numeric timestamps",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Leading with equality column `tenant_id` followed by range/order column `created_at` allows an index range scan.",
        },
        {
            "id": "sql-q3",
            "prompt": "What distinguishes `LEFT JOIN` from `INNER JOIN` in relational reporting queries?",
            "options": [
                "`LEFT JOIN` discards unmatched rows from both tables",
                "`LEFT JOIN` retains all left-table rows and fills unmatched right columns with NULL",
                "`LEFT JOIN` enforces unique constraints automatically",
                "`LEFT JOIN` can only join primary keys",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "`LEFT JOIN` preserves unmatched left rows with NULL right-side attributes.",
        },
    ],
    "postgresql": [
        {
            "id": "pg-q1",
            "prompt": "Which setting pattern avoids leaking tenant context across pooled connections in async SQLAlchemy?",
            "options": [
                "Global session variables shared across processes",
                "Transaction-local `SELECT set_config('app.current_tenant', :tid, true)` inside the active transaction",
                "Storing tenant ID inside client cookies without DB enforcement",
                "Calling `SET ROLE` once on application startup",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "The `true` (`is_local`) parameter scopes `set_config` strictly to the current transaction.",
        },
        {
            "id": "pg-q2",
            "prompt": "What happens if `set_config('app.current_tenant', ..., true)` runs before an intermediate `await db.commit()` on a connection pool?",
            "options": [
                "It persists permanently for the lifetime of the server",
                "The commit ends the transaction, clearing transaction-local settings for subsequent queries",
                "PostgreSQL automatically copies it to all pool connections",
                "It elevates the user to superuser",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Transaction-local GUCs reset at COMMIT/ROLLBACK, so subsequent operations in a new transaction must re-assert context.",
        },
    ],
    "fastapi": [
        {
            "id": "fa-q1",
            "prompt": "How does FastAPI enforce request input contracts cleanly before route business logic executes?",
            "options": [
                "Evaluating raw `request.body()` with regex only",
                "Validating payloads against Pydantic v2 models via dependency/parameter injection",
                "Trusting HTTP headers for schema types",
                "Running synchronous pickle deserialization",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "FastAPI validates and coerces inputs via Pydantic schemas and raises 422 on invalid structures.",
        },
        {
            "id": "fa-q2",
            "prompt": "Why should ownership checks verify `resource.tenant_id == current_user.tenant_id` server-side?",
            "options": [
                "To speed up JSON serialization",
                "To prevent IDOR when clients tamper with resource IDs or request bodies",
                "To avoid using HTTPS",
                "To cache user passwords in memory",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Client-supplied identifiers must never grant access without server-verified tenant and user ownership.",
        },
    ],
    "docker": [
        {
            "id": "dk-q1",
            "prompt": "Why are multi-stage builds recommended in production Dockerfiles?",
            "options": [
                "They force containers to run as root",
                "They keep build toolchains out of the final runtime image, reducing size and attack surface",
                "They skip dependency resolution",
                "They disable network isolation",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Multi-stage builds copy only compiled/runtime artifacts into the clean final base image.",
        },
        {
            "id": "dk-q2",
            "prompt": "Why should `COPY requirements.txt .` and `RUN pip install` appear before `COPY . .`?",
            "options": [
                "Docker ignores files copied after pip install",
                "To leverage Docker layer caching so code edits don't invalidate dependency installation layers",
                "It compresses database volumes",
                "To run multiple containers in one layer",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Placing stable dependency manifests earlier preserves build cache during frequent source changes.",
        },
    ],
    "kubernetes": [
        {
            "id": "k8s-q1",
            "prompt": "What distinguishes a Kubernetes `readinessProbe` from a `livenessProbe`?",
            "options": [
                "`readinessProbe` restarts the Pod while `livenessProbe` deletes the Namespace",
                "`readinessProbe` controls Service endpoint traffic routing; `livenessProbe` triggers container restarts",
                "They are identical aliases",
                "`livenessProbe` only checks DNS records",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Unready pods are removed from load-balancer endpoints without unnecessary restarts.",
        },
        {
            "id": "k8s-q2",
            "prompt": "Why must Pod specs avoid `privileged: true` and root UID 0 for application workloads?",
            "options": [
                "Kubernetes cannot pull images otherwise",
                "Principle of least privilege limits blast radius if the application process is compromised",
                "It speeds up DNS resolution",
                "Non-root containers skip TLS",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Least-privilege security contexts reduce container breakout risk.",
        },
    ],
    "machine learning": [
        {
            "id": "ml-q1",
            "prompt": "Why must train/validation scaling parameters (mean, variance) be fit strictly on training folds?",
            "options": [
                "To make gradient descent diverge",
                "Fitting scalers on the full dataset leaks test distribution information and inflates evaluation metrics",
                "Validation sets cannot contain floats",
                "To double dataset size",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Computing statistics across validation/test data introduces subtle data leakage.",
        },
        {
            "id": "ml-q2",
            "prompt": "In time-series forecasting evaluation (e.g., Holt's linear trend), why use rolling-origin backtesting instead of random k-fold?",
            "options": [
                "Random splits preserve temporal ordering",
                "Random shuffling leaks future observations into training windows; rolling-origin tests true causal forecasting",
                "Rolling backtesting requires zero historical points",
                "It eliminates MAE/RMSE calculations",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Temporal cross-validation respects causality so future data never predicts the past.",
        },
    ],
    "react": [
        {
            "id": "react-q1",
            "prompt": "What is a common cause of stale closures inside `useEffect` or event callbacks?",
            "options": [
                "Using JSX fragments",
                "Omitting referenced state/props from dependency arrays",
                "Rendering Semantic HTML tags",
                "Passing `key` props in lists",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Missing dependencies cause callbacks to close over values from an earlier render.",
        },
        {
            "id": "react-q2",
            "prompt": "Why should array indices generally NOT be used as React `key` props on reorderable/filterable lists?",
            "options": [
                "Array indices cause TypeScript syntax errors",
                "Reordering causes React to mismatch component state across DOM nodes",
                "Keys are only valid on `<button>` elements",
                "React refuses to render arrays longer than 10 items",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Stable unique item IDs preserve per-item identity across insertions and sorting.",
        },
    ],
    "typescript": [
        {
            "id": "ts-q1",
            "prompt": "What differentiates `unknown` from `any` in strict TypeScript?",
            "options": [
                "They behave identically during property access",
                "`unknown` forces explicit type narrowing before operations, whereas `any` disables type checking",
                "`unknown` is stripped only in strict null mode",
                "`any` cannot be used in generics",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "`unknown` preserves type safety by requiring runtime type guards before consumption.",
        },
        {
            "id": "ts-q2",
            "prompt": "Why prefer discriminated union types for async request states (`idle | loading | error | ready`)?",
            "options": [
                "They double bundle size for optimization",
                "The compiler enforces exhaustive handling and prevents impossible boolean state combinations",
                "They automatically cache API responses",
                "They remove the need for JSON parsing",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Discriminated unions eliminate contradictory flags like `loading=true` and `error!=null`.",
        },
    ],
}


def _resolve_skill_meta(skill_id: str) -> Dict[str, Any]:
    norm = taxonomy_service.normalize_skill(skill_id)
    if norm:
        cid, display_name, _ = norm
        item = taxonomy_service.get_skill(cid) or {}
        return {
            "canonical_skill_id": cid,
            "skill_name": display_name,
            "category": item.get("category") or "General",
            "prerequisites": list(item.get("prerequisites") or []),
            "related": list(item.get("related") or []),
        }
    clean = skill_id.strip()
    return {
        "canonical_skill_id": clean.lower(),
        "skill_name": clean.title(),
        "category": "General",
        "prerequisites": [],
        "related": [],
    }


def _get_question_bank(meta: Dict[str, Any]) -> Dict[str, Any]:
    cid = meta["canonical_skill_id"].lower()
    name_key = meta["skill_name"].lower()
    bank = CURATED_QUESTION_BANKS.get(name_key) or CURATED_QUESTION_BANKS.get(cid)
    if bank:
        return {
            "questions": bank,
            "content_origin": "curated_rubric",
            "is_validated_exam": False,
            "validation_warning": (
                "Curated diagnostic check (curated_rubric). Not a proctored external certification; "
                "graded evidence is stored separately as assessment_evidence."
            ),
        }

    s_title = meta["skill_name"]
    prereqs = ", ".join(meta["prerequisites"][:2]) if meta["prerequisites"] else "core system fundamentals"
    related = ", ".join(meta["related"][:2]) if meta["related"] else "production observability"
    unvalidated_questions = [
        {
            "id": f"{cid}-unval-q1",
            "prompt": f"[Unvalidated Self-Check] Which workflow habit reduces production failure risk when applying {s_title}?",
            "options": [
                "Skipping automated tests and relying solely on manual ad-hoc checks",
                f"Combining {s_title} implementation with reproducible tests, error handling, and prerequisite checks ({prereqs})",
                "Hardcoding environment credentials inside source modules",
                "Bypassing schema validation for external inputs",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": f"Reproducible verification and explicit prerequisite mastery ({prereqs}) prevent silent failures.",
        },
        {
            "id": f"{cid}-unval-q2",
            "prompt": f"[Unvalidated Self-Check] When integrating {s_title} alongside {related}, what demonstrates verifiable engineering competence?",
            "options": [
                "Listing the tool name without runnable examples",
                "Delivering documented architecture decisions, edge-case coverage, and measurable validation checks",
                "Disabling logging to reduce storage",
                "Copying untrusted defaults without reviewing security impact",
            ],
            "correct_option": 1,
            "points": 10,
            "explanation": "Engineering competence is demonstrated through testable, documented deliverables rather than bare keywords.",
        },
    ]
    return {
        "questions": unvalidated_questions,
        "content_origin": "taxonomy_template_unvalidated",
        "is_validated_exam": False,
        "validation_warning": (
            f"Unvalidated rubric check for '{s_title}': no curated domain bank exists yet, so these "
            "questions are deterministically templated from taxonomy metadata for self-reflection only."
        ),
    }


async def start_or_fetch_assessment(
    db: AsyncSession,
    user: User,
    skill_id: str,
) -> Dict[str, Any]:
    """Return active assessment prompt for candidate WITHOUT exposing correct_option answer keys."""
    await ensure_tenant_rls(db, user.tenant_id)
    meta = _resolve_skill_meta(skill_id)
    bank_info = _get_question_bank(meta)
    questions = bank_info["questions"]

    # Reuse existing open in-progress attempt for same skill/user or create new one
    stmt = (
        select(SkillAssessmentAttempt)
        .where(
            SkillAssessmentAttempt.tenant_id == user.tenant_id,
            SkillAssessmentAttempt.user_id == user.id,
            SkillAssessmentAttempt.canonical_skill_id == meta["canonical_skill_id"],
            SkillAssessmentAttempt.status == "in_progress",
        )
        .order_by(SkillAssessmentAttempt.started_at.desc())
        .limit(1)
    )
    attempt = (await db.execute(stmt)).scalar_one_or_none()
    if attempt is None:
        attempt = SkillAssessmentAttempt(
            tenant_id=user.tenant_id,
            user_id=user.id,
            canonical_skill_id=meta["canonical_skill_id"],
            skill_name=meta["skill_name"],
            assessment_version="1.0",
            question_ids=[q["id"] for q in questions],
            submitted_answers={},
            rubric_breakdown=[],
            max_score=float(sum(q["points"] for q in questions)),
            status="in_progress",
            content_origin=bank_info["content_origin"],
            is_validated_exam=bank_info["is_validated_exam"],
        )
        db.add(attempt)
        await db.flush()
        await ensure_tenant_rls(db, user.tenant_id)
        await db.commit()

    sanitized_questions = [
        {
            "id": q["id"],
            "prompt": q["prompt"],
            "options": q["options"],
            "points": q["points"],
        }
        for q in questions
    ]

    return {
        "attempt_id": attempt.id,
        "skill_id": meta["canonical_skill_id"],
        "skill_name": meta["skill_name"],
        "category": meta["category"],
        "assessment_version": attempt.assessment_version,
        "content_origin": bank_info["content_origin"],
        "is_validated_exam": bank_info["is_validated_exam"],
        "validation_warning": bank_info["validation_warning"],
        "evidence_category": "assessment_evidence",
        "disclaimer": ASSESSMENT_DISCLAIMER,
        "max_score": attempt.max_score,
        "questions": sanitized_questions,
    }


async def submit_and_grade_assessment(
    db: AsyncSession,
    user: User,
    skill_id: str,
    answers: Dict[str, int],
    attempt_id: Optional[str] = None,
    practical_note: Optional[str] = None,
) -> Dict[str, Any]:
    """Deterministically grade submitted answers via ValidationAgent rubric and persist attempt."""
    await ensure_tenant_rls(db, user.tenant_id)
    meta = _resolve_skill_meta(skill_id)
    bank_info = _get_question_bank(meta)
    questions = bank_info["questions"]

    if not answers:
        raise HTTPException(status_code=422, detail="At least one question answer must be submitted.")

    attempt: Optional[SkillAssessmentAttempt] = None
    if attempt_id:
        attempt = (
            await db.execute(
                select(SkillAssessmentAttempt).where(
                    SkillAssessmentAttempt.id == attempt_id,
                    SkillAssessmentAttempt.tenant_id == user.tenant_id,
                    SkillAssessmentAttempt.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
    if attempt is None:
        attempt = (
            await db.execute(
                select(SkillAssessmentAttempt)
                .where(
                    SkillAssessmentAttempt.tenant_id == user.tenant_id,
                    SkillAssessmentAttempt.user_id == user.id,
                    SkillAssessmentAttempt.canonical_skill_id == meta["canonical_skill_id"],
                    SkillAssessmentAttempt.status == "in_progress",
                )
                .order_by(SkillAssessmentAttempt.started_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    if attempt is None:
        attempt = SkillAssessmentAttempt(
            tenant_id=user.tenant_id,
            user_id=user.id,
            canonical_skill_id=meta["canonical_skill_id"],
            skill_name=meta["skill_name"],
            assessment_version="1.0",
            question_ids=[q["id"] for q in questions],
            content_origin=bank_info["content_origin"],
            is_validated_exam=bank_info["is_validated_exam"],
        )
        db.add(attempt)

    earned = 0.0
    max_pts = 0.0
    rubric_breakdown: List[Dict[str, Any]] = []
    for q in questions:
        q_pts = float(q["points"])
        max_pts += q_pts
        chosen = answers.get(q["id"])
        is_correct = chosen is not None and int(chosen) == int(q["correct_option"])
        pts_awarded = q_pts if is_correct else 0.0
        earned += pts_awarded
        rubric_breakdown.append(
            {
                "question_id": q["id"],
                "prompt": q["prompt"],
                "selected_option": chosen,
                "correct_option": q["correct_option"],
                "is_correct": is_correct,
                "points_awarded": pts_awarded,
                "max_points": q_pts,
                "explanation": q["explanation"],
            }
        )

    pct = round((earned / max_pts) * 100.0, 1) if max_pts > 0 else 0.0
    attempt.submitted_answers = {**answers, **({"practical_note": practical_note} if practical_note else {})}
    attempt.rubric_breakdown = rubric_breakdown
    attempt.score = earned
    attempt.max_score = max_pts
    attempt.percentage = pct
    attempt.status = "submitted"
    attempt.submitted_at = datetime.now(timezone.utc)

    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="SKILL_ASSESSMENT_SUBMITTED",
            resource_type="skill_assessment_attempt",
            resource_id=attempt.id,
        )
    )
    await ensure_tenant_rls(db, user.tenant_id)
    from app.services.longitudinal_service import record_skill_history_event
    from app.services.notification_service import create_notification

    await record_skill_history_event(
        db,
        tenant_id=user.tenant_id,
        user_id=user.id,
        skill_name=meta["skill_name"],
        canonical_skill_id=meta["canonical_skill_id"],
        event_type="assessment_submitted",
        source_type="assessment",
        source_id=attempt.id,
        proficiency_value=pct,
        assessment_version=attempt.assessment_version,
        rubric_version=attempt.assessment_version,
        details={"score": earned, "max_score": max_pts, "is_validated_exam": attempt.is_validated_exam},
    )

    await create_notification(
        db,
        user_id=user.id,
        tenant_id=user.tenant_id,
        notification_type="assessment_completed",
        title="Diagnostic Skill Assessment Scored",
        message=f"Completed {meta['skill_name']} diagnostic rubric with {pct}% score.",
        resource_type="assessment",
        resource_id=attempt.id,
        dedup_key=f"assessment:{attempt.id}:submitted",
        metadata={"href": "/assessments", "score": pct},
    )
    await db.commit()

    feedback = (
        f"Scored {earned:.0f}/{max_pts:.0f} ({pct}%) on {meta['skill_name']} diagnostic rubric. "
        + (
            "Strong conceptual grasp across evaluated questions."
            if pct >= 80
            else "Review the missed rubric explanations and pair with hands-on project practice."
        )
    )

    return {
        "attempt_id": attempt.id,
        "skill_id": meta["canonical_skill_id"],
        "skill_name": meta["skill_name"],
        "score": pct,
        "measured_level": pct,
        "raw_points": earned,
        "max_points": max_pts,
        "percentage": pct,
        "status": "submitted",
        "content_origin": attempt.content_origin,
        "is_validated_exam": attempt.is_validated_exam,
        "evidence_category": "assessment_evidence",
        "disclaimer": ASSESSMENT_DISCLAIMER,
        "rubric_breakdown": rubric_breakdown,
        "feedback": feedback,
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
    }


async def list_assessment_attempts(
    db: AsyncSession,
    user: User,
    canonical_skill_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(SkillAssessmentAttempt)
        .where(
            SkillAssessmentAttempt.tenant_id == user.tenant_id,
            SkillAssessmentAttempt.user_id == user.id,
            SkillAssessmentAttempt.status == "submitted",
        )
        .order_by(SkillAssessmentAttempt.submitted_at.desc())
        .limit(50)
    )
    if canonical_skill_id:
        meta = _resolve_skill_meta(canonical_skill_id)
        stmt = stmt.where(SkillAssessmentAttempt.canonical_skill_id == meta["canonical_skill_id"])

    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "attempt_id": a.id,
            "skill_id": a.canonical_skill_id,
            "skill_name": a.skill_name,
            "percentage": a.percentage,
            "raw_points": a.score,
            "max_points": a.max_score,
            "content_origin": a.content_origin,
            "is_validated_exam": a.is_validated_exam,
            "evidence_category": "assessment_evidence",
            "rubric_breakdown": a.rubric_breakdown or [],
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        }
        for a in rows
    ]

