"""Forecast Archive module.

Saves snapshots of forecast data (GFS, ECMWF) to local files for future
backtesting and verification. Prevents duplicate saves of the same run.
"""
from __future__ import annotations

import json
import datetime as dt
from pathlib import Path

import config

ARCHIVE_DIR = config.DATA_DIR / "forecast_archive"

def save_snapshot(fc_data: dict) -> bool:
    """Save a snapshot if this combination of GFS/ECMWF runs hasn't been archived yet.
    fc_data should be the output of gee_stats.forecast_station_series().
    Returns True if a new snapshot was saved.
    """
    gfs_run = fc_data.get("gfs_run")
    if not gfs_run:
        return False
        
    gfs_dt = dt.datetime.fromisoformat(gfs_run)
    ecmwf_run = fc_data.get("ecmwf_run")
    ecmwf_dt = dt.datetime.fromisoformat(ecmwf_run) if ecmwf_run else None
    
    # Create directory structure YYYY/MM/DD based on GFS run time
    day_dir = ARCHIVE_DIR / f"{gfs_dt.year:04d}" / f"{gfs_dt.month:02d}" / f"{gfs_dt.day:02d}"
    day_dir.mkdir(parents=True, exist_ok=True)
    
    # Filename includes both run timestamps to ensure uniqueness
    ec_str = ecmwf_dt.strftime("%Y%m%dT%H%M") if ecmwf_dt else "none"
    gfs_str = gfs_dt.strftime("%Y%m%dT%H%M")
    filename = f"run_gfs{gfs_str}_ec{ec_str}.json"
    filepath = day_dir / filename
    
    if filepath.exists():
        return False # Already archived
        
    snapshot = {
        "archived_at": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
        "gfs_run": gfs_run,
        "ecmwf_run": ecmwf_run,
        "step_hours": fc_data.get("step_hours"),
        "times": fc_data.get("times"),
        "stations": {}
    }
    
    # Extract only necessary fields for verification to save space
    for sid, sdata in fc_data.get("stations", {}).items():
        snapshot["stations"][sid] = {
            "gfs_mm3h": sdata.get("gfs_mm3h"),
            "ecmwf_mm3h": sdata.get("ecmwf_mm3h"),
            "blend_mm3h": sdata.get("blend_mm3h"), # the raw blend at the time
        }
        
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, separators=(",", ":"))
        
    return True

def get_latest_archives(limit: int = 10) -> list[dict]:
    """Return a list of recent archive files."""
    if not ARCHIVE_DIR.exists():
        return []
    
    files = list(ARCHIVE_DIR.rglob("*.json"))
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    
    out = []
    for p in files[:limit]:
        out.append({
            "path": str(p.relative_to(ARCHIVE_DIR)),
            "size": p.stat().st_size,
            "mtime": dt.datetime.fromtimestamp(p.stat().st_mtime, tz=dt.timezone.utc).isoformat()
        })
    return out
