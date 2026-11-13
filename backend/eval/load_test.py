"""
E11: Local Concurrent Load, Latency & Embedding Cold-Load Benchmark (Task H)
Benchmarks live local FastAPI endpoints (`/health/live`, `/jobs`, `/resumes`, `/jobs/manual`)
using real HTTP traffic at 10 & 25 concurrent workers, and measures `all-MiniLM-L6-v2` cold-load latency.
Outputs: eval/results/load_test.json
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import concurrent.futures
import datetime
import json
import os
import platform
import time
import urllib.error
import urllib.request
import uuid
import numpy as np

TARGET_BASE_URL = os.environ.get("SKILLORA_LOAD_TARGET", "http://127.0.0.1:8000")


def make_request(url: str, method: str = "GET", json_body: dict = None, headers: dict = None):
    t0 = time.perf_counter()
    data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
    req_headers = dict(headers or {})
    if json_body is not None:
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            resp.read()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return True, elapsed_ms, resp.status
    except urllib.error.HTTPError as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return False, elapsed_ms, e.code
    except Exception:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return False, elapsed_ms, 500


def benchmark_endpoint(name: str, url: str, concurrency: int, total_requests: int, method: str = "GET", json_factory=None, headers: dict = None):
    latencies = []
    success_count = 0
    status_codes = {}
    t_start = time.perf_counter()

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [
            executor.submit(
                make_request,
                url,
                method,
                json_factory(idx) if json_factory else None,
                headers,
            )
            for idx in range(total_requests)
        ]
        for f in concurrent.futures.as_completed(futures):
            ok, lat, code = f.result()
            latencies.append(lat)
            status_codes[str(code)] = status_codes.get(str(code), 0) + 1
            if ok:
                success_count += 1

    total_time = time.perf_counter() - t_start
    rps = round(total_requests / max(0.001, total_time), 2)
    err_rate = round(((total_requests - success_count) / max(1, total_requests)) * 100.0, 2)
    return {
        "endpoint": name,
        "concurrency": concurrency,
        "total_requests": total_requests,
        "duration_seconds": round(total_time, 3),
        "requests_per_second": rps,
        "error_rate_pct": err_rate,
        "status_codes": status_codes,
        "latency_p50_ms": round(float(np.percentile(latencies, 50)), 2),
        "latency_p95_ms": round(float(np.percentile(latencies, 95)), 2),
        "latency_p99_ms": round(float(np.percentile(latencies, 99)), 2),
    }


def _register_and_login():
    email = f"load_eval_{uuid.uuid4().hex[:8]}@example.com"
    password = "LoadTestPassword!123"
    ok, _, code = make_request(
        f"{TARGET_BASE_URL}/api/v1/auth/register",
        method="POST",
        json_body={"email": email, "password": password},
    )
    if not ok:
        raise RuntimeError(f"Register failed against {TARGET_BASE_URL} (status={code})")

    req = urllib.request.Request(
        f"{TARGET_BASE_URL}/api/v1/auth/login",
        data=json.dumps({"email": email, "password": password}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10.0) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    token = payload["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _measure_embedding_cold_load():
    import app.ml.embeddings as emb
    emb._model = None
    emb._model_failed = False
    t0 = time.perf_counter()
    model = emb.get_embedding_model()
    cold_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    emb.get_text_embedding("Python FastAPI PostgreSQL backend microservice")
    infer_ms = (time.perf_counter() - t1) * 1000.0
    return {
        "mode": emb.embedding_mode(),
        "model_loaded": model is not None,
        "cold_load_ms": round(cold_ms, 2),
        "first_encode_ms": round(infer_ms, 2),
    }


def main():
    results_dir = BASE_DIR / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    print(f"[E11] Measuring all-MiniLM-L6-v2 cold load & benchmarking {TARGET_BASE_URL}...")
    embed_bench = _measure_embedding_cold_load()
    auth_headers = _register_and_login()

    res_health_25 = benchmark_endpoint("GET /health/live", f"{TARGET_BASE_URL}/health/live", 25, 100)
    res_health_50 = benchmark_endpoint("GET /health/live", f"{TARGET_BASE_URL}/health/live", 50, 150)
    res_jobs_15 = benchmark_endpoint("GET /api/v1/jobs", f"{TARGET_BASE_URL}/api/v1/jobs?limit=10", 15, 60, headers=auth_headers)
    res_resumes_15 = benchmark_endpoint("GET /api/v1/resumes", f"{TARGET_BASE_URL}/api/v1/resumes", 15, 60, headers=auth_headers)
    res_manual_jd = benchmark_endpoint(
        "POST /api/v1/jobs/manual",
        f"{TARGET_BASE_URL}/api/v1/jobs/manual",
        8,
        16,
        method="POST",
        headers=auth_headers,
        json_factory=lambda idx: {
            "title": f"Load Benchmark Engineer {idx}",
            "company": "LoadEval Org",
            "years_required": 2.0,
            "description": "Requires Python, FastAPI, PostgreSQL, Docker, and automated testing.",
        },
    )

    # Clean up benchmark user account
    make_request(
        f"{TARGET_BASE_URL}/api/v1/auth/me",
        method="DELETE",
        json_body={"confirm_phrase": "DELETE"},
        headers=auth_headers,
    )

    result = {
        "evaluation": "E11_load_test",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "target_url": TARGET_BASE_URL,
        "hardware_environment": f"{platform.system()} {platform.release()} ({platform.machine()}, {os.cpu_count()} logical CPUs)",
        "embedding_benchmark": embed_bench,
        "concurrency_25_users": res_health_25,
        "concurrency_50_users": res_health_50,
        "authenticated_benchmarks": {
            "jobs_list": res_jobs_15,
            "resumes_list": res_resumes_15,
            "manual_jd_create": res_manual_jd,
        },
        "status": "completed",
    }

    with open(results_dir / "load_test.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"[E11] Embedding Cold Load: {embed_bench['cold_load_ms']}ms ({embed_bench['mode']})")
    print(f"      /health/live 25w: {res_health_25['requests_per_second']} RPS | p95={res_health_25['latency_p95_ms']}ms | err={res_health_25['error_rate_pct']}%")
    print(f"      /jobs 15w:        {res_jobs_15['requests_per_second']} RPS | p95={res_jobs_15['latency_p95_ms']}ms | err={res_jobs_15['error_rate_pct']}%")
    print(f"      /jobs/manual 8w:  {res_manual_jd['requests_per_second']} RPS | p95={res_manual_jd['latency_p95_ms']}ms | err={res_manual_jd['error_rate_pct']}%")


if __name__ == "__main__":
    main()
