"""Send demo traffic to PitchBook so the dashboards and logs have data.

Mix of requests:  normal bookings and lookups (200/201), double bookings (409),
invalid bookings (400), unknown ids (404), crashes (500) and slow requests (2-3 s).

Run:  python scripts/generate_traffic.py          -> 120 seconds
      python scripts/generate_traffic.py 300      -> 300 seconds
Uses only the Python standard library.
"""
import json
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

API = "http://localhost:8080"
TEAMS = ["Lions", "Eagles", "Falcons", "Tigers", "Wolves", "Sharks"]


def send(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status
    except urllib.error.HTTPError as err:
        return err.code
    except urllib.error.URLError:
        sys.exit(f"Cannot reach {API}. Start the stack first: docker compose up -d --build")


def random_booking():
    day = (date.today() + timedelta(days=random.randint(0, 2))).isoformat()
    return {"pitch": random.choice(["P1", "P2", "P3"]), "day": day,
            "hour": random.randint(16, 23), "team": random.choice(TEAMS)}


def main():
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    stop_at = time.time() + seconds
    seen = {}
    print(f"Sending traffic to {API} for {seconds}s (Ctrl+C to stop)")
    while time.time() < stop_at:
        r = random.random()
        if r < 0.40:
            code = send("POST", "/bookings", random_booking())         # 201, or 409 if slot taken
        elif r < 0.60:
            code = send("GET", "/pitches")
        elif r < 0.72:
            code = send("GET", f"/bookings/{random.randint(1, 80)}")   # 200 or 404
        elif r < 0.78:
            code = send("DELETE", f"/bookings/{random.randint(1, 80)}")
        elif r < 0.85:
            code = send("POST", "/bookings", {"pitch": "P9", "hour": 9})  # 400
        elif r < 0.93:
            code = send("GET", "/pitches?crash=1")                     # 500
        else:
            code = send("GET", f"/pitches?slow={random.choice([2, 3])}")  # slow
        seen[code] = seen.get(code, 0) + 1
        print(f"\rresponses by status: {dict(sorted(seen.items()))}", end="", flush=True)
        time.sleep(0.15)
    print("\nFinished.")


if __name__ == "__main__":
    main()
