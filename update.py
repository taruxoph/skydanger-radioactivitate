"""Fetch public uRADMonitor units once and write outdoor radiation stations to stations.json.

Credentials come only from the environment. Logs are public: print counts and field names, never values.
"""
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

URL = "https://data.uradmonitor.com/api/v1/devices"
OUTPUT = "stations.json"
MAX_AGE = 3 * 3600  # seconds since the unit's last upload
ATTRIBUTION = "Air quality data: uRADMonitor (https://www.uradmonitor.com), licensed under CC BY 4.0"


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def fetch():
    request = urllib.request.Request(URL, headers={
        "X-User-id": os.environ["URAD_USER_ID"].strip(),
        "X-User-hash": os.environ["URAD_USER_KEY"].strip(),
        "User-Agent": "skydanger-radioactivitate",
    })
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            sys.exit(f"HTTP {error.code}")
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt:
                sys.exit(f"Network error: {type(error).__name__}")
            time.sleep(20)


def station(unit, now):
    """Return the published record, or the reason the unit is left out."""
    if number(unit.get("placement")) != 1:
        return "not outdoor"
    if number(unit.get("mobile")) == 1:
        return "mobile"
    measured = number(unit.get("timelast"))
    if measured is None or not -600 <= now - measured <= MAX_AGE:
        return "stale"
    cpm = number(unit.get("avg_cpm"))
    if cpm is None:
        cpm = number(unit.get("last_cpm"))
    factor = number(unit.get("factor"))
    if cpm is None or factor is None or cpm <= 0 or factor <= 0:
        return "no dose"
    lat, lon = number(unit.get("latitude")), number(unit.get("longitude"))
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return "no position"
    return {
        "id": str(unit.get("id")),
        "city": unit.get("city") or None,
        "country": unit.get("country") or None,
        "lat": round(lat, 2),
        "lon": round(lon, 2),
        "usvh": round(cpm * factor, 3),
        "measured_at": int(measured),
    }


def main():
    units = fetch()
    if not isinstance(units, list):
        sys.exit(f"Unexpected response: {type(units).__name__} {sorted(units)[:10] if isinstance(units, dict) else ''}")
    now = time.time()
    radiation = [u for u in units if isinstance(u, dict) and ("last_cpm" in u or "avg_cpm" in u)]
    print("units", len(units), "with radiation", len(radiation))
    if radiation:
        print("fields", sorted(radiation[0]))
    stations, skipped = [], {}
    for unit in radiation:
        result = station(unit, now)
        if isinstance(result, dict):
            stations.append(result)
        else:
            skipped[result] = skipped.get(result, 0) + 1
    print("published", len(stations), "left out", skipped)
    if not stations:
        sys.exit("No stations; keeping the previous file")
    stations.sort(key=lambda item: item["id"])
    with open(OUTPUT, "w", encoding="utf-8") as file:
        json.dump({"version": 1, "generated_at": int(now), "unit": "µSv/h", "attribution": ATTRIBUTION,
                   "stations": stations}, file, ensure_ascii=False, indent=0)
        file.write("\n")


if __name__ == "__main__":
    main()
