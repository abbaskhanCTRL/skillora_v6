"""Fetch live job ads (and salary histogram) from the Adzuna API into JSONL.

Setup: register at https://developer.adzuna.com -> get app_id / app_key, then
    export ADZUNA_APP_ID=... ADZUNA_APP_KEY=...
Check the portal for your free-tier rate limits (sources disagree on exact numbers); this script
sleeps between calls and stops on HTTP 429. Verify your country code (e.g. "in", "gb", "us") in the docs.
Output: data/raw/adzuna/<country>_<what>.jsonl  -> same CSV-like fields import_jobs.py understands
(use --as-csv to write postings.csv in the layout import_jobs.py reads).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time

import requests

from common import RAW

BASE = "https://api.adzuna.com/v1/api/jobs"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--country", required=True, help="Adzuna country code, e.g. in, gb, us")
    ap.add_argument("--what", required=True, help="keywords, e.g. 'python developer'")
    ap.add_argument("--pages", type=int, default=5)
    ap.add_argument("--per-page", type=int, default=50)
    ap.add_argument("--sleep", type=float, default=2.5)
    ap.add_argument("--as-csv", action="store_true")
    args = ap.parse_args()

    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        sys.exit("Set ADZUNA_APP_ID and ADZUNA_APP_KEY first.")

    out_dir = RAW / "adzuna"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.country}_{args.what.replace(' ', '_')}"
    rows = []
    for page in range(1, args.pages + 1):
        r = requests.get(
            f"{BASE}/{args.country}/search/{page}",
            params=dict(app_id=app_id, app_key=app_key, what=args.what,
                        results_per_page=args.per_page, **{"content-type": "application/json"}),
            timeout=30,
        )
        if r.status_code == 429:
            print("Rate limited (429). Stop and retry later."); break
        r.raise_for_status()
        results = r.json().get("results", [])
        if not results:
            break
        rows.extend(results)
        print(f"page {page}: +{len(results)} (total {len(rows)})")
        time.sleep(args.sleep)

    with open(out_dir / f"{stem}.jsonl", "w", encoding="utf-8") as f:
        for j in rows:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")

    if args.as_csv:
        with open(out_dir / "postings.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["job_id", "title", "company_name", "description", "location",
                        "min_salary", "max_salary", "currency", "pay_period", "listed_time"])
            for j in rows:
                w.writerow([j.get("id"), j.get("title"), (j.get("company") or {}).get("display_name"),
                            j.get("description"), (j.get("location") or {}).get("display_name"),
                            j.get("salary_min"), j.get("salary_max"), "", "yearly", j.get("created")])
        print(f"wrote {out_dir / 'postings.csv'}  (point import_jobs.py --dir {out_dir})")
    print("Note: Adzuna descriptions are often truncated snippets and salaries can be modelled, not stated.")


if __name__ == "__main__":
    main()
