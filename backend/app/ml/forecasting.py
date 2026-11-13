from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import structlog
import yaml

logger = structlog.get_logger(__name__)

_DECISIONS_PATH = Path(__file__).resolve().parents[2] / "spec" / "decisions.yaml"


def _load_forecast_config() -> Tuple[int, float]:
    min_obs = 4
    interval_alpha = 0.05
    if _DECISIONS_PATH.exists():
        try:
            raw = yaml.safe_load(_DECISIONS_PATH.read_text(encoding="utf-8")) or {}
            fc = raw.get("forecasting") or {}
            min_obs = int(fc.get("holt_min_observations", min_obs))
            interval_alpha = float(fc.get("prediction_interval_alpha", interval_alpha))
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("forecasting_spec_load_failed", error=str(exc))
    return min_obs, interval_alpha


def _period_sort_key(period: str) -> Tuple[int, int, str]:
    txt = str(period or "").strip()
    m = re.match(r"^(\d{4})-Q([1-4])$", txt, re.I)
    if m:
        return (int(m.group(1)), int(m.group(2)), txt)
    m2 = re.match(r"^Q([1-4])\s*[’']?(\d{2,4})$", txt, re.I)
    if m2:
        yr = int(m2.group(2))
        if yr < 100:
            yr += 2000
        return (yr, int(m2.group(1)), txt)
    return (0, 0, txt)


def _advance_quarter(last_period: str, step: int) -> str:
    m = re.match(r"^(\d{4})-Q([1-4])$", str(last_period or "").strip(), re.I)
    if not m:
        return f"Q+{step}"
    year, q = int(m.group(1)), int(m.group(2))
    idx = year * 4 + (q - 1) + step
    ny = idx // 4
    nq = (idx % 4) + 1
    return f"{ny}-Q{nq}"


def holt_forecast_with_status(
    observations: Union[Sequence[float], Sequence[Tuple[str, float]]],
    alpha: float = 0.3,
    beta: float = 0.2,
    h: int = 4,
) -> Dict[str, Any]:
    """
    Chronological Holt double exponential smoothing (`spec/decisions.yaml`: holt_min_observations=4).
    Never fabricates a baseline (e.g. 50.0) when observations < holt_min_observations; returns status='unavailable'.
    """
    min_obs, interval_alpha = _load_forecast_config()
    if not observations:
        return {
            "status": "unavailable",
            "reason": "insufficient_observations",
            "observation_count": 0,
            "min_observations": min_obs,
            "forecasts": [],
        }

    periods: Optional[List[str]] = None
    if isinstance(observations[0], (tuple, list)):
        ordered = sorted([(str(p), float(v)) for p, v in observations], key=lambda item: _period_sort_key(item[0]))
        periods = [p for p, _ in ordered]
        series = [v for _, v in ordered]
    else:
        series = [float(v) for v in observations]

    if len(series) < min_obs:
        return {
            "status": "unavailable",
            "reason": "insufficient_observations",
            "observation_count": len(series),
            "min_observations": min_obs,
            "forecasts": [],
        }

    # Initial level and trend
    level = series[0]
    trend = series[1] - series[0]
    for y in series[1:]:
        prev_level = level
        level = alpha * y + (1.0 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1.0 - beta) * trend

    last_period = periods[-1] if periods else ""
    forecasts: List[Dict[str, Any]] = []
    for k in range(1, h + 1):
        fc = max(0.0, level + k * trend)
        interval = interval_alpha * k * fc
        label = _advance_quarter(last_period, k) if last_period else f"Q{k}"
        forecasts.append(
            {
                "quarter": label,
                "forecast": round(fc, 2),
                "confidence_lower": round(max(0.0, fc - interval), 2),
                "confidence_upper": round(fc + interval, 2),
            }
        )

    return {
        "status": "available",
        "reason": None,
        "observation_count": len(series),
        "min_observations": min_obs,
        "forecasts": forecasts,
    }


def holt_linear_forecast(
    series: Union[Sequence[float], Sequence[Tuple[str, float]]],
    alpha: float = 0.3,
    beta: float = 0.2,
    h: int = 4,
) -> List[Dict[str, Any]]:
    """
    Backwards-compatible list interface returning Holt forecast dicts only when >= holt_min_observations exist.
    Returns [] instead of fabricating 50.0 when history is insufficient.
    """
    return holt_forecast_with_status(series, alpha=alpha, beta=beta, h=h)["forecasts"]
