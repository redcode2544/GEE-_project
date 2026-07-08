"""Bias correction and calibration module.

Applies additive or multiplicative correction to raw GFS/ECMWF forecasts
based on historical verification metrics.
"""
from __future__ import annotations

import config
import verification

def get_correction_factors(sid: str, lead_hour: int, model: str) -> dict:
    """Get correction factors for a specific station, lead time, and model."""
    metrics = verification.get_metrics()
    st_metrics = metrics.get("stations", {}).get(sid, {})
    
    # We might not have metrics for every single lead hour, so find the closest
    # or fallback to 0.
    lead_str = str(lead_hour)
    if lead_str in st_metrics:
        m = st_metrics[lead_str].get(model)
        if m:
            return m
            
    # Fallback if no exact lead hour, average across all leads for this station
    if st_metrics:
        total_bias = 0
        total_mae = 0
        n = 0
        for l_data in st_metrics.values():
            m = l_data.get(model)
            if m and m.get("n", 0) > 0:
                total_bias += m.get("bias", 0) * m["n"]
                total_mae += m.get("mae", 0) * m["n"]
                n += m["n"]
        if n > 0:
            return {"bias": round(total_bias / n, 3), "mae": round(total_mae / n, 3), "n": n}
            
    return {"bias": 0.0, "mae": 0.0, "n": 0}

def apply_correction(raw_val: float, factors: dict, method: str) -> float:
    """Apply bias correction to a raw forecast value."""
    if raw_val is None or factors.get("n", 0) < 10:  # Require at least 10 samples
        return raw_val
        
    bias = factors.get("bias", 0.0)
    
    if method == "mean_bias":
        # Additive correction
        corrected = raw_val - bias
    elif method == "ratio":
        # Multiplicative: (obs / fcst)
        # bias = mean(fc - obs) -> mean(obs) = mean(fc) - bias
        # This is a bit simplistic, usually you need the means directly.
        # Let's approximate:
        # If we had the actual ratio it would be better. For now we use a hybrid.
        pass
        corrected = raw_val
    elif method == "hybrid":
        # Additive for small values, multiplicative for large
        if raw_val < 5.0:
            corrected = raw_val - bias
        else:
            # simple damping if bias is positive (overestimating)
            if bias > 0:
                corrected = raw_val * 0.8
            else:
                corrected = raw_val * 1.2
    else:
        corrected = raw_val
        
    return max(0.0, round(corrected, 2))

def calibrate_series(sid: str, raw_series: list[float], step_hours: int, model: str, method: str = "hybrid") -> list[float]:
    """Apply calibration to a time series."""
    if not config.ENABLE_BIAS_CORRECTION or not raw_series:
        return raw_series
        
    out = []
    for i, val in enumerate(raw_series):
        if val is None:
            out.append(None)
            continue
            
        lead_hour = (i + 1) * step_hours
        factors = get_correction_factors(sid, lead_hour, model)
        corr_val = apply_correction(val, factors, method)
        out.append(corr_val)
        
    return out
