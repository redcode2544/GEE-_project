"""Script to manually trigger a forecast archive."""
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import config
import gee_service as gs
import gee_stats
import forecast_archive
import main

if __name__ == "__main__":
    print("Initializing Earth Engine...")
    if not gs.init_ee():
        print("Error: Could not initialize Earth Engine.")
        sys.exit(1)
        
    print("Fetching forecast data...")
    try:
        fc_data = gee_stats.forecast_station_series(main.STATIONS, force=True)
        print(f"Data fetched successfully. GFS run: {fc_data.get('gfs_run')}")
        
        saved = forecast_archive.save_snapshot(fc_data)
        if saved:
            print("Success! New snapshot saved to archive.")
        else:
            print("No new data to save. This forecast run was already archived.")
            
    except Exception as e:
        print(f"Error occurred: {e}")
        sys.exit(1)
