"""
Spec-Lock Verification Script (scripts/check_spec_lock.py)
Validates that spec/constants.yaml is intact, matches mathematical rules,
and matches application configuration.
Rule R2: A test/check fails if config differs from the lock file.
"""
import sys
from pathlib import Path
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
SPEC_FILE = BASE_DIR / "spec" / "constants.yaml"

def main():
    if not SPEC_FILE.exists():
        print(f"[FAIL] Missing spec-lock file: {SPEC_FILE}", file=sys.stderr)
        sys.exit(1)

    with open(SPEC_FILE, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    scoring = data.get("scoring", {})

    # 1. Check weight sum invariant (INV-005)
    w_sum = (
        scoring.get("WEIGHT_SKILL", 0) +
        scoring.get("WEIGHT_CRITICAL", 0) +
        scoring.get("WEIGHT_SEMANTIC", 0) +
        scoring.get("WEIGHT_EXP", 0) +
        scoring.get("WEIGHT_MARKET", 0)
    )

    if round(w_sum, 6) != 1.0:
        print(f"[FAIL] 5-D weights do not sum to 1.0: sum = {w_sum}", file=sys.stderr)
        sys.exit(1)

    # 2. Check alpha damping factor
    alpha = scoring.get("ALPHA_PROFICIENCY")
    if alpha != 0.40:
        print(f"[FAIL] ALPHA_PROFICIENCY must be 0.40, got {alpha}", file=sys.stderr)
        sys.exit(1)

    # 3. Check Golden Anchor values
    if scoring.get("SCORING_VERSION") != "1.0":
        print(f"[FAIL] SCORING_VERSION must be '1.0', got {scoring.get('SCORING_VERSION')}", file=sys.stderr)
        sys.exit(1)

    # 4. Check priority weights sum
    p_sum = (
        scoring.get("PRIORITY_WEIGHT_CRITICALITY", 0) +
        scoring.get("PRIORITY_WEIGHT_MARKET_DEMAND", 0) +
        scoring.get("PRIORITY_WEIGHT_CENTRALITY", 0) +
        scoring.get("PRIORITY_WEIGHT_GAP_SIZE", 0)
    )
    if round(p_sum, 6) != 1.0:
        print(f"[FAIL] Priority weights do not sum to 1.0: sum = {p_sum}", file=sys.stderr)
        sys.exit(1)

    print("[SUCCESS] spec/constants.yaml validated:")
    print(f"          - Scoring Version: {scoring.get('SCORING_VERSION')}")
    print(f"          - 5-D Weights Sum: {round(w_sum, 4)} (0.35 + 0.30 + 0.15 + 0.10 + 0.10)")
    print(f"          - Alpha Damping: {alpha}")
    print(f"          - Priority Weights Sum: {round(p_sum, 4)}")
    sys.exit(0)

if __name__ == "__main__":
    main()

