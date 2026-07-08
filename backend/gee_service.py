"""Earth Engine core: init, latest-run selection, animation frames, GIF export.

Dataset semantics implemented here (verified against the GEE catalog 2026-07-06):

- GSMaP v8 operational  : hourly mm/hr, band `hourlyPrecipRateGC` (gauge-calibrated).
- NOAA/GFS0P25          : `total_precipitation_surface` is CUMULATIVE over the
  previous ((F-1) % 6) + 1 hours — i.e. the accumulation window RESETS every
  6 forecast hours. 3-hourly increment: value at F when F%6==3, else
  value(F) - value(F-3).
- ECMWF/NRT_FORECAST/IFS/OPER : `total_precipitation_sfc` is in METERS and
  cumulative since forecast hour 0 → increment = (tp(F) - tp(F-3)) * 1000 mm.
"""
from __future__ import annotations

import datetime as dt
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import ee

import cache
import config

_init_lock = threading.Lock()
_initialized = False
_init_error: str | None = None
_last_attempt = 0.0
_RETRY_COOLDOWN = 300  # s — a failed Initialize takes ~10s; don't retry per-request


def init_ee() -> bool:
    """Initialize Earth Engine once. Returns True when usable."""
    global _initialized, _init_error, _last_attempt
    if _initialized:
        return True
    with _init_lock:
        if _initialized:
            return True
        if time.time() - _last_attempt < _RETRY_COOLDOWN:
            return False
        _last_attempt = time.time()
        try:
            if config.EE_SERVICE_ACCOUNT and config.EE_KEY_FILE:
                creds = ee.ServiceAccountCredentials(config.EE_SERVICE_ACCOUNT, config.EE_KEY_FILE)
                ee.Initialize(creds, project=config.EE_PROJECT or None)
            elif config.EE_PROJECT:
                ee.Initialize(project=config.EE_PROJECT)
            else:
                ee.Initialize()
            _initialized = True
            _init_error = None
        except Exception as exc:  # noqa: BLE001 - surface any auth problem to the UI
            _init_error = str(exc)
    return _initialized


def init_error() -> str | None:
    return _init_error


def region() -> ee.Geometry:
    return ee.Geometry.Rectangle(config.REGION_BBOX)


def _iso(ms: float) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, tz=dt.timezone.utc).isoformat()


def _map_tile_url(image: ee.Image, vis: dict) -> str:
    return image.getMapId(vis)["tile_fetcher"].url_format


def _tile_urls_concurrent(items: list[tuple[str, ee.Image, dict]]) -> list[dict]:
    """items: [(iso_time, image, vis)] -> [{time, tile_url}] preserving order."""
    def work(item):
        iso_time, image, vis = item
        return {"time": iso_time, "tile_url": _map_tile_url(image, vis)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(work, items))


# --------------------------------------------------------------------------
# Observed rain (GSMaP)
# --------------------------------------------------------------------------

def gsmap_latest_ms() -> int:
    ic = ee.ImageCollection(config.GSMAP)
    return int(ic.aggregate_max("system:time_start").getInfo())


def observed_frames(hours: int = config.OBSERVED_HOURS, min_mm: float | None = None,
                    force: bool = False) -> dict:
    """Hourly observed-rain tile layers for the last `hours` hours of data.

    min_mm hides pixels below that rain rate (declutters the map).
    """
    threshold = min_mm if min_mm is not None else config.RAIN_VIS_OBS["min"]

    def produce():
        latest_ms = gsmap_latest_ms()
        end = ee.Date(latest_ms).advance(1, "hour")
        start = end.advance(-hours, "hour")
        ic = (ee.ImageCollection(config.GSMAP)
              .select(config.GSMAP_BAND)
              .filterDate(start, end)
              .sort("system:time_start"))
        times = ic.aggregate_array("system:time_start").getInfo()
        items = []
        for t in times:
            img = ic.filter(ee.Filter.eq("system:time_start", t)).first()
            img = img.updateMask(img.gte(threshold))
            items.append((_iso(t), img, config.RAIN_VIS_OBS))
        return {
            "kind": "observed_rain",
            "unit": "mm/hr",
            "min_mm": threshold,
            "dataset": config.GSMAP,
            "latest_data_time": _iso(latest_ms),
            "frames": _tile_urls_concurrent(items),
        }

    return cache.cached(f"frames_obs_{hours}_{threshold}", config.TTL_FRAMES,
                        produce, force=force)


# --------------------------------------------------------------------------
# Forecast runs (GFS / ECMWF)
# --------------------------------------------------------------------------

def _latest_complete_run(collection_id: str, model_filter: ee.Filter | None = None,
                         need_hours: int = config.FORECAST_HOURS):
    """Newest model run that already contains forecast hours >= need_hours."""
    now_ms = int(time.time() * 1000)
    ic = ee.ImageCollection(collection_id)
    if model_filter is not None:
        ic = ic.filter(model_filter)
    recent = ic.filter(ee.Filter.gt("creation_time", now_ms - 48 * 3600 * 1000))
    runs = recent.aggregate_array("creation_time").distinct().sort().getInfo()
    for ct in reversed(runs):
        run_ic = recent.filter(ee.Filter.eq("creation_time", ct))
        max_f = run_ic.aggregate_max("forecast_hours").getInfo()
        if max_f is not None and max_f >= need_hours:
            return int(ct), run_ic
    raise RuntimeError(f"No complete run (>= {need_hours}h) found in {collection_id} within 48h")


