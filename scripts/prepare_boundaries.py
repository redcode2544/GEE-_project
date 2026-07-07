"""One-time preprocessing: tambon (ADM3) boundaries + station admin tagging.

Source: OpenGISData-Thailand (chingchai) subdistricts.geojson — 7,367 tambons
with official Thai names (tam_th / amp_th / pro_th). Repo declares no license →
suitable for LOCAL personal use only. For a redistributable app switch to
OCHA/HDX COD-AB (CC BY-IGO, Royal Thai Survey Dept.):
https://data.humdata.org/dataset/cod-ab-tha
(GADM 4.1 was evaluated and rejected: squashed province names, ~20% of tambons
missing, NAME_3="NA" gaps, no Thai names.)

1. Downloads subdistricts.geojson (~11 MB).
2. Filters to the 13 provinces containing the 44 stations (+ buffers).
3. Rounds coordinates to 4 decimals (~11 m) to shrink the file.
4. Tags every station with its tambon/amphoe/province via point-in-polygon.
5. Writes frontend/data/tambon.geojson and frontend/data/stations.json.

Usage:  python scripts/prepare_boundaries.py
"""
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))
from config import PROVINCES  # noqa: E402

SOURCE_URL = ("https://raw.githubusercontent.com/chingchai/OpenGISData-Thailand/"
              "master/subdistricts.geojson")
OUT_DIR = BASE_DIR / "frontend" / "data"
STATIONS_IN = BASE_DIR / "data" / "stations.json"


def download() -> dict:
    print(f"Downloading {SOURCE_URL} ...")
    req = Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0 (rain-forecast-app)"})
    with urlopen(req, timeout=300) as resp:
        payload = resp.read()
    print(f"Downloaded {len(payload) / 1e6:.1f} MB")
    return json.loads(payload)


def round_coords(coords, ndigits=4):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], ndigits), round(coords[1], ndigits)]
    rounded = [round_coords(c, ndigits) for c in coords]
    if rounded and isinstance(rounded[0][0], (int, float)):
        deduped = [rounded[0]]
        for pt in rounded[1:]:
            if pt != deduped[-1]:
                deduped.append(pt)
        return deduped
    return rounded


def point_in_ring(lon, lat, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat):
            x_cross = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lon < x_cross:
                inside = not inside
        j = i
    return inside


def point_in_feature(lon, lat, geom) -> bool:
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for poly in polys:
        hits = sum(1 for ring in poly if point_in_ring(lon, lat, ring))
        if hits % 2 == 1:
            return True
    return False


def main():
    gj = download()
    features = gj["features"]
    print(f"Total tambon features: {len(features)}")

    wanted = {p.lower() for p in PROVINCES}
    keep = [f for f in features
            if (f["properties"].get("pro_en") or "").strip().lower() in wanted]
    found = {(f["properties"].get("pro_en") or "").strip() for f in keep}
    print(f"Kept {len(keep)} tambons in {len(found)} provinces: {sorted(found)}")
    missing_prov = [p for p in PROVINCES if p.lower() not in {x.lower() for x in found}]
    if missing_prov:
        print(f"WARNING: provinces not found in source: {missing_prov}")
    if not keep:
        raise SystemExit("Province filter matched nothing — check pro_en spellings")

    out_features = []
    for f in keep:
        p = f["properties"]
        out_features.append({
            "type": "Feature",
            "properties": {
                "p": p.get("pro_en", ""),
                "pt": p.get("pro_th", ""),
                "a": p.get("amp_th", ""),
                "t": p.get("tam_en", ""),
                "tt": p.get("tam_th", ""),
            },
            "geometry": {
                "type": f["geometry"]["type"],
                "coordinates": round_coords(f["geometry"]["coordinates"]),
            },
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tambon_path = OUT_DIR / "tambon.geojson"
    with open(tambon_path, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": out_features}, fh,
                  ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote {tambon_path} ({tambon_path.stat().st_size / 1e6:.1f} MB)")

    # --- tag stations (full-precision source geometry) ----------------------
    stations = json.loads(STATIONS_IN.read_text(encoding="utf-8"))
    missing = []
    for st in stations:
        hit = None
        for f in keep:
            if point_in_feature(st["lon"], st["lat"], f["geometry"]):
                hit = f["properties"]
                break
        if hit:
            st["province"] = hit.get("pro_en", "")
            st["province_th"] = hit.get("pro_th", "")
            st["amphoe"] = hit.get("amp_th", "")
            st["tambon"] = hit.get("tam_en", "")
            st["tambon_th"] = hit.get("tam_th", "")
        else:
            missing.append(st["name"])
            st["province"] = st["province_th"] = st["amphoe"] = st["tambon"] = st["tambon_th"] = ""

    stations_path = OUT_DIR / "stations.json"
    with open(stations_path, "w", encoding="utf-8") as fh:
        json.dump(stations, fh, ensure_ascii=False, indent=1)
    print(f"Wrote {stations_path} ({len(stations)} stations)")
    if missing:
        print(f"WARNING: {len(missing)} stations matched no tambon: {missing}")
    else:
        print("All 44 stations matched a tambon.")


if __name__ == "__main__":
    main()
