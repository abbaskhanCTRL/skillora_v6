# Skillora Windows PowerShell Development Runner (scripts/dev.ps1)
param (
    [Parameter(Mandatory=$true, Position=0)]
    [string]$Target
)

switch ($Target.ToLower()) {
    "up" {
        Write-Host "Booting Skillora backend and frontend servers..." -ForegroundColor Green
        python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
    }
    "test" {
        Write-Host "Executing pytest suite..." -ForegroundColor Green
        pytest -v tests/
    }
    "eval" {
        Write-Host "Executing Phase 7 Evaluation Suite (E1-E11)..." -ForegroundColor Green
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
    }
    "docs" {
        Write-Host "Rendering evaluation documentation from results..." -ForegroundColor Green
        python scripts/render_eval_docs.py
    }
    "seed" {
        Write-Host "Generating synthetic test data..." -ForegroundColor Green
        python scripts/generate_sample_data.py
    }
    Default {
        Write-Host "Unknown target: $Target. Valid targets: up, test, eval, docs, seed" -ForegroundColor Red
    }
}

