"""Script to manually trigger verification computation."""
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import verification

if __name__ == "__main__":
    print("Running verification against forecast archive...")
    try:
        res = verification.run_verification()
        if "error" in res:
            print(f"Error: {res['error']}")
        else:
            print(f"Success! Processed {res.get('stations_processed')} stations.")
            print("Metrics saved to data/verification/metrics.json")
    except Exception as e:
        print(f"Failed to run verification: {e}")
        sys.exit(1)
