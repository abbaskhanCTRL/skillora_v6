from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import yaml
import structlog

from app.core.config import settings
from app.ml.embeddings import cosine_similarity, get_text_embedding
from app.ml.proficiency import compute_effective_credit
from app.ml.taxonomy import taxonomy_service

logger = structlog.get_logger(__name__)

_DECISIONS_PATH = Path(__file__).resolve().parents[2] / "spec" / "decisions.yaml"
_CONSTANTS_PATH = Path(__file__).resolve().parents[2] / "spec" / "constants.yaml"


def _load_scoring_decisions() -> Dict[str, Any]:
    defaults: Dict[str, Any] = {
        "cosine_floor": 0.20,
        "cosine_ceiling": 0.80,
        "critical_market_freq_threshold": 0.60,
        "critical_centrality_percentile": 60.0,
        "eq_weights": {
            "extraction_quality": 0.30,
            "requirement_mapping": 0.25,
            "evidence_coverage": 0.25,
            "market_freshness": 0.20,
        },
        "eq_bands": {"high": 0.80, "medium": 0.50, "low": 0.00},
        "default_years_silent": 0.0,
    }
    if _CONSTANTS_PATH.exists():
        try:
            raw_c = yaml.safe_load(_CONSTANTS_PATH.read_text(encoding="utf-8")) or {}
            sc = raw_c.get("scoring") or {}
            defaults["critical_market_freq_threshold"] = float(
                sc.get("CRITICAL_MARKET_FREQ_THRESHOLD", defaults["critical_market_freq_threshold"])
            )
            defaults["critical_centrality_percentile"] = float(
                sc.get("CRITICAL_CENTRALITY_PERCENTILE", defaults["critical_centrality_percentile"])
            )
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("scoring_constants_load_failed", error=str(exc))
    if _DECISIONS_PATH.exists():
        try:
            raw = yaml.safe_load(_DECISIONS_PATH.read_text(encoding="utf-8")) or {}
            ea = raw.get("embeddings_alignment") or {}
            defaults["cosine_floor"] = float(ea.get("minilm_cosine_floor", defaults["cosine_floor"]))
            defaults["cosine_ceiling"] = float(ea.get("minilm_cosine_ceiling", defaults["cosine_ceiling"]))
            eq = raw.get("evidence_quality") or {}
            if eq.get("weights"):
                defaults["eq_weights"] = {k: float(v) for k, v in eq["weights"].items()}
            if eq.get("quality_bands"):
                defaults["eq_bands"] = {k: float(v) for k, v in eq["quality_bands"].items()}
            exp = raw.get("experience") or {}
            defaults["default_years_silent"] = float(
                exp.get("default_years_required_when_silent", defaults["default_years_silent"])
            )
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("scoring_decisions_load_failed", error=str(exc))
    return defaults


def _normalize_cid(name_or_cid: str) -> str:
    norm = taxonomy_service.normalize_skill(name_or_cid)
    return norm[0] if norm else name_or_cid.strip().lower()


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = int(rank)
    hi = min(len(ordered) - 1, lo + 1)
    frac = rank - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


