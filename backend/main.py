"""FastAPI app: rain-forecast API + static frontend.

Run:  uvicorn main:app --app-dir backend --port 8000
(or use run.ps1 in the project root)
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import cache
import config
import gee_service as gs
import gee_stats
import openmeteo


@asynccontextmanager
async def lifespan(_app: FastAPI):
    threading.Thread(target=_warm_loop, daemon=True, name="cache-warmer").start()
    yield


app = FastAPI(title="Rain Forecast 72h — Northern Thailand", version="1.0",
              lifespan=lifespan)


def load_stations() -> list[dict]:
    enriched = config.FRONTEND_DIR / "data" / "stations.json"
    raw = config.DATA_DIR / "stations.json"
    path = enriched if enriched.exists() else raw
    return json.loads(Path(path).read_text(encoding="utf-8"))


STATIONS = load_stations()
EE_UNAVAILABLE_MSG = (
    "Earth Engine ยังไม่พร้อมใช้งาน — รัน `earthengine authenticate` "
    "และตั้งค่า EE_PROJECT (ดู README ข้อ 2) แล้วรีสตาร์ทเซิร์ฟเวอร์"
)


def require_ee():
    if not gs.init_ee():
        raise HTTPException(status_code=503, detail={
            "message": EE_UNAVAILABLE_MSG, "error": gs.init_error()})


@app.get("/api/health")
def health():
    return {"ok": True, "stations": len(STATIONS), "ee": gs.status()}


def _safe(fn, *args):
    try:
        return fn(*args), None
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


@app.get("/api/stations")
def stations_summary():
    """Everything the station table needs: meta + observed + forecast + normals."""
    ee_ok = gs.init_ee()
    obs = fc = clim = None
    ee_error = gs.init_error()
    # the four data sources are independent network calls — fetch concurrently
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_om = pool.submit(_safe, openmeteo.fetch_all, STATIONS)
        if ee_ok:
            f_obs = pool.submit(_safe, gee_stats.observed_station_stats, STATIONS)
            f_fc = pool.submit(_safe, gee_stats.forecast_station_series, STATIONS)
            f_clim = pool.submit(_safe, gee_stats.climatology, STATIONS)
            obs, err1 = f_obs.result()
            fc, err2 = f_fc.result()
            clim, err3 = f_clim.result()
            errors = [e for e in (err1, err2, err3) if e]
            if errors:
                ee_error = "GEE query failed: " + " | ".join(errors)
        om, om_err = f_om.result()
    if om is None:
        om = {"error": om_err, "stations": {}}

    rows = []
    for s in STATIONS:
        sid = s["id"]
        row = dict(s)
        row["observed"] = (obs or {}).get("stations", {}).get(sid)
        row["normal_daily_mm"] = ((clim or {}).get("stations", {})
                                  .get(sid, {}) or {}).get("normal_daily_mm")
        fc_st = (fc or {}).get("stations", {}).get(sid)
        if fc_st:
            row["forecast"] = {
                "total72_mm": fc_st["total72_mm"],
                "total72_gfs_mm": fc_st["total72_gfs_mm"],
                "total72_ecmwf_mm": fc_st["total72_ecmwf_mm"],
                "max3h_mm": fc_st["max3h_mm"],
                "daily_mm": fc_st["daily_mm"],
            }
        else:
            row["forecast"] = None
        row["prob_max_pct"] = (om["stations"].get(sid) or {}).get("prob_max_pct")
        rows.append(row)

    return {
        "ee_available": ee_ok and obs is not None,
        "ee_error": ee_error,
        "observed_meta": {k: v for k, v in (obs or {}).items() if k != "stations"},
        "forecast_meta": {k: v for k, v in (fc or {}).items() if k != "stations"},
        "climatology_meta": {k: v for k, v in (clim or {}).items() if k != "stations"},
        "openmeteo_error": om.get("error"),
        "stations": rows,
    }


@app.get("/api/station/{sid}/series")
def station_series(sid: str):
    """Detail-panel data: GEE 3h model series + Open-Meteo hourly series."""
    station = next((s for s in STATIONS if s["id"] == sid), None)
    if station is None:
        raise HTTPException(status_code=404, detail="unknown station id")
    out = {"station": station, "gee": None, "openmeteo": None}
    if gs.init_ee():
        try:
            fc = gee_stats.forecast_station_series(STATIONS)
            out["gee"] = {
                "times": fc["times"], "step_hours": fc["step_hours"],
                "gfs_run": fc["gfs_run"], "ecmwf_run": fc["ecmwf_run"],
                "blend_weights": fc["blend_weights"],
                **fc["stations"][sid],
            }
        except Exception as exc:  # noqa: BLE001
            out["gee_error"] = str(exc)
    try:
        om = openmeteo.fetch_all(STATIONS)
        out["openmeteo"] = om["stations"].get(sid)
    except Exception as exc:  # noqa: BLE001
        out["openmeteo_error"] = str(exc)
    return out


@app.get("/api/frames/observed")
def frames_observed(min_mm: float | None = None):
    require_ee()
    try:
        return gs.observed_frames(min_mm=min_mm)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"GEE observed frames failed: {exc}")


@app.get("/api/frames/forecast/{kind}")
def frames_forecast(kind: str, min_mm: float | None = None):
    if kind not in ("rain", "cloud"):
        raise HTTPException(status_code=404, detail="kind must be rain|cloud")
    require_ee()
    try:
        return gs.forecast_frames(kind, min_mm=min_mm)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"GEE forecast frames failed: {exc}")


@app.get("/api/video/{kind}")
def video(kind: str):
    if kind not in ("forecast", "observed"):
        raise HTTPException(status_code=404, detail="kind must be forecast|observed")
    require_ee()
    try:
        return gs.video_gif_url(kind, STATIONS)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"GEE video export failed: {exc}")


@app.get("/api/radar")
def radar():
    """RainViewer past-radar catalog (TMD radar included; past 2h only since 2026-01-01)."""
    def produce():
        resp = httpx.get("https://api.rainviewer.com/public/weather-maps.json", timeout=30)
        resp.raise_for_status()
        return resp.json()
    try:
        return JSONResponse(cache.cached("rainviewer", 5 * 60, produce))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"RainViewer unavailable: {exc}")


# --------------------------------------------------------------------------
# Cache warmer: refresh heavy GEE/Open-Meteo results shortly BEFORE the 30-min
# TTL expires, so interactive requests always hit a warm cache. First run also
# pre-computes everything right after startup.
# --------------------------------------------------------------------------
WARM_INTERVAL = config.TTL_FRAMES - 5 * 60  # refresh 5 min before expiry


def _warm_once(force: bool):
    if gs.init_ee():
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = [
                pool.submit(_safe, lambda: gee_stats.observed_station_stats(STATIONS, force=force)),
                pool.submit(_safe, lambda: gee_stats.forecast_station_series(STATIONS, force=force)),
                pool.submit(_safe, lambda: gee_stats.climatology(STATIONS)),
                pool.submit(_safe, lambda: gs.observed_frames(
                    min_mm=config.DEFAULT_RAIN_MIN_MM, force=force)),
                pool.submit(_safe, lambda: gs.forecast_frames(
                    "rain", min_mm=config.DEFAULT_RAIN_MIN_MM, force=force)),
                pool.submit(_safe, lambda: gs.forecast_frames("cloud", force=force)),
            ]
            for j in jobs:
                _, err = j.result()
                if err:
                    print(f"[warmup] {err}")
    _safe(lambda: openmeteo.fetch_all(STATIONS, force=force))


def _warm_loop():
    time.sleep(2)
    _warm_once(force=False)      # initial fill (no force — may race with first request)
    print("[warmup] initial cache fill done")
    while True:
        time.sleep(WARM_INTERVAL)
        _warm_once(force=True)   # refresh-ahead so TTL never lapses for users
        print("[warmup] cache refreshed")


# Static frontend (mounted last so /api/* wins)
app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
