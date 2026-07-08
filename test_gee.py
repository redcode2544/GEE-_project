import ee
import os
import sys

# setup path
sys.path.append(os.path.abspath('backend'))
import config
import gee_service as gs

# Revert _run_image to original
def orig_run_image(run_ic, forecast_hour):
    return run_ic.filter(ee.Filter.eq("forecast_hours", forecast_hour)).first()
gs._run_image = orig_run_image

def safe_ecmwf_precip_3h(run_ic, forecast_hour: int):
    band = "total_precipitation_sfc"
    dummy = ee.Image.constant(0).mask(0).rename(band)
    
    def get_img(f_hr):
        filtered = run_ic.filter(ee.Filter.eq("forecast_hours", f_hr))
        return ee.Image(ee.Algorithms.If(filtered.size().gt(0), filtered.first(), dummy)).select(band)
        
    cur = get_img(forecast_hour)
    if forecast_hour <= config.FORECAST_STEP:
        return cur.multiply(1000).max(0)
    prev = get_img(forecast_hour - config.FORECAST_STEP)
    return cur.subtract(prev).multiply(1000).max(0)
    
gs.ecmwf_precip_3h = safe_ecmwf_precip_3h

gs.init_ee()

try:
    gfs_ct, gfs_ic = gs.gfs_run()
    print("GFS Run CT:", gs._iso(gfs_ct))
except Exception as e:
    print("Failed to get GFS run", e)
    sys.exit(1)

for f in config.FORECAST_STEPS:
    try:
        # test cloud
        _ = gs.gfs_cloud(gfs_ic, f).getInfo()
        print(f"GFS cloud f={f} OK")
    except Exception as e:
        print(f"GFS cloud f={f} ERROR:", e)

    try:
        # test precip
        _ = gs.gfs_precip_3h(gfs_ic, f).getInfo()
        print(f"GFS precip f={f} OK")
    except Exception as e:
        print(f"GFS precip f={f} ERROR:", e)

try:
    ec_ct, ec_ic, ec_off = gs.ecmwf_run(align_to_ms=gfs_ct)
    print("ECMWF Run CT:", gs._iso(ec_ct), "offset:", ec_off)
    for f in config.FORECAST_STEPS:
        f_ec = f + ec_off
        if f_ec >= config.FORECAST_STEP:
            try:
                _ = gs.ecmwf_precip_3h(ec_ic, f_ec).getInfo()
                print(f"ECMWF precip f={f_ec} OK")
            except Exception as e:
                print(f"ECMWF precip f={f_ec} ERROR:", e)
except Exception as e:
    print("Failed or no ECMWF:", e)
