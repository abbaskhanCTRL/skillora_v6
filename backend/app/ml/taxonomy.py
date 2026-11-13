import functools
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import structlog
import yaml
from sqlalchemy import delete, func, select

logger = structlog.get_logger(__name__)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session


class TaxonomyValidationError(ValueError):
    """Raised when the skill taxonomy fails structural or graph integrity validation."""


# Fallback curated seed ONLY used if skills.json is absent on disk.
SEED_SKILLS_DATA: List[Dict[str, Any]] = [
    {"name": "Python", "canonical_id": "python", "category": "Programming Languages", "aliases": ["python3", "py", "cpython"], "prerequisites": [], "related": ["Django", "FastAPI", "Pandas"]},
    {"name": "JavaScript", "canonical_id": "javascript", "category": "Programming Languages", "aliases": ["js", "es6", "ecmascript"], "prerequisites": [], "related": ["TypeScript", "Node.js", "React"]},
    {"name": "TypeScript", "canonical_id": "typescript", "category": "Programming Languages", "aliases": ["ts"], "prerequisites": ["JavaScript"], "related": ["JavaScript", "React", "Angular"]},
    {"name": "SQL", "canonical_id": "sql", "category": "Databases", "aliases": ["structured query language"], "prerequisites": [], "related": ["PostgreSQL", "MySQL"]},
    {"name": "PostgreSQL", "canonical_id": "postgresql", "category": "Databases", "aliases": ["postgres", "psql"], "prerequisites": ["SQL"], "related": ["SQL", "Redis"]},
    {"name": "FastAPI", "canonical_id": "fastapi", "category": "Web Frameworks", "aliases": ["fast api"], "prerequisites": ["Python"], "related": ["Python", "Docker"]},
    {"name": "Django", "canonical_id": "django", "category": "Web Frameworks", "aliases": ["django framework"], "prerequisites": ["Python"], "related": ["Python", "PostgreSQL"]},
    {"name": "Docker", "canonical_id": "docker", "category": "DevOps & Cloud", "aliases": ["containerization", "dockerfile", "docker-compose"], "prerequisites": ["Linux"], "related": ["Kubernetes", "Linux"]},
    {"name": "Kubernetes", "canonical_id": "kubernetes", "category": "DevOps & Cloud", "aliases": ["k8s", "k8s cluster"], "prerequisites": ["Docker"], "related": ["Docker"]},
    {"name": "AWS", "canonical_id": "aws", "category": "Cloud", "aliases": ["amazon web services"], "prerequisites": ["Linux"], "related": ["Docker", "Terraform"]},
    {"name": "Linux", "canonical_id": "linux", "category": "Operating Systems", "aliases": ["ubuntu", "linux shell"], "prerequisites": [], "related": ["Docker"]},
    {"name": "React", "canonical_id": "react", "category": "Web Frameworks", "aliases": ["reactjs", "react.js"], "prerequisites": ["JavaScript"], "related": ["TypeScript"]},
    {"name": "Git", "canonical_id": "git", "category": "Developer Tools", "aliases": ["git vcs"], "prerequisites": [], "related": ["CI/CD"]},
    {"name": "CI/CD", "canonical_id": "cicd", "category": "DevOps & Cloud", "aliases": ["continuous integration", "github actions", "gitlab ci"], "prerequisites": ["Git"], "related": ["Docker", "Git"]},
    {"name": "Redis", "canonical_id": "redis", "category": "Databases", "aliases": ["redis cache"], "prerequisites": [], "related": ["PostgreSQL"]},
    {"name": "Pandas", "canonical_id": "pandas", "category": "Data Engineering & Science", "aliases": ["pandas library"], "prerequisites": ["Python"], "related": ["Python"]},
    {"name": "Terraform", "canonical_id": "terraform", "category": "DevOps & Cloud", "aliases": ["iac", "infrastructure as code"], "prerequisites": [], "related": ["AWS", "Docker"]},
]


DEFAULT_TAXONOMY_PATH = Path(__file__).resolve().parents[2] / "data" / "taxonomy" / "skills.json"
DEFAULT_DECISIONS_PATH = Path(__file__).resolve().parents[2] / "spec" / "decisions.yaml"


