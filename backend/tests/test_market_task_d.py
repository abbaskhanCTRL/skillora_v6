import asyncio
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from app.agents.agents import MarketAgent
from app.agents.state import AnalysisState
from app.main import app
from app.ml.forecasting import holt_forecast_with_status, holt_linear_forecast


def test_holt_enforces_min_4_observations_without_fabrication():
    assert holt_linear_forecast([]) == []
    assert holt_linear_forecast([40.0, 45.0, 50.0]) == []
    res = holt_forecast_with_status([("2025-Q1", 40.0), ("2025-Q2", 45.0)])
    assert res["status"] == "unavailable"
    assert res["forecasts"] == []
    assert res["min_observations"] == 4


def test_holt_sorts_observations_chronologically():
    unordered = [("2024-Q4", 58.0), ("2024-Q1", 40.0), ("2024-Q3", 52.0), ("2024-Q2", 46.0)]
    ordered = [("2024-Q1", 40.0), ("2024-Q2", 46.0), ("2024-Q3", 52.0), ("2024-Q4", 58.0)]
    r1 = holt_forecast_with_status(unordered, h=2)
    r2 = holt_forecast_with_status(ordered, h=2)
    assert r1["status"] == "available"
    assert r1["forecasts"] == r2["forecasts"]
    assert [f["quarter"] for f in r1["forecasts"]] == ["2025-Q1", "2025-Q2"]


def test_market_snapshot_endpoint_returns_real_db_aggregates():
    async def _run():
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/v1/market/snapshot")
            assert resp.status_code == 200
            body = resp.json()
            assert body["sample_size"] >= 100
            assert body["data_status"] in ("available", "historical", "synthetic", "limited_sample")
            assert isinstance(body["demand_share"], list) and len(body["demand_share"]) > 0
            assert isinstance(body["skill_cooccurrence"], list) and len(body["skill_cooccurrence"]) > 0
            # Must never return old hardcoded static bands
            titles = {b.get("title") for b in body["salary_bands"]}
            assert "Senior Full Stack Architect" not in titles

    asyncio.run(_run())


def test_market_agent_uses_db_and_degrades_honestly_without_fake_fallback():
    state = AnalysisState(target_job_title="Python Engineer")
    res = asyncio.run(MarketAgent().execute(state))
    mi = res["market_insights"]
    assert mi["data_status"] == "available"
    assert mi["sample_size"] >= 30
    assert mi["min_sample_size_met"] is True
    assert mi["demand_velocity"] != "+14.2% YoY"

    with patch("app.core.database.AsyncSessionLocal", side_effect=RuntimeError("db down")):
        err_res = asyncio.run(MarketAgent().execute(AnalysisState(target_job_title="Python")))
        assert err_res["market_insights"]["data_status"] == "unavailable"
        assert err_res["market_insights"]["quarterly_forecast"] == []
        assert err_res.get("warnings")
