# Data Sheet: Skillora Datasets & Taxonomy
**Publication Date:** October 2026  
**Standards:** ESCO v1.1.1, O*NET 28.0  

## 1. Motivation
The Skillora evaluation datasets were constructed to benchmark skill extraction, hybrid retrieval, explainable compatibility scoring, and labor market forecasting without compromising candidate privacy.

## 2. Dataset Composition
- **Synthetic Candidate Resumes:** 100 reproducible synthetic resumes built from known ground truth skill combinations (Seed 42).
  - Provenance: `generator_truth`, `is_synthetic: true`.
- **Synthetic Job Descriptions:** 500 job postings with explicit mandatory, preferred, and optional requirements.
- **Gold Standard Pairs:** 500 candidate-job relevance pairs (300 dev, 200 test).
- **Curated Taxonomy:** 50 canonical skills, mapped to ESCO (100.0%) and O*NET (100.0%).

## 3. Privacy & Ethics
- No real candidate PII is included in the synthetic benchmarking datasets.
- Production resume text is encrypted at rest using AES-256 via PostgreSQL `pgcrypto` (`pgp_sym_encrypt`).
