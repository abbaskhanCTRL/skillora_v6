# Skillora Makefile for Linux/macOS and CI environments
.PHONY: up down migrate seed test eval docs load lint

up:
	docker compose up -d --build

down:
	docker compose down -v

migrate:
	python -m alembic upgrade head

seed:
	python scripts/generate_sample_data.py

test:
	pytest -v tests/

eval:
	python eval/build_gold.py
	python eval/skill_extraction_eval.py
	python eval/retrieval_eval.py
	python eval/baseline_comparison.py
	python eval/proficiency_sensitivity.py
	python eval/fairness_eval.py
	python eval/taxonomy_coverage.py
	python eval/robustness_eval.py
	python eval/forecast_backtest.py
	python eval/calibration_eval.py
	python eval/load_test.py
	python scripts/render_eval_docs.py

docs:
	python scripts/render_eval_docs.py

load:
	python eval/load_test.py

lint:
	ruff check app/
	mypy app/

