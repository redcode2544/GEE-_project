"""Per-station statistics from GEE: observed sums, forecast series, climatology.

Extraction pattern: stack per-timestep images into one multiband image, then a
single reduceRegions(first) over the 44 station points — one getInfo round-trip
per variable group.
"""
from __future__ import annotations

import datetime as dt
import math
from concurrent.futures import ThreadPoolExecutor

import ee

import cache
import config
import gee_service as gs
import calibration
import blend

ICT = dt.timezone(dt.timedelta(hours=7))


def stations_fc(stations: list[dict]) -> ee.FeatureCollection:
    return ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point([s["lon"], s["lat"]]), {"sid": s["id"]})
        for s in stations
    ])


def _reduce_stack(stack: ee.Image, stations: list[dict], scale: int) -> dict[str, dict]:
    """reduceRegions(first) -> {station_id: {band_name: value}}"""
    fc = stack.reduceRegions(collection=stations_fc(stations),
                             reducer=ee.Reducer.first(), scale=scale)
    out: dict[str, dict] = {}
    for feat in fc.getInfo()["features"]:
        props = feat["properties"]
        sid = props.pop("sid")
        out[sid] = props
    return out


def _round(v, nd=2):
    return None if v is None else round(v, nd)


# --------------------------------------------------------------------------
# Observed (GSMaP)
# --------------------------------------------------------------------------

def observed_station_stats(stations: list[dict], force: bool = False) -> dict:
    def produce():
        latest_ms = gs.gsmap_latest_ms()
        end = ee.Date(latest_ms).advance(1, "hour")
        ic = ee.ImageCollection(config.GSMAP).select(config.GSMAP_BAND)
        r24 = ic.filterDate(end.advance(-24, "hour"), end).sum().rename("rain24")
        r48 = ic.filterDate(end.advance(-48, "hour"), end).sum().rename("rain48")
        latest = ee.Image(ic.filterDate(ee.Date(latest_ms), end).first()).rename("latest_rate")
        table = _reduce_stack(ee.Image.cat([r24, r48, latest]), stations, config.GSMAP_SCALE)
        return {
            "latest_data_time": gs._iso(latest_ms),
            "dataset": config.GSMAP,
            "stations": {
                sid: {"rain24_mm": _round(v.get("rain24")),
                      "rain48_mm": _round(v.get("rain48")),
                      "latest_rate_mmhr": _round(v.get("latest_rate"))}
                for sid, v in table.items()
            },
        }

    return cache.cached("obs_station_stats", config.TTL_STATIONS, produce, force=force)


# --------------------------------------------------------------------------
# Forecast series (GFS + ECMWF blend)
# --------------------------------------------------------------------------

def _stack_from(run_ic, hours: list[int], image_fn, prefix: str) -> ee.Image:
    # bilinear: NWP fields are smooth — interpolating between 0.25-deg cells
    # gives better point values than nearest-pixel (and differentiates
    # neighbouring stations that share a grid cell)
    return ee.Image.cat([image_fn(run_ic, f).resample("bilinear").rename(f"{prefix}{f:03d}")
                         for f in hours])