def gfs_run():
    return _latest_complete_run(config.GFS)


def ecmwf_run(align_to_ms: int | None = None):
    """Latest complete ECMWF IFS run.

    GFS and ECMWF runs start at different times, so blending "forecast hour F"
    of both would pair values 6+ hours apart in valid time. `align_to_ms`
    (the GFS run creation_time) returns an `offset_hours` such that
    ECMWF hour (F + offset_hours) is valid at the same instant as GFS hour F.
    Returns (creation_time_ms, run_collection, offset_hours).
    """
    now_ms = int(time.time() * 1000)
    ic = ee.ImageCollection(config.ECMWF_NRT).filter(ee.Filter.eq("model", "ifs"))
    recent = ic.filter(ee.Filter.gt("creation_time", now_ms - 48 * 3600 * 1000))
    runs = recent.aggregate_array("creation_time").distinct().sort().getInfo()
    for ct in reversed(runs):
        ct = int(ct)
        offset = 0 if align_to_ms is None else round((align_to_ms - ct) / 3_600_000)
        need = config.FORECAST_HOURS + max(offset, 0)
        run_ic = recent.filter(ee.Filter.eq("creation_time", ct))
        max_f = run_ic.aggregate_max("forecast_hours").getInfo()
        if max_f is not None and max_f >= need:
            return ct, run_ic, offset
    raise RuntimeError(f"No complete ECMWF run covering {config.FORECAST_HOURS}h found")


def _run_image(run_ic: ee.ImageCollection, forecast_hour: int, bands: list[str]) -> ee.Image:
    filtered = run_ic.filter(ee.Filter.eq("forecast_hours", forecast_hour))
    dummy = ee.Image.constant([0] * len(bands)).mask(0).rename(bands)
    return ee.Image(ee.Algorithms.If(filtered.size().gt(0), filtered.first(), dummy)).select(bands)


def gfs_precip_3h(run_ic, forecast_hour: int) -> ee.Image:
    """3-hour precipitation (mm) ending at forecast_hour, de-accumulated."""
    band = "total_precipitation_surface"
    cur = _run_image(run_ic, forecast_hour, [band])
    if forecast_hour % 6 == 3:
        return cur.max(0)
    prev = _run_image(run_ic, forecast_hour - 3, [band])
    return cur.subtract(prev).max(0)


def ecmwf_precip_3h(run_ic, forecast_hour: int) -> ee.Image:
    """3-hour precipitation (mm) ending at forecast_hour (tp is cumulative meters)."""
    band = "total_precipitation_sfc"
    cur = _run_image(run_ic, forecast_hour, [band])
    if forecast_hour <= config.FORECAST_STEP:
        return cur.multiply(1000).max(0)
    prev = _run_image(run_ic, forecast_hour - config.FORECAST_STEP, [band])
    return cur.subtract(prev).multiply(1000).max(0)


def gfs_cloud(run_ic, forecast_hour: int) -> ee.Image:
    return _run_image(run_ic, forecast_hour, ["total_cloud_cover_entire_atmosphere"])


# --------------------------------------------------------------------------
# Forecast animation frames
# --------------------------------------------------------------------------

def forecast_frames(kind: str, min_mm: float | None = None, force: bool = False) -> dict:
    """kind: 'rain' (blend of GFS+ECMWF 3h mm) or 'cloud' (GFS total cloud %).

    min_mm (rain only) hides pixels below that 3-h amount.
    """
    threshold = min_mm if min_mm is not None else config.RAIN_VIS_FC["min"]

    def produce():
        gfs_ct, gfs_ic = gfs_run()
        meta = {"gfs_run": _iso(gfs_ct)}
        ec_ic, ec_off = None, 0
        if kind == "rain":
            try:
                ec_ct, ec_ic, ec_off = ecmwf_run(align_to_ms=gfs_ct)
                meta["ecmwf_run"] = _iso(ec_ct)
            except RuntimeError:
                meta["ecmwf_run"] = None
        items = []
        for f in config.FORECAST_STEPS:
            valid_ms = gfs_ct + f * 3600 * 1000
            if kind == "cloud":
                img = gfs_cloud(gfs_ic, f)
                img = img.updateMask(img.gte(config.CLOUD_MASK_THRESHOLD))
                items.append((_iso(valid_ms), img, config.CLOUD_VIS))
            else:
                gfs_img = gfs_precip_3h(gfs_ic, f)
                # ECMWF hour aligned to the same valid time as GFS hour f
                if ec_ic is not None and f + ec_off >= config.FORECAST_STEP:
                    w = config.BLEND_WEIGHTS
                    ec_img = ecmwf_precip_3h(ec_ic, f + ec_off)
                    img = gfs_img.multiply(w["gfs"]).add(ec_img.multiply(w["ecmwf"]))
                else:
                    img = gfs_img
                img = img.updateMask(img.gte(threshold))
                items.append((_iso(valid_ms), img, config.RAIN_VIS_FC))
        return {
            "kind": f"forecast_{kind}",
            "unit": "mm/3hr" if kind == "rain" else "%",
            "min_mm": threshold if kind == "rain" else None,
            "dataset": config.GFS if kind == "cloud" else f"{config.GFS} + {config.ECMWF_NRT}",
            **meta,
            "frames": _tile_urls_concurrent(items),
        }

    return cache.cached(f"frames_fc_{kind}_{threshold if kind == 'rain' else 0}",
                        config.TTL_FRAMES, produce, force=force)


