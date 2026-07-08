"""Dynamic Weighted Blend module.

Calculates weights for ensemble models based on historical skill (e.g. inverse MAE)
rather than using a fixed 50/50 split.
"""
from __future__ import annotations

import config
import verification

def get_dynamic_weights(sid: str, lead_hour: int) -> dict:
    """Calculate dynamic weights for GFS and ECMWF for a specific station/lead_hour."""
    if not config.DYNAMIC_BLEND_ENABLED:
        return config.BLEND_WEIGHTS
        
    metrics = verification.get_metrics()
    st_metrics = metrics.get("stations", {}).get(sid, {})
    
    lead_str = str(lead_hour)
    if lead_str in st_metrics:
        gfs_m = st_metrics[lead_str].get("gfs")
        ec_m = st_metrics[lead_str].get("ecmwf")
        
        # If we have enough samples for both
        if gfs_m and ec_m and gfs_m.get("n", 0) >= 10 and ec_m.get("n", 0) >= 10:
            g_mae = gfs_m.get("mae", 0.0)
            e_mae = ec_m.get("mae", 0.0)
            
            # Inverse error weighting
            # Add small epsilon to prevent division by zero
            eps = 0.001
            inv_g = 1.0 / (g_mae + eps)
            inv_e = 1.0 / (e_mae + eps)
            
            total = inv_g + inv_e
            w_gfs = inv_g / total
            w_ec = inv_e / total
            
            # Floor/ceiling
            w_gfs = max(0.15, min(0.85, w_gfs))
            w_ec = 1.0 - w_gfs
            
            return {"gfs": round(w_gfs, 2), "ecmwf": round(w_ec, 2)}
            
    # Fallback to config default
    return config.BLEND_WEIGHTS
