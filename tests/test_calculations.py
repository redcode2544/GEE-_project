"""Unit tests for calculation logic."""
import pytest
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import calibration
import blend
import probability

def test_calibration_hybrid():
    # Mean bias = 1.0
    factors = {"bias": 1.0, "mae": 1.5, "n": 100}
    
    # < 5.0: additive
    assert calibration.apply_correction(3.0, factors, "hybrid") == 2.0
    # > 5.0: multiplicative damping (bias > 0 -> 0.8x)
    assert calibration.apply_correction(10.0, factors, "hybrid") == 8.0
    # clamp to 0
    assert calibration.apply_correction(0.5, factors, "hybrid") == 0.0
    
def test_calibration_mean_bias():
    factors = {"bias": -2.0, "mae": 2.5, "n": 20}
    assert calibration.apply_correction(3.0, factors, "mean_bias") == 5.0

def test_probability_risk():
    # daily=5.0, spread=2.0 (std=max(2, spread)=2)
    # th=1: (1-5)/2 = -2 Z. CDF(-2)=0.02. p=0.98
    # th=10: (10-5)/2 = 2.5 Z. p ~ 0.006
    risk = probability.calculate_daily_risk(5.0, 2.0, 60.0)
    assert risk["risk_level"] == "low"
    assert risk["probs"]["prob_gt_1"] >= 60
    assert risk["probs"]["prob_gt_10"] < 10
    
    # Extreme risk
    risk = probability.calculate_daily_risk(100.0, 10.0, 90.0)
    assert risk["risk_level"] == "extreme"
    assert risk["probs"]["prob_gt_90"] > 50
