"""Nowcasting module.

Provides short-term (0-6 hours) rainfall prediction based on recent
observations (GSMaP) and blends it with NWP forecasts.
"""
from __future__ import annotations

import gee_stats

def apply_nowcast(sid: str, blend_series: list[float], step_hours: int, stations: list[dict], obs_stats: dict | None) -> list[float]:
    """Blend NWP forecast with nowcast for the first 0-6 hours."""
    
    if not obs_stats or not obs_stats.get("stations"):
        return blend_series
        
    st_obs = obs_stats["stations"].get(sid)
    if not st_obs:
        return blend_series
        
    # We use latest rate (mm/hr) to estimate next 3 hours
    latest_rate = st_obs.get("latest_rate_mmhr")
    if latest_rate is None:
        return blend_series
        
    # Simple persistence nowcast
    # 0-3h: assume rate continues
    # 3-6h: assume rate halves (decay)
    nc_0_3 = latest_rate * step_hours
    nc_3_6 = (latest_rate * 0.5) * step_hours
    
    out = list(blend_series)
    
    # 0-3h (Index 0): 70% Nowcast, 30% NWP
    if len(out) > 0 and out[0] is not None:
        out[0] = round(0.7 * nc_0_3 + 0.3 * out[0], 2)
        
    # 3-6h (Index 1): 50% Nowcast, 50% NWP
    if len(out) > 1 and out[1] is not None:
        out[1] = round(0.5 * nc_3_6 + 0.5 * out[1], 2)
        
    return out