def forecast_station_series(stations: list[dict], force: bool = False) -> dict:
    def produce():
        # gfs run first (ECMWF selection must align to it), then the four
        # reduceRegions round-trips run concurrently.
        with ThreadPoolExecutor(max_workers=4) as pool:
            gfs_ct, gfs_ic = gs.gfs_run()
            try:
                ec_ct, ec_ic, ec_off = gs.ecmwf_run(align_to_ms=gfs_ct)
            except RuntimeError:
                ec_ct, ec_ic, ec_off = None, None, 0

            steps = config.FORECAST_STEPS
            # ECMWF hours aligned to GFS valid times; drop bins the run can't cover
            ec_hours = ([f for f in steps if f + ec_off >= config.FORECAST_STEP]
                        if ec_ic is not None else [])
            times_iso = [gs._iso(gfs_ct + f * 3600 * 1000) for f in steps]

            wind_hours = [f for f in steps if f % 6 == 0]
            wind_bands = []
            for f in wind_hours:
                bands = ["u_component_of_wind_10m_above_ground", "v_component_of_wind_10m_above_ground"]
                img = gs._run_image(gfs_ic, f, bands)
                wind_bands.append(img.select("u_component_of_wind_10m_above_ground")
                                  .resample("bilinear").rename(f"u{f:03d}"))
                wind_bands.append(img.select("v_component_of_wind_10m_above_ground")
                                  .resample("bilinear").rename(f"v{f:03d}"))

            # sample at 1 km so bilinear interpolation is evaluated at the
            # actual station location (at 27.8 km the sampling grid itself
            # collapses neighbouring stations into one cell)
            point_scale = 1000
            f_precip = pool.submit(_reduce_stack,
                _stack_from(gfs_ic, steps, gs.gfs_precip_3h, "p"), stations, point_scale)
            f_cloud = pool.submit(_reduce_stack,
                _stack_from(gfs_ic, steps, gs.gfs_cloud, "c"), stations, point_scale)
            f_wind = pool.submit(_reduce_stack,
                ee.Image.cat(wind_bands), stations, point_scale)
            f_ecp = (pool.submit(_reduce_stack,
                ee.Image.cat([gs.ecmwf_precip_3h(ec_ic, f + ec_off)
                              .resample("bilinear").rename(f"p{f:03d}")
                              for f in ec_hours]), stations, point_scale)
                if ec_hours else None)

            gfs_precip = f_precip.result()
            gfs_cloud = f_cloud.result()
            gfs_wind = f_wind.result()
            ec_precip = f_ecp.result() if f_ecp else None

        ec_hour_set = set(ec_hours)
        out_stations = {}
        
        # Calculate blend per station and step
        for s in stations:
            sid = s["id"]
            
            # Raw series
            raw_gfs = [max(gfs_precip[sid].get(f"p{f:03d}") or 0, 0) for f in steps]
            raw_ec = ([(max(ec_precip[sid].get(f"p{f:03d}") or 0, 0)
                           if f in ec_hour_set else None) for f in steps]
                         if ec_precip else None)
                         
            # Calibrated series
            gfs_series = calibration.calibrate_series(sid, raw_gfs, config.FORECAST_STEP, "gfs", config.CALIBRATION_METHOD)
            ec_series = calibration.calibrate_series(sid, raw_ec, config.FORECAST_STEP, "ecmwf", config.CALIBRATION_METHOD) if raw_ec else None

            blend_series = []
            spread_series = []
            
            for i, f in enumerate(steps):
                g = gfs_series[i]
                e = ec_series[i] if ec_series else None
                
                if e is not None:
                    # Dynamic weight
                    w = blend.get_dynamic_weights(sid, f)
                    b_val = w["gfs"] * g + w["ecmwf"] * e
                    spread = abs(g - e)
                else:
                    b_val = g
                    spread = 0.0
                    
                blend_series.append(b_val)
                spread_series.append(spread)

            clouds = [gfs_cloud[sid].get(f"c{f:03d}") for f in steps]
            wind = []
            for f in wind_hours:
                u = gfs_wind[sid].get(f"u{f:03d}") or 0
                v = gfs_wind[sid].get(f"v{f:03d}") or 0
                speed = math.sqrt(u * u + v * v)
                direction = (math.degrees(math.atan2(-u, -v))) % 360  # meteorological (from)
                wind.append({"time": gs._iso(gfs_ct + f * 3600 * 1000),
                             "speed_ms": _round(speed, 1), "dir_deg": round(direction)})

            daily = _daily_totals(times_iso, blend_series)
            out_stations[sid] = {
                "raw_gfs_mm3h": [_round(v) for v in raw_gfs],
                "raw_ecmwf_mm3h": [_round(v) for v in raw_ec] if raw_ec else None,
                "gfs_mm3h": [_round(v) for v in gfs_series],
                "ecmwf_mm3h": [_round(v) for v in ec_series] if ec_series else None,
                "blend_mm3h": [_round(v) for v in blend_series],
                "spread_mm3h": [_round(v) for v in spread_series],
                "cloud_pct": [_round(c, 0) for c in clouds],
                "wind": wind,
                "total72_mm": _round(sum(blend_series)),
                "total72_gfs_mm": _round(sum(gfs_series)),
                "total72_ecmwf_mm": (_round(sum(e for e in ec_series if e is not None))
                                     if ec_series else None),
                "max3h_mm": _round(max(blend_series)),
                "daily_mm": daily,
            }

        return {
            "gfs_run": gs._iso(gfs_ct),
            "ecmwf_run": gs._iso(ec_ct) if ec_ct else None,
            "ecmwf_offset_hours": ec_off,
            "blend_weights": w if ec_ic is not None else {"gfs": 1.0},
            "times": times_iso,
            "step_hours": config.FORECAST_STEP,
            "stations": out_stations,
        }

    return cache.cached("fc_station_series", config.TTL_STATIONS, produce, force=force)


def _daily_totals(times_iso: list[str], values: list[float]) -> list[dict]:
    """Sum 3h bins into ICT calendar days (bin timestamp = end of interval)."""
    per_day: dict[str, float] = {}
    for iso, v in zip(times_iso, values):
        t_end = dt.datetime.fromisoformat(iso)
        mid = t_end - dt.timedelta(hours=config.FORECAST_STEP / 2)
        day = mid.astimezone(ICT).strftime("%Y-%m-%d")
        per_day[day] = per_day.get(day, 0.0) + v
    return [{"date": d, "mm": round(mm, 1)} for d, mm in sorted(per_day.items())]


# --------------------------------------------------------------------------
# Climatology (CHIRPS 1991-2020, +/-10 days around today)
# --------------------------------------------------------------------------

def climatology(stations: list[dict]) -> dict:
    gs.init_ee()
    today = dt.datetime.now(tz=dt.timezone.utc)
    doy = today.timetuple().tm_yday
    disk_path = config.DATA_DIR / f"cache_climatology_doy{doy}.json"
    cached_disk = cache.disk_get(disk_path)
    if cached_disk:
        return cached_disk

    lo, hi = doy - 10, doy + 10
    col = (ee.ImageCollection(config.CHIRPS)
           .filter(ee.Filter.calendarRange(1991, 2020, "year"))
           .filter(ee.Filter.calendarRange(max(lo, 1), min(hi, 366), "day_of_year")))
    normal = col.mean().rename("normal_daily")
    table = _reduce_stack(normal, stations, config.CHIRPS_SCALE)
    # single-band reduceRegions names its output after the reducer ("first"),
    # not after the band — accept both.
    result = {
        "dataset": config.CHIRPS,
        "window": "1991-2020, DOY +/-10",
        "doy": doy,
        "stations": {sid: {"normal_daily_mm": _round(
                         v.get("normal_daily") if v.get("normal_daily") is not None
                         else v.get("first"))}
                     for sid, v in table.items()},
    }
    cache.disk_put(disk_path, result)
    return result
