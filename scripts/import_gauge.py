"""Script to import ground-truth gauge data from CSV.

Expected format: station_id, datetime, rain_mm
Example: s01, 2026-07-01T00:00:00Z, 1.5
"""
import sys
import csv
import json
import datetime as dt
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import config
import main

GAUGE_DIR = config.DATA_DIR / "gauge"

def import_csv(csv_path: str):
    GAUGE_DIR.mkdir(parents=True, exist_ok=True)
    
    stations = {s["id"] for s in main.STATIONS}
    
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        
        # We need to map field names flexibly if they differ
        # Assuming standard names: station_id, datetime, rain_mm
        
        # Buffer to aggregate or just store as hourly
        records = {}
        
        for row in reader:
            sid = row.get("station_id")
            if sid not in stations:
                print(f"Warning: Unknown station '{sid}'. Skipping.")
                continue
                
            try:
                # Parse datetime
                dt_str = row.get("datetime")
                if not dt_str: continue
                # Basic ISO format parse
                dtime = dt.datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
                
                # Convert to UTC ISO string for standard storage
                utc_iso = dtime.astimezone(dt.timezone.utc).isoformat()
                
                rain = float(row.get("rain_mm", 0))
                
                if sid not in records:
                    records[sid] = {}
                    
                # Store (assuming unique per hour)
                records[sid][utc_iso] = rain
                
            except Exception as e:
                print(f"Error parsing row {row}: {e}")
                
    # Save to gauge data store (JSONL per station similar to historical)
    for sid, data in records.items():
        file_path = GAUGE_DIR / f"{sid}_hourly.jsonl"
        with open(file_path, "a", encoding="utf-8") as f:
            for time_key, val in sorted(data.items()):
                f.write(json.dumps({"time": time_key, "gauge_mmhr": val}) + "\n")
                
    print("Import completed successfully.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python import_gauge.py <path_to_csv>")
        sys.exit(1)
        
    csv_file = sys.argv[1]
    if not Path(csv_file).exists():
        print(f"File not found: {csv_file}")
        sys.exit(1)
        
    import_csv(csv_file)
