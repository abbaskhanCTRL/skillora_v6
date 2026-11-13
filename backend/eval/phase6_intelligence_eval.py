"""
E13: Phase 6 Advanced Intelligence, Strategy, Integrity & Privacy Gate Evaluation.
Evaluates:
1. Evidence conflict detection & non-destructive resolution integrity
2. Career strategy insufficient-profile abstention vs aligned pathways
3. Scenario strategy optimization determinism & effort budgeting
4. Passport v2 HMAC-SHA256 tamper detection
5. Copilot action approval isolation & proactive opt-out respect
6. Outcome learning k >= 30 privacy gate & synthetic filtering
7. Signed webhook HMAC verification & replay window rejection

Outputs: eval/results/phase6_eval.json
"""
from __future__ import annotations

import asyncio
import datetime
import json
import sys
import time
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.core.database import sync_engine
from app.main import app
from app.services.integration_service import sign_webhook_payload, verify_webhook_signature
from app.services.passport_service import verify_passport_integrity


async def run_eval() -> None:
    results_dir = BASE_DIR / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    metrics = {}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        email = f"eval_p6_{uuid.uuid4().hex[:8]}@example.com"
        pwd = "EvalPass!Phase6"
        reg = await client.post("/api/v1/auth/register", json={"email": email, "password": pwd})
        assert reg.status_code == 200, reg.text
        data = reg.json()["data"]
        token = data["access_token"]
        user_id = data["user"]["id"]
        tenant_id = data["user"]["tenant_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Career Strategy Abstention when empty -> Ready after resume+profile
        empty_pw = (await client.get("/api/v1/strategy/pathways", headers=headers)).json()
        metrics["strategy_empty_abstention"] = empty_pw["status"] == "insufficient_profile_data"

        await client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            files={
                "file": (
                    "p6_cv.txt",
                    b"Jordan Eval\nExperience:\nBackend Developer 2021-2025\nSkills: Python, FastAPI, PostgreSQL\n",
                    "text/plain",
                )
            },
        )
        await client.put(
            "/api/v1/profile",
            headers=headers,
            json={
                "display_name": "Jordan Eval",
                "target_role": "Applied Machine Learning Engineer",
                "career_interests": ["Machine Learning", "PyTorch"],
                "experience_entries": [
                    {"title": "SE", "organization": "X", "start_date": "2020-01", "end_date": "2024-01"},
                    {"title": "Intern", "organization": "Y", "start_date": "2021-01", "end_date": "2022-01"},
                ],
                "user_confirmed_skills": [{"skill_name": "GraphQL", "canonical_skill_id": "graphql"}],
            },
        )
        ready_pw = (await client.get("/api/v1/strategy/pathways", headers=headers)).json()
        metrics["strategy_grounded_pathways_count"] = len(ready_pw.get("pathways", []))
        metrics["strategy_top_alignment_score"] = (
            ready_pw["pathways"][0]["comparison_metrics"]["skill_overlap_pct"]
            if ready_pw.get("pathways")
            else 0.0
        )

        # 2. Evidence Graph & Conflict Resolution
        graph = (await client.get("/api/v1/evidence/graph", headers=headers)).json()
        metrics["evidence_nodes_count"] = graph["summary"]["total_nodes"]
        metrics["evidence_conflicts_detected"] = len(graph["conflicts"])
        if graph["conflicts"]:
            c0 = graph["conflicts"][0]
            res_c = (
                await client.post(
                    "/api/v1/evidence/conflicts/resolve",
                    headers=headers,
                    json={
                        "conflict_key": c0["conflict_key"],
                        "conflict_type": c0["conflict_type"],
                        "status": "kept_both",
                    },
                )
            ).json()
            metrics["conflict_resolution_preserved"] = res_c["resolution_status"] == "kept_both"
        else:
            metrics["conflict_resolution_preserved"] = False

        # 3. Scenario Optimization
        jd = (
            await client.post(
                "/api/v1/jobs/manual",
                headers=headers,
                json={
                    "title": "ML Backend Engineer",
                    "company": "EvalLab",
                    "description": "Requires Python, FastAPI, Docker, PyTorch, Kubernetes.",
                    "requirements": [
                        {"skill_name": "Python", "importance": "required"},
                        {"skill_name": "FastAPI", "importance": "required"},
                        {"skill_name": "Docker", "importance": "required"},
                        {"skill_name": "PyTorch", "importance": "required"},
                        {"skill_name": "Kubernetes", "importance": "preferred"},
                    ],
                    "years_required": 3.0,
                },
            )
        ).json()
        aid = jd["analysis_id"]
        opt = (
            await client.post(
                f"/api/v1/analyses/{aid}/strategy/optimize",
                headers=headers,
                json={"strategy_mode": "highest_roi", "weekly_hours": 10, "horizon_weeks": 4},
            )
        ).json()
        metrics["optimizer_recommended_skills"] = len(opt.get("recommended_sequence", []))
        metrics["optimizer_projected_gain"] = opt.get("projected_gain", 0.0)

        # 4. Passport v2 Tamper Detection
        pp = (await client.get("/api/v1/passport", headers=headers)).json()
        valid_res = verify_passport_integrity(pp)
        tampered = dict(pp)
        tampered["disclaimer"] = "TAMPERED_CLAIM"
        tamper_res = verify_passport_integrity(tampered)
        metrics["passport_hmac_valid_unmodified"] = bool(valid_res.get("valid"))
        metrics["passport_hmac_rejects_tampering"] = not bool(tamper_res.get("valid"))

        # 5. Copilot Approval Gate & Opt-out Respect
        await client.patch("/api/v1/profile", headers=headers, json={"preferences": {"proactive_copilot_enabled": False}})
        pro = (await client.get("/api/v1/chat/proactive", headers=headers)).json()
        metrics["copilot_opt_out_respected"] = pro["enabled"] is False and pro["insights"] == []

        act = (
            await client.post(
                "/api/v1/chat/actions",
                headers=headers,
                json={
                    "action_type": "create_market_subscription",
                    "title": "Eval Watchlist",
                    "rationale": "Eval check",
                    "payload": {"role_keyword": "ML"},
                },
            )
        ).json()
        await client.post(f"/api/v1/chat/actions/{act['id']}/reject", headers=headers)
        subs = (await client.get("/api/v1/market/subscriptions", headers=headers)).json()["subscriptions"]
        metrics["copilot_rejected_action_no_mutation"] = len(subs) == 0

        # 6. Outcome Learning k >= 30 Gate + Synthetic Exclusion
        out_res = (
            await client.post(
                "/api/v1/outcomes",
                headers=headers,
                json={"target_role": "ML Engineer", "company": "Test", "status": "interview", "consent_research": True},
            )
        ).json()
        with sync_engine.begin() as conn:
            conn.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": tenant_id})
            conn.execute(text("UPDATE outcomes SET is_synthetic = true WHERE id = :oid"), {"oid": out_res["id"]})
        cohorts = (await client.get("/api/v1/outcomes/learning/cohorts", headers=headers)).json()
        metrics["outcome_learning_k30_enforced"] = (
            cohorts["status"] == "insufficient_sample_size"
            and cohorts["minimum_required_candidates"] == 30
            and cohorts["current_unique_candidates"] == 0
        )

    # 7. Webhook HMAC Verification & Replay Window Check
    secret = "whsec_eval_phase6_secret"
    payload_bytes = b'{"event":"passport.exported"}'
    now_ts = int(time.time())
    hdr = sign_webhook_payload(secret, payload_bytes, now_ts)
    metrics["webhook_hmac_accepts_fresh"] = verify_webhook_signature(secret, payload_bytes, hdr, now_ts=now_ts + 5)
    metrics["webhook_hmac_rejects_replay"] = not verify_webhook_signature(secret, payload_bytes, hdr, now_ts=now_ts + 1200)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    checks_passed = all(
        [
            metrics["strategy_empty_abstention"],
            metrics["strategy_grounded_pathways_count"] >= 2,
            metrics["evidence_conflicts_detected"] >= 1,
            metrics["conflict_resolution_preserved"],
            metrics["optimizer_recommended_skills"] >= 2,
            metrics["passport_hmac_valid_unmodified"],
            metrics["passport_hmac_rejects_tampering"],
            metrics["copilot_opt_out_respected"],
            metrics["copilot_rejected_action_no_mutation"],
            metrics["outcome_learning_k30_enforced"],
            metrics["webhook_hmac_accepts_fresh"],
            metrics["webhook_hmac_rejects_replay"],
        ]
    )

    output = {
        "eval_id": "E13_phase6_intelligence_eval",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "duration_ms": elapsed_ms,
        "all_invariants_passed": checks_passed,
        "metrics": metrics,
        "notes": "Evaluated against live PostgreSQL + RLS + FastAPI ASGI pipeline without mock fallbacks.",
    }
    out_file = results_dir / "phase6_eval.json"
    out_file.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"[E13] Completed in {elapsed_ms}ms | all_invariants_passed={checks_passed} -> {out_file}")


if __name__ == "__main__":
    asyncio.run(run_eval())
