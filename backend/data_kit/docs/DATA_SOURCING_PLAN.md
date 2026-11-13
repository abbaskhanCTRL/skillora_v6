# Skillora Data Sourcing Plan

Goal: replace the hand-typed demo data (2 jobs, 1 resume, 16 skills, empty market table) with real, licensed,
documented data, and create the human-labelled set needed to measure whether the scorer is any good.

**Status of this kit:** scripts were run only on tiny fake files that mimic the formats, inside a sandbox.
They were NOT run on the real downloads (no access to those sites). Column names come from the dataset docs
and my knowledge of the files. Open each real file, compare headers, and fix `pick(...)` names if they differ.
Dataset terms and licences change: re-check each source page before you rely on it.

## 1. Sources (what I checked, what I could not)

| Need | Source | What it gives | Licence / terms | Notes |
|---|---|---|---|---|
| Skill taxonomy | **ESCO v1.2.1** (esco.ec.europa.eu, Download section) | ~13.9k skills/knowledge items (v1.2), preferred + alternative labels, skill-skill relations. CSV, JSON-LD, ODS, RDF, TTL, XML | Free to use with attribution. **I did not read the licence text; check it on the download page.** | Pick language English, CSV. Files used: `skills_en.csv`, `skillSkillRelations_en.csv` |
| Tech skills + "hot" flag | **O*NET Database** (onetcenter.org/database.html), current release seen: 31.0 | Technology/software skill examples per occupation, with hot / in-demand flags | **CC BY 4.0** (confirmed on the site). Credit O*NET and the U.S. Dept. of Labor | File is `Technology Skills` in older releases. Release 30.3 pages list **Software Skills**. Script accepts either name; check the header |
| Job postings + market trend | **Kaggle "LinkedIn Job Postings (2023-2024)"** (arshkon), 124k+ postings, plus skills/industries side files | Title, description, salary, location, listed time, skills | **Scraped from LinkedIn. No clear licence in what I saw. LinkedIn terms may forbid scraping/reuse.** | Private study only. Never ship the raw file or a DB containing it. Another Kaggle copy states ODbL, but scraped-data risk remains |
| Live postings (legal API) | **Adzuna API** (developer.adzuna.com) | Search, salary histogram, salary history, top employers, categories, many countries | Free key; read their terms. Sources disagree on free limits (about 1,000 calls/month vs 250/day), **check the portal** | Descriptions are often truncated, salaries can be modelled. Confirm the India code (`in`) in their docs |
| Resumes (tech-light) | **Kaggle "Resume Dataset"** (snehaanbhawal), ~2,484 resumes, 24 categories, scraped from livecareer.com | Resume text + category | **Licence not clearly stated.** Scraped | Evaluation only, local only |
| Resumes (annotated, open) | **CareerCorpus** (Mendeley Data, DOI 10.17632/wzzwn37gmd.1), 302 annotated resumes | Dual expert annotations | **CC BY 4.0** | Categories are Teacher, Finance, Apparel, Accountant, Banking, Research Assistant: **no tech roles**, so poor for a tech scorer. Good for extraction tests |
| Resumes (mixed real+synthetic) | **datasetmaster/resumes** on Hugging Face | JSON resumes, real + Faker-generated | MIT per the dataset card (I saw it on a mirror). Verify on the original page | Check how much is synthetic before trusting accuracy numbers |
| Fairness testing | **PopResume** on Hugging Face (gated) | 60,884 synthetic resumes, 5 occupations, no skills section | Gated terms, accept them to access | For bias tests only, not for skill scoring |
| **Best real resumes** | **Your own** | Resumes from people you coach | **Written consent**, anonymise names/contacts, allow withdrawal | Highest value for an India-focused tech product. Never commit these to Git |

Why no "one big clean dataset": no public dataset gives matched resume + job + human fit label. You must make
that label set yourself (section 4). That is the real bottleneck for a 10/10 score.

## 2. Pipeline

```
ESCO csv + O*NET txt ──► build_taxonomy.py ──► backend/data/taxonomy/skills.json   (replaces SEED_TAXONOMY)
LinkedIn csv / Adzuna ──► import_jobs.py   ──► jobs, job_requirements, market_trends tables
Resume.csv            ──► prepare_resumes.py ─► data/processed/resumes.jsonl (redacted)
resumes + jobs        ──► make_labeling_sheet.py ─► labeling_sheet.csv ─► 2 humans label ─► eval_scorer.py
```

Run from the repo root (`skillora_final/`). Copy `scripts/` and `data/` from this kit into it.