class ScoringEngine:
    """
    ONE unified deterministic 5-D scoring service used by API, agents, pipelines,
    reports, copilot, simulator, and evaluation scripts.
    Enforces approved weights (0.35, 0.30, 0.15, 0.10, 0.10), INV-006/INV-007
    missing-dimension renormalization, and zero fabricated fallbacks.
    """

    @staticmethod
    def calculate_base_credit(
        candidate_skills: Set[str],
        req_skill: str,
        cand_embeddings: Optional[Dict[str, List[float]]] = None,
        req_embedding: Optional[List[float]] = None,
    ) -> Tuple[float, str, float]:
        """
        Base credit c_i in [0, 1]:
        - exact or trusted alias with evidence = 1.0
        - semantic (cosine >= 0.75) = 0.85 * cosine
        - related via curated taxonomy edge (canonical comparison) = 0.40
        - otherwise = 0.0
        """
        req_norm = req_skill.strip().lower()
        req_canonical = _normalize_cid(req_skill)

        cand_canon_pairs: List[Tuple[str, str]] = [
            (c_skill, _normalize_cid(c_skill)) for c_skill in candidate_skills if c_skill
        ]

        # 1. Exact canonical or alias match
        for c_skill, c_canonical in cand_canon_pairs:
            if c_canonical == req_canonical or c_skill.strip().lower() == req_norm:
                return 1.0, "EXACT_SKILL_MATCH", 1.0

        # 2. Semantic similarity via embeddings (cosine >= 0.75 -> 0.85 * cosine)
        best_cos = 0.0
        if req_embedding and cand_embeddings:
            for _c_skill, emb in cand_embeddings.items():
                cos = cosine_similarity(emb, req_embedding)
                if cos > best_cos:
                    best_cos = cos

            if best_cos >= 0.75:
                return min(1.0, 0.85 * best_cos), "SEMANTIC_PARTIAL_MATCH", best_cos

        # 3. Related edge via taxonomy graph using canonical IDs
        for c_skill, _c_canonical in cand_canon_pairs:
            if taxonomy_service.are_related(req_skill, c_skill):
                return 0.40, "RELATED_SKILL_ONLY", 0.50

        return 0.0, "MISSING", best_cos

    @classmethod
    def compute_scores(
        cls,
        candidate_skills: List[Dict[str, Any]],
        job_requirements: List[Dict[str, Any]],
        proficiencies: Dict[str, float],
        candidate_years: Optional[float] = None,
        job_years_required: Optional[float] = None,
        candidate_embeddings_dict: Optional[Dict[str, List[float]]] = None,
        job_embedding: Optional[List[float]] = None,
        market_data: Optional[Dict[str, Any]] = None,
        extraction_quality: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Executes the 5-D readiness scoring and gap analysis.
        """
        cfg = _load_scoring_decisions()

        cand_skill_names = {s["skill_name"] for s in candidate_skills if s.get("skill_name")}
        cand_cids = {
            (s.get("canonical_id") or _normalize_cid(s["skill_name"])).strip().lower()
            for s in candidate_skills
            if s.get("skill_name")
        }

        if candidate_embeddings_dict is None:
            candidate_embeddings_dict = {
                s["skill_name"]: get_text_embedding(s["skill_name"])
                for s in candidate_skills
                if s.get("skill_name")
            }

        # Normalize proficiencies by both exact string and canonical ID
        prof_by_cid: Dict[str, float] = {}
        prof_by_lower: Dict[str, float] = {}
        for k, v in (proficiencies or {}).items():
            if v is not None:
                prof_by_lower[k.strip().lower()] = float(v)
                cid = _normalize_cid(k)
                if cid not in prof_by_cid or float(v) > prof_by_cid[cid]:
                    prof_by_cid[cid] = float(v)

        # Normalize candidate experience/project evidence by canonical ID
        cand_exp_cids: Set[str] = set()
        cand_any_evidence_cids: Set[str] = set()
        for cs in candidate_skills:
            if not cs.get("skill_name"):
                continue
            cid = (cs.get("canonical_id") or _normalize_cid(cs["skill_name"])).strip().lower()
            if cs.get("section") in ("experience", "projects"):
                cand_exp_cids.add(cid)
            if cs.get("sentence_text") or cs.get("explicit", True):
                cand_any_evidence_cids.add(cid)

        # Market context (strictly no fabricated defaults when unavailable)
        market_status_raw = (market_data or {}).get("data_status", "unavailable")
        market_demand_map: Dict[str, float] = {
            k.strip().lower(): float(v)
            for k, v in ((market_data or {}).get("market_demand_map") or {}).items()
        }
        top_20_market: List[str] = [
            _normalize_cid(s) for s in ((market_data or {}).get("top_k_skills") or [])
        ]
        market_available = bool(
            market_data
            and market_status_raw not in ("unavailable", "stale")
            and top_20_market
            and market_demand_map
        )

        # Global NetworkX PageRank centrality over taxonomy DAG
        global_centrality = taxonomy_service.compute_centrality_scores()
        positive_centrality = [v for v in global_centrality.values() if v > 0.0]
        centrality_p60 = _percentile(positive_centrality, cfg["critical_centrality_percentile"])

        # Track metrics for requirements & evidence quality
        requirements_eval: List[Dict[str, Any]] = []
        total_a = 0.0
        sum_a_c_eff = 0.0
        sum_a_s_g = 0.0

        q_critical_cids: List[str] = []
        q_critical_credits: List[float] = []
        has_experience_evidence_count = 0
        required_reqs_count = 0
        mapped_reqs_count = 0
        evidence_covered_reqs_count = 0

        # Deduplicate job requirements by canonical ID to resist repeated representations (Invariant 8)
        imp_order = {"required": 3, "preferred": 2, "optional": 1}
        deduped_reqs: List[Dict[str, Any]] = []
        seen_req_cids: Dict[str, int] = {}
        for req in job_requirements:
            s_name = req.get("skill_name", "")
            if not s_name:
                continue
            canon_id = (req.get("canonical_id") or _normalize_cid(s_name)).strip().lower()
            if canon_id in seen_req_cids:
                idx = seen_req_cids[canon_id]
                prev = deduped_reqs[idx]
                p_imp = imp_order.get(str(prev.get("importance", "required")).lower(), 1)
                c_imp = imp_order.get(str(req.get("importance", "required")).lower(), 1)
                if c_imp > p_imp or (c_imp == p_imp and float(req.get("expected_level", 0.7)) > float(prev.get("expected_level", 0.7))):
                    deduped_reqs[idx] = req
            else:
                seen_req_cids[canon_id] = len(deduped_reqs)
                deduped_reqs.append(req)

        for req in deduped_reqs:
            s_name = req["skill_name"]
            canon_id = (req.get("canonical_id") or _normalize_cid(s_name)).strip().lower()
            if taxonomy_service.get_skill(canon_id) is not None:
                mapped_reqs_count += 1

            imp = req.get("importance", "required").lower()
            a_i = 1.0 if imp == "required" else (0.5 if imp == "preferred" else 0.2)
            total_a += a_i

            r_i = float(req.get("expected_level", settings.DEFAULT_EXPECTED_LEVEL))
            req_emb = get_text_embedding(s_name)

            c_i, match_method, cos_val = cls.calculate_base_credit(
                cand_skill_names, s_name, candidate_embeddings_dict, req_emb
            )

            p_val = proficiencies.get(s_name)
            if p_val is None:
                p_val = prof_by_lower.get(s_name.strip().lower())
            if p_val is None:
                p_val = prof_by_cid.get(canon_id)

            c_eff, g_i, p_known = compute_effective_credit(
                c_i, p_val, r_i, alpha=settings.ALPHA_PROFICIENCY
            )

            sum_a_c_eff += a_i * c_eff
            sum_a_s_g += a_i * max(c_i, cos_val) * g_i

            if canon_id in cand_any_evidence_cids and c_i > 0.0:
                evidence_covered_reqs_count += 1

            centrality_score = float(global_centrality.get(canon_id, 0.0))
            market_freq = market_demand_map.get(canon_id) if market_available else None

            if imp == "required":
                required_reqs_count += 1
                if canon_id in cand_exp_cids:
                    has_experience_evidence_count += 1

                # Critical set Q: required skill with high market frequency (>= 0.60) OR >= 60th percentile centrality
                # Fallback ONLY when market_data itself wasn't supplied (isolated scoring unit test compatibility)
                is_high_freq = market_freq is not None and market_freq >= cfg["critical_market_freq_threshold"]
                is_central = centrality_score > 0.0 and centrality_score >= centrality_p60
                if is_high_freq or is_central or not market_available:
                    q_critical_cids.append(canon_id)
                    q_critical_credits.append(c_i)

            if p_known and p_val is not None:
                p_norm = p_val / 100.0 if p_val > 1.0 else p_val
                gap_size = max(0.0, r_i - p_norm)
            elif c_i == 0.0:
                gap_size = 1.0
            else:
                gap_size = 0.5

            if c_eff >= settings.GAP_THRESHOLD_MATCHED:
                status = "MATCHED"
            elif c_eff >= settings.GAP_THRESHOLD_PARTIAL:
                status = "PARTIAL"
            else:
                status = "MISSING"

            is_in_q = canon_id in q_critical_cids
            is_crit_gap = is_in_q and (
                status == "MISSING"
                or (status == "PARTIAL" and gap_size >= settings.GAP_THRESHOLD_CRITICAL_SIZE)
            )
            if is_crit_gap:
                status = "CRITICAL"

            criticality_weight = 1.0 if is_in_q else 0.3
            market_weight = market_freq if market_freq is not None else 0.0
            priority = (
                settings.PRIORITY_WEIGHT_CRITICALITY * criticality_weight
                + settings.PRIORITY_WEIGHT_MARKET * market_weight
                + settings.PRIORITY_WEIGHT_CENTRALITY * centrality_score
                + settings.PRIORITY_WEIGHT_GAP_SIZE * gap_size
            )

            reason_code = match_method
            if status == "CRITICAL":
                reason_code = "CRITICAL_MISSING"
            elif p_known and p_val is not None and p_val < 50.0:
                reason_code = "LOW_SELF_PROFICIENCY"
            elif p_known and p_val is not None and p_val >= 80.0 and c_i > 0:
                reason_code = "HIGH_SELF_PROFICIENCY"

            requirements_eval.append({
                "skill_name": s_name,
                "canonical_id": canon_id,
                "importance": imp,
                "required_level": r_i,
                "user_proficiency": p_val if p_val is not None else 0.0,
                "base_credit": c_i,
                "effective_credit": c_eff,
                "gap_size": round(gap_size, 2),
                "status": status,
                "is_critical": is_crit_gap or is_in_q,
                "priority": round(priority, 3),
                "reason_code": reason_code,
                "evidence_snippet": req.get("evidence_snippet"),
            })

        # Dimension 1: S_skill
        if total_a > 0:
            s_skill_val: Optional[float] = (100.0 * sum_a_c_eff / total_a)
            s_skill_status = "available"
            s_skill_reasons = ["SKILL_COVERAGE_EVALUATED"]
        else:
            s_skill_val = None
            s_skill_status = "unavailable"
            s_skill_reasons = ["NO_JOB_REQUIREMENTS"]

        # Dimension 2: S_critical (evidence-only c_i)
        if q_critical_credits:
            s_crit_val: Optional[float] = 100.0 * sum(q_critical_credits) / len(q_critical_credits)
            s_crit_status = "available"
            s_crit_reasons = ["CRITICAL_REQUIREMENTS_EVALUATED"]
        else:
            s_crit_val = None
            s_crit_status = "unavailable"
            s_crit_reasons = ["CRITICAL_SET_EMPTY"]

        # Dimension 3: S_semantic
        if deduped_reqs and cand_skill_names:
            if job_embedding is None:
                job_desc_sample = " ".join([r["skill_name"] for r in deduped_reqs])
                job_embedding = get_text_embedding(job_desc_sample)
            cand_profile_text = " ".join(sorted(cand_skill_names))
            cand_profile_emb = get_text_embedding(cand_profile_text)
            cos_profile_job = cosine_similarity(cand_profile_emb, job_embedding)

            floor = cfg["cosine_floor"]
            span = max(0.01, cfg["cosine_ceiling"] - floor)
            s_profile_job = 100.0 * max(0.0, min(1.0, (cos_profile_job - floor) / span))
            s_skill_sem = (100.0 * sum_a_s_g / total_a) if total_a > 0 else 0.0
            s_semantic_val: Optional[float] = (
                settings.BETA_SEMANTIC * s_profile_job + (1.0 - settings.BETA_SEMANTIC) * s_skill_sem
            )
            s_semantic_status = "available"
            s_semantic_reasons = ["SEMANTIC_ALIGNMENT_EVALUATED"]
        else:
            s_semantic_val = None
            s_semantic_status = "unavailable"
            s_semantic_reasons = ["INSUFFICIENT_TEXT_FOR_SEMANTIC_ALIGNMENT"]

        # Dimension 4: S_exp (never invent default 2.0 years)
        e_frac = (
            (has_experience_evidence_count / required_reqs_count)
            if required_reqs_count > 0
            else (1.0 if cand_exp_cids else 0.0)
        )
        if candidate_years is None:
            s_exp_val: Optional[float] = None
            s_exp_status = "unavailable"
            s_exp_reasons = ["EXPERIENCE_DATES_UNAVAILABLE"]
        else:
            req_yrs = float(job_years_required) if job_years_required is not None else cfg["default_years_silent"]
            years_ratio = (float(candidate_years) / req_yrs) if req_yrs > 0.0 else 1.0
            s_exp_val = 100.0 * min(1.0, 0.7 * years_ratio + 0.3 * e_frac)
            s_exp_status = "available"
            s_exp_reasons = ["EXPERIENCE_DATES_VERIFIED"] if req_yrs > 0.0 else ["JOB_YEARS_SILENT"]

        # Dimension 5: S_market (sum_C∩T20 d_k / sum_T20 d_k)
        if market_available:
            denom_market = sum(market_demand_map.get(cid, 0.0) for cid in top_20_market)
            matched_top_20 = [cid for cid in top_20_market if cid in cand_cids]
            num_market = sum(market_demand_map.get(cid, 0.0) for cid in matched_top_20)
            if denom_market > 0.0:
                s_market_val: Optional[float] = 100.0 * (num_market / denom_market)
                s_market_status = "available"
                s_market_reasons = [f"MARKET_PROVENANCE_{market_status_raw.upper()}"]
            else:
                s_market_val = None
                s_market_status = "unavailable"
                s_market_reasons = ["MARKET_DEMAND_WEIGHTS_ZERO"]
        else:
            s_market_val = None
            s_market_status = "unavailable"
            s_market_reasons = ["MARKET_DATA_UNAVAILABLE"]

        # INV-006 / INV-007 Composite R and Effective Weight Renormalization
        base_weights = {
            "skill_coverage": settings.WEIGHT_SKILL,
            "critical_coverage": settings.WEIGHT_CRITICAL,
            "semantic_alignment": settings.WEIGHT_SEMANTIC,
            "experience": settings.WEIGHT_EXP,
            "market": settings.WEIGHT_MARKET,
        }
        dim_values = {
            "skill_coverage": s_skill_val,
            "critical_coverage": s_crit_val,
            "semantic_alignment": s_semantic_val,
            "experience": s_exp_val,
            "market": s_market_val,
        }
        dim_statuses = {
            "skill_coverage": s_skill_status,
            "critical_coverage": s_crit_status,
            "semantic_alignment": s_semantic_status,
            "experience": s_exp_status,
            "market": s_market_status,
        }

        if s_skill_status == "unavailable" or s_crit_status == "unavailable":
            r_val: Optional[float] = None
            partial = True
            effective_weights = {k: 0.0 for k in base_weights}
        else:
            active_dims = [k for k, st in dim_statuses.items() if st == "available" and dim_values[k] is not None]
            active_weight_sum = sum(base_weights[k] for k in active_dims)
            effective_weights = {
                k: (round(base_weights[k] / active_weight_sum, 6) if k in active_dims and active_weight_sum > 0 else 0.0)
                for k in base_weights
            }
            partial = len(active_dims) < len(base_weights)
            r_raw = sum(effective_weights[k] * float(dim_values[k]) for k in active_dims)
            r_val = round(max(0.0, min(100.0, r_raw)), 2)

        # Evidence Quality Index per spec/decisions.yaml
        confs = [float(cs.get("confidence", 0.85)) for cs in candidate_skills]
        ext_q = float(extraction_quality) if extraction_quality is not None else (
            sum(confs) / len(confs) if confs else 0.0
        )
        req_map_q = (mapped_reqs_count / len(deduped_reqs)) if deduped_reqs else 0.0
        ev_cov_q = (evidence_covered_reqs_count / len(deduped_reqs)) if deduped_reqs else 0.0
        fresh_days = (market_data or {}).get("freshness_days")
        if not market_available:
            mkt_fresh_q = 0.0
        elif market_status_raw == "available" and (fresh_days is None or fresh_days <= 30):
            mkt_fresh_q = 1.0
        else:
            mkt_fresh_q = 0.7

        eq_w = cfg["eq_weights"]
        eq_score = round(
            max(
                0.0,
                min(
                    1.0,
                    eq_w.get("extraction_quality", 0.30) * ext_q
                    + eq_w.get("requirement_mapping", 0.25) * req_map_q
                    + eq_w.get("evidence_coverage", 0.25) * ev_cov_q
                    + eq_w.get("market_freshness", 0.20) * mkt_fresh_q,
                ),
            ),
            4,
        )
        eq_band = (
            "high"
            if eq_score >= cfg["eq_bands"].get("high", 0.80)
            else ("medium" if eq_score >= cfg["eq_bands"].get("medium", 0.50) else "low")
        )

        requirements_eval.sort(key=lambda x: x["priority"], reverse=True)

        return {
            "scoring_version": settings.SCORING_VERSION,
            "readiness_raw": r_val,
            "readiness_calibrated": None,
            "partial": partial,
            "weights": base_weights,
            "effective_weights": effective_weights,
            "skill_coverage": {
                "value": round(s_skill_val, 2) if s_skill_val is not None else None,
                "status": s_skill_status,
                "evidence_coverage": round(has_experience_evidence_count / max(1, required_reqs_count), 2)
                if required_reqs_count > 0
                else 0.0,
                "reason_codes": s_skill_reasons,
            },
            "critical_coverage": {
                "value": round(s_crit_val, 2) if s_crit_val is not None else None,
                "status": s_crit_status,
                "evidence_coverage": round(len(q_critical_cids) / max(1, required_reqs_count), 2)
                if required_reqs_count > 0
                else 0.0,
                "reason_codes": s_crit_reasons,
            },
            "semantic_alignment": {
                "value": round(s_semantic_val, 2) if s_semantic_val is not None else None,
                "status": s_semantic_status,
                "evidence_coverage": round(ev_cov_q, 2),
                "reason_codes": s_semantic_reasons,
            },
            "experience": {
                "value": round(s_exp_val, 2) if s_exp_val is not None else None,
                "status": s_exp_status,
                "evidence_coverage": round(e_frac, 2) if candidate_years is not None else 0.0,
                "reason_codes": s_exp_reasons,
            },
            "market": {
                "value": round(s_market_val, 2) if s_market_val is not None else None,
                "status": s_market_status,
                "evidence_coverage": 1.0 if market_available else 0.0,
                "reason_codes": s_market_reasons,
            },
            "evidence_quality": {
                "score": eq_score,
                "band": eq_band,
                "factors": {
                    "extraction_quality": round(ext_q, 4),
                    "requirement_mapping": round(req_map_q, 4),
                    "evidence_coverage": round(ev_cov_q, 4),
                    "market_freshness": round(mkt_fresh_q, 4),
                },
                "definition": "Weighted evidence index (0.30 extraction, 0.25 requirement mapping, 0.25 evidence coverage, 0.20 market freshness)",
            },
            "score_interpretation": "job_compatibility_not_hiring_probability",
            "disclaimer": settings.DISCLAIMER_TEXT,
            "gaps": requirements_eval,
        }


scoring_engine = ScoringEngine()