# --------------------------------------------------------------------------
# Animated GIF ("video") export
# --------------------------------------------------------------------------

def _boundaries_overlay() -> ee.Image:
    provinces = (ee.FeatureCollection(config.GAUL_L1)
                 .filter(ee.Filter.eq("ADM0_NAME", "Thailand")))
    return provinces.style(color="FFFFFF60", fillColor="00000000", width=1)


def _stations_overlay(stations: list[dict]) -> ee.Image:
    fc = ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point([s["lon"], s["lat"]]), {"name": s["name"]})
        for s in stations
    ])
    return fc.style(color="FF5050", pointSize=3)


def video_gif_url(kind: str, stations: list[dict]) -> dict:
    """Server-rendered animated GIF; kind: 'forecast' or 'observed'."""
    def produce():
        bg = ee.Image.constant(0).visualize(min=0, max=1, palette=["0b1220", "0b1220"])
        outline = _boundaries_overlay()
        dots = _stations_overlay(stations)
        frames = []
        frame_times = []
        if kind == "forecast":
            gfs_ct, gfs_ic = gfs_run()
            try:
                _, ec_ic, ec_off = ecmwf_run(align_to_ms=gfs_ct)
            except RuntimeError:
                ec_ic, ec_off = None, 0
            for f in config.FORECAST_STEPS:
                cloud = gfs_cloud(gfs_ic, f)
                cloud_vis = (cloud.updateMask(cloud.gte(config.CLOUD_MASK_THRESHOLD))
                             .visualize(**config.CLOUD_VIS).multiply(0.55))
                rain = gfs_precip_3h(gfs_ic, f)
                if ec_ic is not None and f + ec_off >= config.FORECAST_STEP:
                    w = config.BLEND_WEIGHTS
                    rain = rain.multiply(w["gfs"]).add(
                        ecmwf_precip_3h(ec_ic, f + ec_off).multiply(w["ecmwf"]))
                rain_vis = (rain.updateMask(rain.gte(config.RAIN_VIS_FC["min"]))
                            .visualize(**config.RAIN_VIS_FC))
                frames.append(bg.blend(cloud_vis.uint8()).blend(rain_vis)
                              .blend(outline).blend(dots))
                frame_times.append(_iso(gfs_ct + f * 3600 * 1000))
        else:
            latest_ms = gsmap_latest_ms()
            end = ee.Date(latest_ms).advance(1, "hour")
            ic = (ee.ImageCollection(config.GSMAP).select(config.GSMAP_BAND)
                  .filterDate(end.advance(-config.OBSERVED_HOURS, "hour"), end)
                  .sort("system:time_start"))
            times = ic.aggregate_array("system:time_start").getInfo()
            for t in times:
                img = ic.filter(ee.Filter.eq("system:time_start", t)).first()
                rain_vis = (img.updateMask(img.gte(config.RAIN_VIS_OBS["min"]))
                            .visualize(**config.RAIN_VIS_OBS))
                frames.append(bg.blend(rain_vis).blend(outline).blend(dots))
                frame_times.append(_iso(t))

        url = ee.ImageCollection(frames).getVideoThumbURL({
            "region": region(),
            "dimensions": config.VIDEO_DIMENSIONS,
            "framesPerSecond": config.VIDEO_FPS,
            "crs": "EPSG:3857",
        })
        return {"kind": kind, "gif_url": url, "frames": len(frames),
                "start": frame_times[0], "end": frame_times[-1],
                "note": "ลิงก์ GIF มีอายุประมาณ 2 ชั่วโมง (token ของ GEE) — ดาวน์โหลดเก็บไว้ได้"}

    return cache.cached(f"video_{kind}", config.TTL_VIDEO, produce)


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------

def status() -> dict:
    out = {"initialized": init_ee(), "project": config.EE_PROJECT or None,
           "error": _init_error}
    if out["initialized"]:
        try:
            out["gsmap_latest"] = _iso(gsmap_latest_ms())
            gfs_ct, _ = gfs_run()
            out["gfs_run"] = _iso(gfs_ct)
            try:
                ec_ct, _, _ = ecmwf_run()
                out["ecmwf_run"] = _iso(ec_ct)
            except RuntimeError:
                out["ecmwf_run"] = None
        except Exception as exc:  # noqa: BLE001
            out["data_check_error"] = str(exc)
    return out
