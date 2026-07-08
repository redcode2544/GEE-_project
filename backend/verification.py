"""Verification and Backtest Engine.

Computes accuracy metrics (MAE, RMSE, Bias, POD, FAR, CSI) by comparing
archived forecasts against observed historical data (GSMaP/Gauge).
"""
import json
import math
import datetime as dt
from pathlib import Path

import config
import historical

VERIFICATION_DIR = config.DATA_DIR / "verification"
VERIFICATION_DIR.mkdir(parents=True, exist_ok=True)
METRICS_FILE = VERIFICATION_DIR / "metrics.json"

# Thresholds for categorical metrics (mm/day mapped to mm/3h approximately for now, 
# or keep as 3h thresholds). Let's use 3h thresholds: 0.1, 1.0, 5.0, 10.0 mm/3h
THRESHOLDS = [0.1, 1.0, 5.0, 10.0]

def _get_obs_mm3h(sid: str, start_time: dt.datetime, end_time: dt.datetime, obs_cache: dict) -> float | None:
    """Get observed rain sum for a 3-hour window. Priority: Gauge -> GSMaP."""
    
    if sid not in obs_cache:
        obs_cache[sid] = {}
        
        # Load Gauge data (Priority 1)
        gauge_file = config.DATA_DIR / "gauge" / f"{sid}_hourly.jsonl"
        if gauge_file.exists():
            with open(gauge_file, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip(): continue
                    try:
                        rec = json.loads(line)
                        t = rec.get("time")
                        val = rec.get("gauge_mmhr")
                        if t and val is not None:
                            obs_cache[sid][t] = val
                    except Exception:
                        pass
        
        # Load GSMaP data (Priority 2) - only if not already filled by gauge
        hist = historical.get_station_data(sid, "hourly")
        for rec in hist:
            t = rec["time"]
            val = rec.get("gsmap_mmhr")
            if val is not None and t not in obs_cache[sid]:
                obs_cache[sid][t] = val
            
    # Sum the 3 hours ending at end_time
    total = 0.0
    valid_count = 0
    # A 3-hour bin ending at `end_time` covers `end_time - 3h` to `end_time`
    for i in range(3):
        t = (end_time - dt.timedelta(hours=i)).isoformat()
        val = obs_cache[sid].get(t)
        if val is not None:
            total += val
            valid_count += 1
            
    if valid_count > 0:
        return total
    return None

def run_verification(archives_limit: int | None = None) -> dict:
    """Run verification against all archives and save to metrics.json."""
    from forecast_archive import ARCHIVE_DIR
    if not ARCHIVE_DIR.exists():
        return {"error": "No archives found"}
        
    files = list(ARCHIVE_DIR.rglob("*.json"))
    if archives_limit:
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        files = files[:archives_limit]
        
    obs_cache = {}
    
    # Store pairs: (obs, gfs, ecmwf) per station per lead_time
    # Structure: stats[sid][lead_hour] = {"obs": [], "gfs": [], "ecmwf": []}
    stats = {}
    
    for fp in files:
        with open(fp, "r", encoding="utf-8") as f:
            try:
                arc = json.load(f)
            except Exception:
                continue
                
        gfs_run_iso = arc.get("gfs_run")
        if not gfs_run_iso: continue
        gfs_run_dt = dt.datetime.fromisoformat(gfs_run_iso)
        
        times = arc.get("times", [])
        step = arc.get("step_hours", 3)
        
        for sid, sdata in arc.get("stations", {}).items():
            if sid not in stats:
                stats[sid] = {}
                
            gfs_series = sdata.get("gfs_mm3h") or []
            ec_series = sdata.get("ecmwf_mm3h") or []
            
            for i, valid_iso in enumerate(times):
                if i >= len(gfs_series): break
                gfs_val = gfs_series[i]
                ec_val = ec_series[i] if i < len(ec_series) else None
                
                valid_dt = dt.datetime.fromisoformat(valid_iso)
                # Only verify if valid time is in the past
                if valid_dt > dt.datetime.now(tz=dt.timezone.utc):
                    continue
                    
                obs_val = _get_obs_mm3h(sid, valid_dt - dt.timedelta(hours=step), valid_dt, obs_cache)
                
                if obs_val is not None and gfs_val is not None:
                    lead_hour = (i + 1) * step
                    if lead_hour not in stats[sid]:
                        stats[sid][lead_hour] = {"obs": [], "gfs": [], "ecmwf": []}
                        
                    stats[sid][lead_hour]["obs"].append(obs_val)
                    stats[sid][lead_hour]["gfs"].append(gfs_val)
                    if ec_val is not None:
                        stats[sid][lead_hour]["ecmwf"].append(ec_val)

    # Compute metrics
    metrics = {"stations": {}, "summary": {}}
    for sid, lead_data in stats.items():
        metrics["stations"][sid] = {}
        for lead, pairs in lead_data.items():
            metrics["stations"][sid][lead] = {
                "gfs": _compute_metrics(pairs["obs"], pairs["gfs"]),
                "ecmwf": _compute_metrics(pairs["obs"][:len(pairs["ecmwf"])], pairs["ecmwf"]) if pairs["ecmwf"] else None
            }
            
    with open(METRICS_FILE, "w", encoding="utf-8") as f:
        json.dump(metrics, f, separators=(",", ":"))
        
    return {"status": "ok", "stations_processed": len(stats)}

def _compute_metrics(obs: list[float], fc: list[float]) -> dict:
    if not obs or not fc or len(obs) != len(fc):
        return {"n": 0}
        
    n = len(obs)
    bias = sum(f - o for f, o in zip(fc, obs)) / n
    mae = sum(abs(f - o) for f, o in zip(fc, obs)) / n
    rmse = math.sqrt(sum((f - o)**2 for f, o in zip(fc, obs)) / n)
    
    # Categorical
    cat = {}
    for th in THRESHOLDS:
        hits = sum(1 for f, o in zip(fc, obs) if f >= th and o >= th)
        misses = sum(1 for f, o in zip(fc, obs) if f < th and o >= th)
        false_alarms = sum(1 for f, o in zip(fc, obs) if f >= th and o < th)
        
        pod = hits / (hits + misses) if (hits + misses) > 0 else 0
        far = false_alarms / (hits + false_alarms) if (hits + false_alarms) > 0 else 0
        csi = hits / (hits + misses + false_alarms) if (hits + misses + false_alarms) > 0 else 0
        cat[str(th)] = {"pod": round(pod, 3), "far": round(far, 3), "csi": round(csi, 3)}
        
    return {
        "n": n,
        "bias": round(bias, 3),
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "categorical": cat
    }

def get_metrics() -> dict:
    if METRICS_FILE.exists():
        with open(METRICS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"stations": {}, "summary": {}}
