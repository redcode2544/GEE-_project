"""Central configuration: dataset IDs, region, visualization, blending.

All GEE dataset IDs below were verified live against the official
Earth Engine Data Catalog on 2026-07-06 (see README "แหล่งข้อมูล").
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"

# --- Earth Engine auth ---------------------------------------------------
# Google Cloud project registered for Earth Engine (noncommercial tier is fine).
# Set via environment variable EE_PROJECT, or put the project id (one line)
# in data/ee_project.txt so it persists across shells.
EE_PROJECT = os.environ.get("EE_PROJECT", "").strip()
_project_file = Path(__file__).resolve().parent.parent / "data" / "ee_project.txt"
if not EE_PROJECT and _project_file.exists():
    EE_PROJECT = _project_file.read_text(encoding="utf-8").strip()
# Optional service-account auth (leave empty to use cached `earthengine authenticate`)
EE_SERVICE_ACCOUNT = os.environ.get("EE_SERVICE_ACCOUNT", "").strip()
EE_KEY_FILE = os.environ.get("EE_KEY_FILE", "").strip()

# --- Region of interest ---------------------------------------------------
# Bounding box that covers all 44 stations with margin (lon_min, lat_min, lon_max, lat_max)
REGION_BBOX = [96.8, 13.8, 102.2, 21.0]

# --- GEE datasets (verified 2026-07-06) -----------------------------------
GSMAP = "JAXA/GPM_L3/GSMaP/v8/operational"          # observed rain, hourly, 0.1 deg
GSMAP_BAND = "hourlyPrecipRateGC"                    # gauge-calibrated mm/hr
IMERG = "NASA/GPM_L3/IMERG_V07"                      # observed rain, 30-min (Late run)
IMERG_BAND = "precipitation"                          # mm/hr
GFS = "NOAA/GFS0P25"                                  # forecast, 0.25 deg, 4 runs/day
ECMWF_NRT = "ECMWF/NRT_FORECAST/IFS/OPER"             # forecast, 0.25 deg, 2 runs/day
CHIRPS = "UCSB-CHG/CHIRPS/DAILY"                      # climatology, 0.05 deg
GAUL_L1 = "FAO/GAUL_SIMPLIFIED_500m/2015/level1"      # province outlines for GIF frames

GSMAP_SCALE = 11132     # m (~0.1 deg)
GFS_SCALE = 27830       # m (~0.25 deg)
CHIRPS_SCALE = 5566     # m (~0.05 deg)

# Forecast horizon and step
FORECAST_HOURS = 72
FORECAST_STEP = 3                       # hours per frame / series bin
FORECAST_STEPS = list(range(FORECAST_STEP, FORECAST_HOURS + 1, FORECAST_STEP))  # 3..72

# Observed animation window
OBSERVED_HOURS = 24

# Multi-model blend weights (per research: ECMWF IFS generally highest skill).
# Keys must match the model keys produced by gee_stats.forecast_stations().
BLEND_WEIGHTS = {"ecmwf": 0.5, "gfs": 0.5}
DYNAMIC_BLEND_ENABLED = True

# Bias Correction
ENABLE_BIAS_CORRECTION = True
CALIBRATION_METHOD = "hybrid"

# --- Visualization --------------------------------------------------------
# Rain palette (mm per 3h for forecast frames, mm/hr for observed frames)
RAIN_PALETTE = [
    "#87CEFA", "#00BFFF", "#1E90FF", "#00FF7F", "#32CD32",
    "#FFFF00", "#FFA500", "#FF4500", "#FF0000", "#C71585",
]
RAIN_VIS_OBS = {"min": 0.2, "max": 20, "palette": RAIN_PALETTE}     # mm/hr
RAIN_VIS_FC = {"min": 0.5, "max": 30, "palette": RAIN_PALETTE}      # mm/3h
DEFAULT_RAIN_MIN_MM = 10.0   # hide rain below this on map layers (UI default)
CLOUD_VIS = {"min": 0, "max": 100, "palette": ["#000000", "#FFFFFF"]}
CLOUD_MASK_THRESHOLD = 20   # hide cloud cover below this %

# GIF export (width x height x frames must stay <= 6,553,600 px)
VIDEO_DIMENSIONS = 480
VIDEO_FPS = 4

# --- Cache TTLs (seconds) --------------------------------------------------
TTL_FRAMES = 30 * 60
TTL_STATIONS = 30 * 60
TTL_VIDEO = 60 * 60

# --- Open-Meteo ------------------------------------------------------------
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_MODELS = ["best_match", "ecmwf_ifs025", "gfs_global"]
OPEN_METEO_HOURLY = [
    "precipitation", "precipitation_probability", "cloud_cover",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
]

# Provinces used when filtering tambon boundaries (GADM NAME_1 spellings)
PROVINCES = [
    "Chiang Mai", "Chiang Rai", "Mae Hong Son", "Nan", "Phrae",
    "Lampang", "Lamphun", "Phayao", "Tak", "Kamphaeng Phet",
    "Phetchabun", "Kanchanaburi", "Uttaradit",
]
