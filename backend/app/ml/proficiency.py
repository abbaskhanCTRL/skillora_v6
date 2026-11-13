from typing import Optional, Tuple
from app.core.config import settings

def compute_proficiency_factor(
    proficiency: Optional[float],
    expected_level: float = 0.70,
    alpha: float = settings.ALPHA_PROFICIENCY,
) -> Tuple[float, bool]:
    """
    Computes proficiency scaling factor g_i according to master prompt Section 3.2:
    g_i = alpha + (1 - alpha) * min(1, p_i / r_i)
    If r_i == 0, g_i = 1.0 (no division by zero).
    If proficiency is unknown/None, g_i = 1.0, and is_known = False.
    """
    if proficiency is None:
        return 1.0, False

    # Normalize proficiency to [0, 1] if given as 0-100
    p = proficiency / 100.0 if proficiency > 1.0 else max(0.0, float(proficiency))
    r = expected_level

    if r <= 0:
        return 1.0, True

    ratio = min(1.0, p / r)
    g = alpha + (1.0 - alpha) * ratio
    return max(0.0, min(1.0, g)), True

def compute_effective_credit(
    base_credit: float,
    proficiency: Optional[float],
    expected_level: float = 0.70,
    alpha: float = settings.ALPHA_PROFICIENCY,
) -> Tuple[float, float, bool]:
    """
    Computes c_eff = c_i * g_i.
    Guarantees:
    - If base_credit == 0, c_eff == 0 regardless of proficiency.
    - Monotone non-decreasing in proficiency.
    Returns: (effective_credit, g_factor, is_proficiency_known)
    """
    if base_credit <= 0.0:
        _, is_known = compute_proficiency_factor(proficiency, expected_level, alpha)
        return 0.0, 0.0, is_known

    g, is_known = compute_proficiency_factor(proficiency, expected_level, alpha)
    c_eff = max(0.0, min(1.0, base_credit * g))
    return c_eff, g, is_known

