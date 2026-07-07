"""Open-Meteo batch point forecasts for all 44 stations in one request.

Free for non-commercial use, no API key (attribution required, CC-BY 4.0).
Verified live 2026-07-06: multi-location batching + `models=` parameter with
best_match / ecmwf_ifs025 / gfs_global all work; variables get suffixed with
the model name (e.g. precipitation_ecmwf_ifs025).
"""
from __future__ import annotations

import httpx

import cache
import config


def _find_series(hourly: dict, var: str, model: str):
    """Model-suffixed key, or bare key for single-model responses."""
    return hourly.get(f"{var}_{model}") or (hourly.get(var) if model == "best_match" else None)


def fetch_all(stations: list[dict], force: bool = False) -> dict:
    def produce():
        params = {
            "latitude": ",".join(str(s["lat"]) for s in stations),
            "longitude": ",".join(str(s["lon"]) for s in stations),
            "hourly": ",".join(config.OPEN_METEO_HOURLY),
            "models": ",".join(config.OPEN_METEO_MODELS),
            "forecast_days": "4",
            "timezone": "Asia/Bangkok",
        }
        resp = httpx.get(config.OPEN_METEO_URL, params=params, timeout=60)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, dict):  # single-location responses are not wrapped in a list
            payload = [payload]

        out = {}
        for s, loc in zip(stations, payload):
            hourly = loc.get("hourly", {})
            times = hourly.get("time", [])
            models = {}
            for model in config.OPEN_METEO_MODELS:
                series = {var: _find_series(hourly, var, model)
                          for var in config.OPEN_METEO_HOURLY}
                if any(v is not None for v in series.values()):
                    models[model] = series
            prob = None
            for model in ("best_match", "gfs_global"):
                prob = (models.get(model) or {}).get("precipitation_probability")
                if prob and any(p is not None for p in prob):
                    break
            out[s["id"]] = {
                "times": times,           # ICT local time strings
                "models": models,
                "prob_max_pct": max((p for p in (prob or []) if p is not None), default=None),
            }
        return {"source": "open-meteo.com (CC-BY 4.0)", "stations": out}

    return cache.cached("openmeteo_all", config.TTL_STATIONS, produce, force=force)
