"""Smoke test for FastAPI endpoints.

Run this while the server is running to check if the main endpoints
are alive and returning valid structures.
"""
import httpx
import sys

BASE_URL = "http://localhost:8000"

def run_tests():
    print("Running Smoke Tests...")
    
    endpoints = [
        "/api/health",
        "/api/stations",
        "/api/station/s01/series",
        "/api/archive/status",
        "/api/calibration/status",
        "/api/blend/weights",
        "/api/models/status"
    ]
    
    all_passed = True
    
    with httpx.Client(timeout=30) as client:
        for ep in endpoints:
            try:
                print(f"Testing {ep} ... ", end="")
                r = client.get(f"{BASE_URL}{ep}")
                if r.status_code == 200:
                    data = r.json()
                    if isinstance(data, dict) and "error" in data and data["error"]:
                        print(f"FAILED (Returned error: {data['error']})")
                        all_passed = False
                    else:
                        print("OK")
                else:
                    print(f"FAILED (HTTP {r.status_code})")
                    all_passed = False
            except Exception as e:
                print(f"FAILED (Exception: {e})")
                all_passed = False
                
    if all_passed:
        print("\nAll smoke tests PASSED.")
        sys.exit(0)
    else:
        print("\nSome smoke tests FAILED.")
        sys.exit(1)

if __name__ == "__main__":
    run_tests()
