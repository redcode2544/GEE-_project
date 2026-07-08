"""Historical data builder for backtesting and verification.

Extracts past CHIRPS, ERA5-Land, and GSMaP data for all stations,
saving them locally as JSONL files.
"""
from __future__ import annotations

import json
import threading
import datetime as dt
from pathlib import Path

import ee
import config
import gee_service as gs
import gee_stats

HISTORICAL_DIR = config.DATA_DIR / "historical"
HISTORICAL_DIR.mkdir(parents=True, exist_ok=True)

_build_status = {
    "is_running": False,
    "current_year": None,
    "current_month": None,
    "total_months": 0,
    "processed_months": 0,
    "error": None,
    "last_update": None
}
_build_thread = None

def get_status() -> dict:
    return _build_status

def start_build(stations: list[dict], start_year: int, start_month: int, end_year: int, end_month: int) -> bool:
    global _build_thread
    if _build_status["is_running"]:
        return False
    _build_status.update({
        "is_running": True,
        "error": None,
        "total_months": (end_year - start_year) * 12 + (end_month - start_month) + 1,
        "processed_months": 0
    })
    _build_thread = threading.Thread(
        target=_build_worker, 
        args=(stations, start_year, start_month, end_year, end_month), 
        daemon=True,
        name="historical-builder"
    )
    _build_thread.start()
    return True

def _build_worker(stations: list[dict], start_year: int, start_month: int, end_year: int, end_month: int):
    try:
        if not gs.init_ee():
            raise RuntimeError(gs.init_error() or "GEE not initialized")
        
        y, m = start_year, start_month
        while y < end_year or (y == end_year and m <= end_month):
            _build_status["current_year"] = y
            _build_status["current_month"] = m
            _build_status["last_update"] = dt.datetime.now(tz=dt.timezone.utc).isoformat()
            
            _fetch_month(stations, y, m)
            
            _build_status["processed_months"] += 1
            m += 1
            if m > 12:
                m = 1
                y += 1
    except Exception as e:
        _build_status["error"] = str(e)
    finally:
        _build_status["is_running"] = False

def _fetch_month(stations: list[dict], year: int, month: int):
    start_date = ee.Date.fromYMD(year, month, 1)
    end_date = start_date.advance(1, "month")
    geom = gee_stats.stations_fc(stations).geometry()
    
    # CHIRPS (Daily)
    chirps_ic = ee.ImageCollection(config.CHIRPS).filterDate(start_date, end_date)
    chirps_data = _get_region(chirps_ic, geom, config.CHIRPS_SCALE)
    _save_region_data(stations, chirps_data, "daily", "chirps_mm")

    # ERA5-Land (Daily)
    era5_ic = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").filterDate(start_date, end_date).select(["total_precipitation_sum"])
    era5_data = _get_region(era5_ic, geom, 11132) # scale ~ 0.1 deg
    # ERA5 is in meters, multiply by 1000
    _save_region_data(stations, era5_data, "daily", "era5_mm", scale_factor=1000.0)

    # GSMaP (Hourly)
    gsmap_ic = ee.ImageCollection(config.GSMAP).select([config.GSMAP_BAND]).filterDate(start_date, end_date)
    gsmap_data = _get_region(gsmap_ic, geom, config.GSMAP_SCALE)
    _save_region_data(stations, gsmap_data, "hourly", "gsmap_mmhr")

def _get_region(ic: ee.ImageCollection, geom: ee.Geometry, scale: int) -> list:
    try:
        # Avoid getRegion error on empty collection
        size = ic.size().getInfo()
        if size == 0:
            return []
        return ic.getRegion(geom, scale).getInfo()
    except Exception as e:
        print(f"[historical] Error in getRegion: {e}")
        return []

def _closest_station(stations: list[dict], lon: float, lat: float) -> str | None:
    best = None
    min_d = 9999.0
    for s in stations:
        d = (s["lon"] - lon)**2 + (s["lat"] - lat)**2
        if d < min_d:
            min_d = d
            best = s["id"]
    return best

def _save_region_data(stations: list[dict], data: list, freq: str, var_name: str, scale_factor: float = 1.0):
    if not data or len(data) <= 1:
        return
    
    header = data[0]
    try:
        lon_idx = header.index("longitude")
        lat_idx = header.index("latitude")
        time_idx = header.index("time")
    except ValueError:
        return # invalid header
    
    val_idx = len(header) - 1 # assume the last column is the variable
    
    st_records = {s["id"]: {} for s in stations}
    
    for row in data[1:]:
        t = row[time_idx]
        if t is None:
            continue
        lon, lat = row[lon_idx], row[lat_idx]
        sid = _closest_station(stations, lon, lat)
        if not sid: continue
        
        val = row[val_idx]
        if val is not None:
            val = round(val * scale_factor, 2)
            
        dt_obj = dt.datetime.fromtimestamp(t / 1000, tz=dt.timezone.utc)
        time_key = dt_obj.strftime("%Y-%m-%d") if freq == "daily" else dt_obj.isoformat()
            
        st_records[sid][time_key] = val
        
    for sid, records in st_records.items():
        if not records: continue
        file_path = HISTORICAL_DIR / f"{sid}_{freq}.jsonl"
        with open(file_path, "a", encoding="utf-8") as f:
            for time_key, val in sorted(records.items()):
                f.write(json.dumps({"time": time_key, var_name: val}) + "\n")

def get_station_data(sid: str, freq: str = "daily") -> list[dict]:
    file_path = HISTORICAL_DIR / f"{sid}_{freq}.jsonl"
    if not file_path.exists():
        return []
    
    merged = {}
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line: continue
            try:
                rec = json.loads(line)
                t = rec.pop("time")
                if t not in merged:
                    merged[t] = {}
                merged[t].update(rec)
            except Exception:
                pass
            
    return [{"time": k, **v} for k, v in sorted(merged.items())]
