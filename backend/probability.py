"""Probability and Risk Forecast module.

Computes the probability of exceeding specific rainfall thresholds
(1, 10, 35, 90 mm/day) based on model spread, Open-Meteo probabilities,
and historical error distributions.
"""
from __future__ import annotations

import math

def calculate_daily_risk(daily_mm: float, spread_mm: float, prob_max_pct: float | None) -> dict:
    """Calculate probability of exceeding thresholds for a single day."""
    # Thresholds: >1 (Rain), >10 (Moderate), >35 (Heavy), >90 (Extreme)
    thresholds = [1.0, 10.0, 35.0, 90.0]
    probs = {}
    
    # We use a simple normal distribution approximation for the ensemble spread
    # Mean = daily_mm, StdDev ~ spread_mm (or max(2.0, spread_mm))
    std = max(2.0, spread_mm)
    
    # Open-meteo base probability
    om_prob = (prob_max_pct / 100.0) if prob_max_pct is not None else 0.5
    
    for th in thresholds:
        if daily_mm == 0 and th > 1:
            p = 0.0
        else:
            # Z-score
            z = (th - daily_mm) / std
            # Approx CDF of normal distribution (1 - CDF for exceeding)
            cdf = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
            p_exceed = 1.0 - cdf
            
            # Blend with Open-Meteo for the lowest threshold
            if th == 1.0:
                p = 0.7 * p_exceed + 0.3 * om_prob
            else:
                # Higher thresholds rely more on the model magnitude
                p = p_exceed
                
        # Clamp
        probs[f"prob_gt_{int(th)}"] = round(max(0.0, min(1.0, p)) * 100)
        
    # Determine risk level based on max probability of heavy thresholds
    risk_level = "low"
    if probs["prob_gt_90"] > 10:
        risk_level = "extreme"
    elif probs["prob_gt_35"] > 20:
        risk_level = "high"
    elif probs["prob_gt_10"] > 30:
        risk_level = "moderate"
        
    return {
        "probs": probs,
        "risk_level": risk_level
    }

def add_probability_to_series(station_data: dict, om_prob: float | None) -> dict:
    """Enrich the forecast series with daily probability risks."""
    daily = station_data.get("daily_mm", [])
    spread = station_data.get("spread_mm3h", [])
    step = 3
    
    # Group spread by day
    # Assuming spread is aligned with 3h bins. 8 bins = 1 day.
    # This is a simplification.
    day_spreads = []
    for i in range(0, len(spread), int(24/step)):
        day_bins = spread[i:i+int(24/step)]
        day_spreads.append(sum(day_bins))
        
    enriched_daily = []
    max_risk_level = "low"
    risk_score = {"low": 0, "moderate": 1, "high": 2, "extreme": 3}
    
    for i, d in enumerate(daily):
        d_val = d.get("mm", 0.0)
        s_val = day_spreads[i] if i < len(day_spreads) else 0.0
        
        risk = calculate_daily_risk(d_val, s_val, om_prob)
        d.update(risk)
        enriched_daily.append(d)
        
        if risk_score[risk["risk_level"]] > risk_score[max_risk_level]:
            max_risk_level = risk["risk_level"]
            
    station_data["daily_mm"] = enriched_daily
    station_data["max_risk_level"] = max_risk_level
    return station_data
