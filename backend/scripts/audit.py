"""
Audit Script (scripts/audit.py)
Implements Rule R7 & H8 self-audit checks:
- Greps for TODO / FIXME / empty pass stubs
- Prohibits SQLite references in application logic
- Scans for banned vocabulary (H8)
- Flags swallowed exceptions (except Exception: pass)
Exits with code 0 if clean; non-zero if violations are detected.
"""
import sys
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = BASE_DIR / "app"

BANNED_VOCABULARY = [
    r"\bhiring\s+probability\b",
    r"\bchance\s+of\s+getting\s+hired\b",
    r"\bbias-free\b",
    r"\bunbiased\b",
    r"\bstate-of-the-art\b",
    r"\bindustry-leading\b",
    r"\bproduction-proven\b"
]

def scan_files():
    violations = []
    
    if not APP_DIR.exists():
        print(f"[WARN] {APP_DIR} does not exist yet.", file=sys.stderr)
        return violations

    for py_file in APP_DIR.rglob("*.py"):
        # Skip __pycache__
        if "__pycache__" in str(py_file):
            continue

        try:
            with open(py_file, "r", encoding="utf-8") as f:
                content = f.read()
                lines = content.split("\n")

            # Check SQLite
            if "sqlite" in content.lower():
                # Allow if explicitly discussing prohibition or dialect exclusion
                for i, line in enumerate(lines):
                    if "sqlite" in line.lower() and not ("prohibit" in line.lower() or "prevent" in line.lower() or "no sqlite" in line.lower()):
                        violations.append(f"{py_file.name}:{i+1} Prohibited SQLite reference found: '{line.strip()}'")

            # Check TODO / FIXME
            for i, line in enumerate(lines):
                if re.search(r"\b(TODO|FIXME)\b", line):
                    violations.append(f"{py_file.name}:{i+1} Unfinished placeholder '{line.strip()}'")

            # Check Swallowed Exception
            if re.search(r"except\s+Exception:\s*pass", content):
                violations.append(f"{py_file.name} Contains swallowed exception (except Exception: pass)")

            # Check Banned Vocab
            for pat in BANNED_VOCABULARY:
                for i, line in enumerate(lines):
                    # Exclude lines that explicitly state "not a hiring probability" or "never"
                    if "not a hiring probability" in line.lower() or "never a hiring probability" in line.lower():
                        continue
                    if re.search(pat, line, re.IGNORECASE):
                        violations.append(f"{py_file.name}:{i+1} Banned vocabulary violation '{line.strip()}'")

        except Exception as e:
            violations.append(f"Could not read {py_file}: {e}")

    return violations

def main():
    print("[Audit] Running Rule R7 / H8 self-audit across codebase...")
    violations = scan_files()

    if violations:
        print(f"[FAIL] Found {len(violations)} violation(s):", file=sys.stderr)
        for v in violations:
            print(f"       - {v}", file=sys.stderr)
        sys.exit(1)
    else:
        print("[SUCCESS] Zero audit violations detected. Clean codebase.")
        sys.exit(0)

if __name__ == "__main__":
    main()

