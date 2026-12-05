"""health.py - print the load balancer's view of each backend VM (HW8 tool, reused).

  python3 health.py          -> 1794780000.123 hw10-web-a=HEALTHY hw10-web-b=HEALTHY
  python3 health.py --watch  -> repeat every 2 s (used by failover_test.sh to log changes)
Uses `gcloud compute backend-services get-health $BACKEND_SERVICE --region $REGION` (default hw10-bs).
"""
import json
import os
import subprocess
import sys
import time

CMD = ["gcloud", "--project=" + os.environ.get("PROJECT_ID", "cedar-pottery-508921-u1"), "compute",
       "backend-services", "get-health", os.environ.get("BACKEND_SERVICE", "hw10-bs"),
       "--region=" + os.environ.get("REGION", "us-central1"), "--format=json"]


def states():
    out = subprocess.run(CMD, capture_output=True, text=True).stdout
    try:
        data = json.loads(out or "[]")
    except ValueError:
        return {}
    res = {}
    for backend in data:
        for h in backend.get("status", {}).get("healthStatus", []):
            res[h.get("instance", "?").split("/")[-1]] = h.get("healthState", "UNKNOWN")
    return dict(sorted(res.items()))


def line():
    t = time.time()
    s = states()
    return f"{t:.3f} " + " ".join(f"{k}={v}" for k, v in s.items()), s


if __name__ == "__main__":
    if "--watch" in sys.argv:
        while True:
            print(line()[0], flush=True)
            time.sleep(2)
    else:
        print(line()[0])