def _load_decision_thresholds() -> Tuple[float, float, str]:
    fuzzy_cutoff = 85.0
    damping = 0.85
    edge_dir = "prereq_to_target"
    if DEFAULT_DECISIONS_PATH.exists():
        try:
            raw = yaml.safe_load(DEFAULT_DECISIONS_PATH.read_text(encoding="utf-8")) or {}
            fuzzy_cutoff = float((raw.get("normalizer") or {}).get("rapidfuzz_token_set_ratio_threshold", fuzzy_cutoff))
            cent = raw.get("centrality") or {}
            damping = float(cent.get("pagerank_damping", damping))
            edge_dir = str(cent.get("edge_direction", edge_dir))
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("taxonomy_spec_load_failed", error=str(exc))
    return fuzzy_cutoff, damping, edge_dir


def validate_taxonomy_skills(skills_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Validates structural & graph integrity of a taxonomy skill list:
    - Non-empty unique canonical_ids and unique case-insensitive canonical names
    - Deterministic conflict-free alias ownership
    - Valid prerequisite & related targets referencing canonical skills
    - Acyclic prerequisite DAG (no circular prerequisites)
    """
    if not skills_list:
        raise TaxonomyValidationError("Taxonomy contains zero skills.")

    seen_cids: Set[str] = set()
    by_name_lower: Dict[str, Dict[str, Any]] = {}
    alias_owners: Dict[str, str] = {}
    alias_collisions: Dict[str, List[str]] = {}

    for idx, item in enumerate(skills_list):
        name = str(item.get("name", "")).strip()
        cid = str(item.get("canonical_id", "")).strip().lower()
        if not name or not cid:
            raise TaxonomyValidationError(f"Skill at index {idx} is missing required 'name' or 'canonical_id'.")
        if cid in seen_cids:
            raise TaxonomyValidationError(f"Duplicate canonical_id '{cid}' found in taxonomy (skill '{name}').")
        if name.lower() in by_name_lower:
            raise TaxonomyValidationError(f"Duplicate skill name '{name}' found in taxonomy.")
        seen_cids.add(cid)
        by_name_lower[name.lower()] = item
        alias_owners[name.lower()] = cid

    for item in skills_list:
        cid = item["canonical_id"].strip().lower()
        for alias in item.get("aliases", []):
            a_norm = str(alias).strip().lower()
            if not a_norm or a_norm == item["name"].strip().lower():
                continue
            prev = alias_owners.get(a_norm)
            if prev is not None and prev != cid:
                alias_collisions.setdefault(a_norm, sorted({prev, cid}))
            else:
                alias_owners[a_norm] = cid

    if alias_collisions:
        sample = dict(list(alias_collisions.items())[:5])
        raise TaxonomyValidationError(f"Alias collisions detected across canonical skills: {sample}")

    missing_refs: List[Tuple[str, str, str]] = []
    adj: Dict[str, List[str]] = defaultdict(list)
    for item in skills_list:
        cname = item["name"].strip()
        for field in ("prerequisites", "related"):
            for target in item.get(field, []):
                t_norm = str(target).strip().lower()
                if t_norm not in by_name_lower:
                    missing_refs.append((cname, field, str(target)))
        for prereq in item.get("prerequisites", []):
            p_item = by_name_lower.get(str(prereq).strip().lower())
            if p_item:
                adj[p_item["canonical_id"].strip().lower()].append(item["canonical_id"].strip().lower())

    if missing_refs:
        raise TaxonomyValidationError(f"Unresolved skill references detected: {missing_refs[:5]}")

    # 3-color DFS cycle check on prerequisite graph
    color: Dict[str, int] = {}

    def _dfs(node: str, path: List[str]) -> None:
        color[node] = 1
        for nxt in adj.get(node, []):
            st = color.get(nxt, 0)
            if st == 1:
                cycle = path[path.index(nxt):] + [nxt] if nxt in path else path + [nxt]
                raise TaxonomyValidationError(f"Circular prerequisite cycle detected: {' -> '.join(cycle)}")
            if st == 0:
                _dfs(nxt, path + [nxt])
        color[node] = 2

    for cid in seen_cids:
        if color.get(cid, 0) == 0:
            _dfs(cid, [cid])

    return {
        "skill_count": len(skills_list),
        "unique_canonical_ids": len(seen_cids),
        "alias_count": len(alias_owners),
        "cycles_detected": 0,
        "unresolved_references": 0,
        "alias_collisions": 0,
    }


def load_taxonomy_records(taxonomy_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = taxonomy_path or DEFAULT_TAXONOMY_PATH
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        skills_list = raw.get("skills", [])
    else:
        skills_list = list(SEED_SKILLS_DATA)
    validate_taxonomy_skills(skills_list)
    return skills_list


@functools.lru_cache(maxsize=4096)
def compile_skill_pattern(term: str):
    """Compiles a cached boundary-safe regex pattern supporting symbol-containing skills (C++, C#, .NET) and standalone C/R."""
    t_clean = term.strip()
    if len(t_clean) <= 1 and t_clean.lower() in {"c", "r"}:
        return re.compile(rf"(?<![A-Za-z0-9_.]){re.escape(t_clean.upper())}(?![A-Za-z0-9_+.#-])")
    left = r"(?<![A-Za-z0-9_])" if t_clean.startswith(".") else r"(?<![A-Za-z0-9_.])"
    return re.compile(rf"{left}{re.escape(t_clean)}(?![A-Za-z0-9_+#])(?!\.[A-Za-z0-9_])", re.I)


class TaxonomyService:
    def __init__(self, taxonomy_path: Optional[Path] = None, validate: bool = True):
        self.fuzzy_cutoff, self.pagerank_damping, self.edge_direction = _load_decision_thresholds()
        self.skills: Dict[str, Dict[str, Any]] = {}
        self.alias_to_canonical: Dict[str, str] = {}
        self.canonical_names: Dict[str, str] = {}
        self.prereq_graph: Dict[str, List[str]] = {}
        self.related_graph: Dict[str, Set[str]] = defaultdict(set)
        self._global_centrality: Optional[Dict[str, float]] = None

        path = taxonomy_path or DEFAULT_TAXONOMY_PATH
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            skills_list = raw.get("skills", [])
        else:
            skills_list = list(SEED_SKILLS_DATA)

        if validate:
            self.validation_report = validate_taxonomy_skills(skills_list)
        else:
            self.validation_report = {"skill_count": len(skills_list)}

        # Pass 1: register canonical IDs and exact canonical names first (strict precedence)
        for item in skills_list:
            c_id = item["canonical_id"].strip().lower()
            name = item["name"].strip()
            entry = {
                "name": name,
                "canonical_id": c_id,
                "category": item.get("category", "General"),
                "aliases": list(item.get("aliases", [])),
                "prerequisites": list(item.get("prerequisites", [])),
                "related": list(item.get("related", [])),
                "esco_uri": item.get("esco_uri"),
                "onet_code": item.get("onet_code"),
                "hot_technology": bool(item.get("hot_technology", False)),
                "sources": list(item.get("sources", [])),
                "description": item.get("description"),
            }
            self.skills[c_id] = entry
            self.canonical_names[name.lower()] = c_id
            self.alias_to_canonical[name.lower()] = c_id
            self.alias_to_canonical[c_id] = c_id

        # Pass 2: register aliases without overwriting any canonical name/ID
        for c_id, entry in self.skills.items():
            for alias in entry.get("aliases", []):
                a_clean = str(alias).strip().lower()
                if a_clean and a_clean not in self.canonical_names and a_clean not in self.skills:
                    self.alias_to_canonical.setdefault(a_clean, c_id)
            self.prereq_graph[entry["name"]] = entry["prerequisites"]
            for rel_name in entry.get("related", []):
                rel_res = self.canonical_names.get(rel_name.strip().lower())
                if rel_res:
                    self.related_graph[c_id].add(rel_res)
                    self.related_graph[rel_res].add(c_id)

    def normalize_skill(self, raw_term: str) -> Optional[Tuple[str, str, str]]:
        """
        Normalizes a raw skill string to canonical form using strict precedence:
        1. Exact canonical name or canonical_id match
        2. Exact unambiguous alias match
        3. RapidFuzz token_set_ratio >= configured cutoff (spec/decisions.yaml: 85.0)
        Returns: (canonical_id, canonical_name, method) or None
        """
        if not raw_term:
            return None
        cleaned = " ".join(raw_term.strip().lower().split())
        if not cleaned:
            return None

        # 1a. Exact canonical name match
        if cleaned in self.canonical_names:
            c_id = self.canonical_names[cleaned]
            return c_id, self.skills[c_id]["name"], "exact"

        # 1b. Exact canonical_id match
        if cleaned in self.skills:
            return cleaned, self.skills[cleaned]["name"], "exact"

        # 2. Exact alias match
        if cleaned in self.alias_to_canonical:
            c_id = self.alias_to_canonical[cleaned]
            return c_id, self.skills[c_id]["name"], "alias"

        # 3. Fuzzy match with RapidFuzz
        try:
            from rapidfuzz import fuzz, process
            choices = list(self.alias_to_canonical.keys())
            match = process.extractOne(cleaned, choices, scorer=fuzz.token_set_ratio, score_cutoff=self.fuzzy_cutoff)
            if match:
                matched_alias, _score, _ = match
                c_id = self.alias_to_canonical[matched_alias]
                return c_id, self.skills[c_id]["name"], "fuzzy"
        except Exception:
            return None

        return None

    def get_skill(self, identifier: str) -> Optional[Dict[str, Any]]:
        if not identifier:
            return None
        key = identifier.strip().lower()
        if key in self.skills:
            return self.skills[key]
        if key in self.canonical_names:
            return self.skills[self.canonical_names[key]]
        norm = self.normalize_skill(identifier)
        if norm:
            return self.skills.get(norm[0])
        return None

    def get_skill_by_canonical_id(self, canonical_id: str) -> Optional[Dict[str, Any]]:
        """Convenience lookup by canonical skill ID."""
        return self.get_skill(canonical_id)

    def get_skill_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Convenience lookup by skill name or alias."""
        return self.get_skill(name)

    def get_all_canonical_ids(self) -> List[str]:
        """Convenience method returning all canonical skill IDs in taxonomy."""
        return list(self.skills.keys())

    def get_prerequisites(self, skill_name: str) -> List[str]:
        item = self.get_skill(skill_name)
        return list(item.get("prerequisites", [])) if item else []

    def get_related(self, skill_name: str) -> List[str]:
        item = self.get_skill(skill_name)
        return list(item.get("related", [])) if item else []

    def are_related(self, skill_a: str, skill_b: str) -> bool:
        norm_a = self.normalize_skill(skill_a)
        norm_b = self.normalize_skill(skill_b)
        if not norm_a or not norm_b:
            return False
        cid_a, cid_b = norm_a[0], norm_b[0]
        return cid_b in self.related_graph.get(cid_a, set())

    def compute_centrality_scores(self, skill_names: Optional[List[str]] = None) -> Dict[str, float]:
        """
        Computes NetworkX PageRank centrality (spec/decisions.yaml: pagerank_damping=0.85,
        edge_direction='prereq_to_target') normalized to [0, 1] over canonical_ids.
        Used for critical set Q and gap priority ranking (NOT as a 6th readiness dimension).
        """
        import networkx as nx

        if self._global_centrality is None:
            graph = nx.DiGraph()
            for c_id in self.skills:
                graph.add_node(c_id)
            for c_id, item in self.skills.items():
                for prereq_name in item.get("prerequisites", []):
                    p_cid = self.canonical_names.get(prereq_name.strip().lower())
                    if p_cid:
                        if self.edge_direction == "prereq_to_target":
                            graph.add_edge(p_cid, c_id)
                        else:
                            graph.add_edge(c_id, p_cid)
            if graph.number_of_nodes() == 0:
                self._global_centrality = {}
            else:
                raw_pr = nx.pagerank(graph, alpha=self.pagerank_damping)
                max_pr = max(raw_pr.values()) if raw_pr else 1.0
                min_pr = min(raw_pr.values()) if raw_pr else 0.0
                span = (max_pr - min_pr) if max_pr > min_pr else 1.0
                self._global_centrality = {
                    k: round((v - min_pr) / span, 4) for k, v in raw_pr.items()
                }

        if not skill_names:
            return dict(self._global_centrality)

        result: Dict[str, float] = {}
        for s in skill_names:
            norm = self.normalize_skill(s)
            cid = norm[0] if norm else s.strip().lower()
            result[cid] = self._global_centrality.get(cid, 0.0)
        return result

    def extract_job_requirements(self, jd_text: str) -> List[Dict[str, Any]]:
        """
        Shared deterministic extractor for job descriptions using boundary-safe regex
        over canonical skill names and aliases. Does NOT invent fallback skills when none appear.
        """
        import re
        if not jd_text or not jd_text.strip():
            return []

        found: Dict[str, Dict[str, Any]] = {}
        jd_lower = jd_text.lower()
        for c_id, item in self.skills.items():
            name = item["name"]
            terms = [name] + [a for a in item.get("aliases", []) if a]
            matched_term = None
            matched_span: Optional[Tuple[int, int]] = None
            for term in terms:
                t_clean = term.strip()
                if not t_clean or t_clean.lower() not in jd_lower:
                    continue
                pat = compile_skill_pattern(t_clean)
                m = pat.search(jd_text)
                if m:
                    matched_term = t_clean
                    matched_span = (m.start(), m.end())
                    break
            if not matched_span or not matched_term:
                continue

            # Extract containing sentence/line for local preferred vs required context
            line_start = max(0, jd_text.rfind("\n", 0, matched_span[0]) + 1)
            line_end = jd_text.find("\n", matched_span[1])
            if line_end == -1:
                line_end = len(jd_text)
            line_text = jd_text[line_start:line_end].strip()

            # Check line and preceding section heading ("Preferred Qualifications:", etc.)
            context_window = jd_text[max(0, line_start - 160):line_end]
            is_pref = bool(
                re.search(
                    rf"\b(preferred|plus|nice to have|optional|bonus)\b.*?(?<![A-Za-z0-9_]){re.escape(matched_term)}(?![A-Za-z0-9_])",
                    context_window,
                    re.I | re.S,
                )
            )
            found[c_id] = {
                "skill_name": name,
                "canonical_id": c_id,
                "importance": "preferred" if is_pref else "required",
                "expected_level": 0.70,
                "evidence_snippet": line_text[:240] or f"Mentioned in job description: {name}",
            }

        return list(found.values())

    def get_all_skills(self) -> List[Dict[str, Any]]:
        return list(self.skills.values())

    def extract_structured_jd_details(
        self, jd_text: str, title: Optional[str] = None
    ) -> Dict[str, Any]:
        """Extract canonical requirements plus responsibilities, tools, certs, education, and confidence."""
        import re

        requirements = self.extract_job_requirements(jd_text)
        required_skills = [r for r in requirements if r["importance"] != "preferred"]
        preferred_skills = [r for r in requirements if r["importance"] == "preferred"]

        tool_cats = {"tools", "devops", "cloud", "databases", "infrastructure", "ci/cd", "containers"}
        tools_technologies: List[str] = []
        for req in requirements:
            sk = self.skills.get(req["canonical_id"])
            cat = str((sk or {}).get("category") or "").lower()
            if any(tc in cat for tc in tool_cats):
                tools_technologies.append(req["skill_name"])

        lines = [ln.strip() for ln in (jd_text or "").splitlines() if ln.strip()]
        responsibilities: List[str] = []
        education_reqs: List[str] = []
        certification_reqs: List[str] = []
        in_resp_section = False
        for ln in lines:
            lower = ln.lower()
            if re.match(r"^(responsibilities|what you(?:'| a)?ll do|key duties|role overview|duties)\b", lower):
                in_resp_section = True
                continue
            if re.match(r"^(requirements|qualifications|skills|preferred|benefits|about us)\b", lower):
                in_resp_section = False
            cleaned = re.sub(r"^[-*•\u2022\d.)\s]+", "", ln).strip()
            if (in_resp_section or ln.startswith(("-", "*", "•"))) and 15 <= len(cleaned) <= 220:
                if len(responsibilities) < 8 and cleaned not in responsibilities:
                    responsibilities.append(cleaned)
            if re.search(r"\b(bachelor|master|phd|b\.s\.|m\.s\.|degree in|computer science|engineering degree)\b", lower):
                if cleaned not in education_reqs and len(education_reqs) < 4:
                    education_reqs.append(cleaned[:180])
            if re.search(r"\b(certified|certification|cka|ckad|pmp|cissp|security\+|aws solutions architect|azure administrator|google cloud)\b", lower):
                if cleaned not in certification_reqs and len(certification_reqs) < 4:
                    certification_reqs.append(cleaned[:180])

        years_required: Optional[float] = None
        ym = re.search(
            r"\b(\d{1,2})(?:\s*[-–to]+\s*\d{1,2})?\+?\s*years?(?:\s+of)?\s+(?:experience|work|background|in\s+[a-z])",
            jd_text or "",
            re.I,
        )
        if ym:
            try:
                years_required = float(ym.group(1))
            except ValueError:
                years_required = None

        combined_title = f"{title or ''} {jd_text or ''}".lower()
        seniority: Optional[str] = None
        for lvl, pat in [
            ("principal", r"\b(principal|distinguished|fellow)\b"),
            ("staff", r"\bstaff\b"),
            ("lead", r"\b(lead|architect|tech lead)\b"),
            ("senior", r"\b(senior|sr\.?|iii)\b"),
            ("mid", r"\b(mid-level|intermediate|ii)\b"),
            ("junior", r"\b(junior|jr\.?|entry[- ]level|associate|new grad)\b"),
        ]:
            if re.search(pat, combined_title):
                seniority = lvl
                break

        warnings: List[str] = []
        text_len = len((jd_text or "").strip())
        if text_len < 120:
            warnings.append("Job description is brief; extracted signals may be incomplete.")
        if not requirements:
            warnings.append("No canonical taxonomy skills were explicitly recognized in the pasted text.")
        if years_required is None:
            warnings.append("Minimum experience years were not explicitly stated; experience fit may be marked unavailable.")

        if requirements and text_len >= 160 and len(requirements) >= 3:
            confidence = "high"
        elif requirements:
            confidence = "medium"
        else:
            confidence = "low"

        return {
            "requirements": requirements,
            "required_skills": required_skills,
            "preferred_skills": preferred_skills,
            "tools_technologies": tools_technologies,
            "responsibilities": responsibilities,
            "education_requirements": education_reqs,
            "certification_requirements": certification_reqs,
            "years_required": years_required,
            "seniority": seniority,
            "extraction_confidence": confidence,
            "confidence_warning": " ".join(warnings) if warnings else None,
        }


def _build_skill_row_payload(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": item["name"].strip(),
        "canonical_id": item["canonical_id"].strip().lower(),
        "category": item.get("category") or "General",
        "aliases": list(item.get("aliases", [])),
        "prerequisites": list(item.get("prerequisites", [])),
        "related": list(item.get("related", [])),
        "external_ids": {
            k: v
            for k, v in {
                "esco_uri": item.get("esco_uri"),
                "onet_code": item.get("onet_code"),
                "hot_technology": bool(item.get("hot_technology", False)),
                "sources": list(item.get("sources", [])),
            }.items()
            if v is not None
        },
        "description": item.get("description"),
    }


def seed_taxonomy_sync(
    db: Session,
    *,
    taxonomy_path: Optional[Path] = None,
    prune: bool = True,
) -> Dict[str, Any]:
    """Idempotently seeds validated skills.json entries into the PostgreSQL skills table."""
    from app.models.models import Skill

    skills_list = load_taxonomy_records(taxonomy_path)
    expected_cids = {s["canonical_id"].strip().lower() for s in skills_list}

    existing_rows = db.execute(select(Skill)).scalars().all()
    by_cid = {r.canonical_id.strip().lower(): r for r in existing_rows}
    by_name = {r.name.strip().lower(): r for r in existing_rows}

    added = 0
    updated = 0
    pruned = 0

    if prune:
        for row in existing_rows:
            if row.canonical_id.strip().lower() not in expected_cids:
                db.delete(row)
                pruned += 1
        if pruned:
            db.flush()

    for raw_item in skills_list:
        payload = _build_skill_row_payload(raw_item)
        cid = payload["canonical_id"]
        n_lower = payload["name"].lower()
        row = by_cid.get(cid) or by_name.get(n_lower)
        if row is None:
            db.add(Skill(**payload))
            added += 1
        else:
            changed = False
            for col, val in payload.items():
                if getattr(row, col) != val:
                    setattr(row, col, val)
                    changed = True
            if changed:
                updated += 1

    db.commit()
    db_count = int(db.execute(select(func.count()).select_from(Skill)).scalar() or 0)
    return {
        "json_count": len(skills_list),
        "db_count": db_count,
        "matches": db_count == len(skills_list),
        "added": added,
        "updated": updated,
        "pruned": pruned,
    }


async def seed_taxonomy_async(
    db: AsyncSession,
    *,
    taxonomy_path: Optional[Path] = None,
    prune: bool = True,
) -> Dict[str, Any]:
    """Async idempotent seeder for validated skills.json into PostgreSQL skills table."""
    from app.models.models import Skill

    skills_list = load_taxonomy_records(taxonomy_path)
    expected_cids = {s["canonical_id"].strip().lower() for s in skills_list}

    existing_rows = (await db.execute(select(Skill))).scalars().all()
    by_cid = {r.canonical_id.strip().lower(): r for r in existing_rows}
    by_name = {r.name.strip().lower(): r for r in existing_rows}

    added = 0
    updated = 0
    pruned = 0

    if prune:
        for row in existing_rows:
            if row.canonical_id.strip().lower() not in expected_cids:
                await db.delete(row)
                pruned += 1
        if pruned:
            await db.flush()

    for raw_item in skills_list:
        payload = _build_skill_row_payload(raw_item)
        cid = payload["canonical_id"]
        n_lower = payload["name"].lower()
        row = by_cid.get(cid) or by_name.get(n_lower)
        if row is None:
            db.add(Skill(**payload))
            added += 1
        else:
            changed = False
            for col, val in payload.items():
                if getattr(row, col) != val:
                    setattr(row, col, val)
                    changed = True
            if changed:
                updated += 1

    await db.commit()
    db_count = int((await db.execute(select(func.count()).select_from(Skill))).scalar() or 0)
    return {
        "json_count": len(skills_list),
        "db_count": db_count,
        "matches": db_count == len(skills_list),
        "added": added,
        "updated": updated,
        "pruned": pruned,
    }


def verify_taxonomy_sync(
    db: Session,
    *,
    taxonomy_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verifies DB Skill rows match validated skills.json counts & canonical IDs."""
    from app.models.models import Skill

    skills_list = load_taxonomy_records(taxonomy_path)
    report = validate_taxonomy_skills(skills_list)
    db_cids = set(db.execute(select(Skill.canonical_id)).scalars().all())
    json_cids = {s["canonical_id"].strip().lower() for s in skills_list}
    return {
        **report,
        "json_count": len(skills_list),
        "db_count": len(db_cids),
        "missing_in_db": sorted(json_cids - db_cids),
        "extra_in_db": sorted(db_cids - json_cids),
        "verified": db_cids == json_cids and len(db_cids) == len(skills_list),
    }


async def verify_taxonomy_async(
    db: AsyncSession,
    *,
    taxonomy_path: Optional[Path] = None,
) -> Dict[str, Any]:
    from app.models.models import Skill

    skills_list = load_taxonomy_records(taxonomy_path)
    report = validate_taxonomy_skills(skills_list)
    db_cids = set((await db.execute(select(Skill.canonical_id))).scalars().all())
    json_cids = {s["canonical_id"].strip().lower() for s in skills_list}
    return {
        **report,
        "json_count": len(skills_list),
        "db_count": len(db_cids),
        "missing_in_db": sorted(json_cids - db_cids),
        "extra_in_db": sorted(db_cids - json_cids),
        "verified": db_cids == json_cids and len(db_cids) == len(skills_list),
    }


taxonomy_service = TaxonomyService()