```bash
pip install requests rapidfuzz sqlalchemy pydantic-settings    # plus backend deps

# 1. taxonomy
python scripts/data/build_taxonomy.py
#    read the printed alias_collisions count, then inspect "alias_collisions" in skills.json

# 2. jobs + market (pick one or both)
python scripts/data/import_jobs.py --dry-run --limit 5000      # check counts first
python scripts/data/import_jobs.py --limit 5000 --keyword engineer
export ADZUNA_APP_ID=... ADZUNA_APP_KEY=...
python scripts/data/fetch_adzuna.py --country in --what "python developer" --pages 5 --as-csv
python scripts/data/import_jobs.py --dir data/raw/adzuna

# 3. resumes
python scripts/data/prepare_resumes.py --n 300

# 4. labelling set
python scripts/data/make_labeling_sheet.py --jobs-csv <export of jobs: job_id,title,description> --pairs 80
#    give the sheet to 2 raters; save as data/processed/labeling_sheet_labelled.csv
python scripts/data/eval_scorer.py --min-rho 0.6
```

`import_jobs.py` wipes and reloads rows where `source='market_feed'` (and the matching requirements and
non-forecast market trends). It never touches tenant-private jobs. Use `--dry-run` first.

## 3. Known weaknesses (read these before trusting the numbers)

1. **Requirement importance is crude.** Every skill detected in a posting is stored as `required`
   with `assumed_level=True` and level 0.70. Real postings separate must-have from nice-to-have. Next step:
   split text by "Requirements" vs "Preferred/Nice to have" headings, or use an LLM with a JSON schema.
2. **Skill detection is text matching, not understanding.** It skips aliases shorter than 3 characters
   (so "py", "ts", "c" are never matched) and can still false-match words like "Go" or "R" if they are
   in your taxonomy as 3+ char terms elsewhere. Review `alias_collisions` and the top 100 detected skills by hand.
3. **ESCO is not a tech list.** It holds ~14k items across all professions. Skills like "manage projects"
   will dominate matches. Consider keeping only ESCO items that appear in postings above a minimum count.
4. **Market trends are a scrape artefact.** LinkedIn data covers 2023-24 snapshots, mostly US, not India. Monthly
   share = postings mentioning the skill / postings that month. Months with few postings are noisy.
   Treat `growth_rate` as indicative only. Label it so in the UI and model card.
5. **Salary:** LinkedIn salaries are sparse; Adzuna salaries can be modelled. Do not show salary ranges
   unless the source field is real, and show the source.
6. **Redaction is regex-only.** `prepare_resumes.py` hides emails, phones, URLs and US ZIP/state. It does
   **not** remove names or employers. Do not publish the output.
7. **Spearman needs variance.** `eval_scorer.py` returns NaN (and exit 1) if predictions are constant,
   e.g. when the scorer still uses fake semantics. That is correct behaviour, not a bug.
8. **Embeddings are not here yet.** Vectors for skills/jobs/resumes come from the scoring work in the
   hardening prompt (Phase 3). These scripts give the data; wiring the model is separate.

## 4. Building the human-labelled benchmark (the part that decides your score)

1. Collect 300 redacted resumes and 100+ jobs across at least 5 role types, including roles that should NOT match.
2. `make_labeling_sheet.py` samples pairs across low/mid/high skill overlap (random pairs are mostly irrelevant).
3. Two raters label each pair 0-100 with the rubric in the sheet. Judge skills and experience evidence only.
4. Report: number of pairs, inter-rater difference, Spearman rho between model and mean human score, MAE.
   If raters disagree by a lot, fix the rubric before blaming the model.
5. Freeze 20% as a test set the model never sees. Re-run `eval_scorer.py` in CI with `--min-rho`.
6. Run a name/gender/college swap test (same resume, changed name tokens): score must not change.

Minimum honest claim you can make with 80 pairs: "rho = X on 80 pairs labelled by 2 raters". Do not call it accuracy.

## 5. Attribution and privacy (put in README / model card)

- ESCO: attribute the European Commission and keep ESCO's required notice.
- O*NET: "O*NET Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), CC BY 4.0."
  (`skills.json` already stores both under `attribution`.)
- Kaggle/LinkedIn/livecareer data: list as "used for private evaluation, not redistributed".
- Own resumes: signed consent, anonymised, stored encrypted, deletable on request. India's DPDP Act applies to
  personal data of people in India; get proper legal advice before running this as a product.
- Add the data folders to `.gitignore` (see `.gitignore.data`). Never commit raw data, `skills.json` built from
  raw files you cannot redistribute, or any DB containing scraped postings.
