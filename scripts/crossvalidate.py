"""Cross-validation: GEE per-model 72h totals vs Open-Meteo (same source models).

Open-Meteo serves ECMWF IFS 0.25 and GFS through an independent pipeline —
close agreement validates our de-accumulation + run-selection + alignment code.
Usage: python scripts/crossvalidate.py
"""
import datetime as dt
import json
import sys
from pathlib import Path

import httpx

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "backend"))
import gee_service as gs  # noqa: E402
import gee_stats  # noqa: E402

TEST = ["s27", "s42", "s32", "s01", "s44"]


def main():
    if not gs.init_ee():
        raise SystemExit(f"EE init failed: {gs.init_error()}")
    stations = json.loads((BASE / "frontend" / "data" / "stations.json").read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in stations}

    fc = gee_stats.forecast_station_series(stations, force=True)  # fresh, aligned
    print("GFS run:", fc["gfs_run"], "| ECMWF run:", fc["ecmwf_run"],
          "| ec offset:", fc["ecmwf_offset_hours"], "h")

    start = dt.datetime.fromisoformat(fc["gfs_run"])
    end = start + dt.timedelta(hours=72)

    subset = [by_id[i] for i in TEST]
    r = httpx.get("https://api.open-meteo.com/v1/forecast", params={
        "latitude": ",".join(str(s["lat"]) for s in subset),
        "longitude": ",".join(str(s["lon"]) for s in subset),
        "hourly": "precipitation", "models": "ecmwf_ifs025,gfs_global",
        "forecast_days": "5", "timezone": "UTC"}, timeout=60)
    r.raise_for_status()
    om = r.json()
    if isinstance(om, dict):
        om = [om]

    print(f"\nSame 72h window: {fc['gfs_run']} -> +72h | unit mm")
    print(f"{'station':<8} {'GEE-ECMWF':>10} {'OM-ECMWF':>10} {'GEE-GFS':>9} {'OM-GFS':>8}")
    for s, loc in zip(subset, om):
        h = loc["hourly"]

        def tot(key):
            total = 0.0
            for t, v in zip(h["time"], h.get(key) or []):
                tt = dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc)
                if start < tt <= end and v is not None:
                    total += v
            return round(total, 1)

        g = fc["stations"][s["id"]]
        print(f"{s['id']:<8} {g['total72_ecmwf_mm']:>10} {tot('precipitation_ecmwf_ifs025'):>10}"
              f" {g['total72_gfs_mm']:>9} {tot('precipitation_gfs_global'):>8}")


if __name__ == "__main__":
    main()
