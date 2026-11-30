"""Download every raw file used by the project into data/raw/.

    python src/fetch_data.py            # skip files that already exist
    python src/fetch_data.py --force    # re-download everything

Sources
- Ember India subnational electricity data (CC-BY-4.0)
  https://ember-energy.org/data/india-electricity-data
- Open-Meteo Historical Weather API, ERA5 reanalysis (CC-BY-4.0)
  https://open-meteo.com/en/docs/historical-weather-api
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
WEATHER_RAW = RAW / "weather"
SITES = ROOT / "data" / "external" / "weather_sites.csv"
MANIFEST = RAW / "_manifest.json"

EMBER_BASE = "https://files.ember-energy.org/public-downloads/"
EMBER_FILES = {
    "india_monthly_full_release_long_format.csv": EMBER_BASE + "india_monthly_full_release_long_format.csv",
    "india_yearly_full_release_long_format.csv": EMBER_BASE + "india_yearly_full_release_long_format.csv",
    "ember_subnational_data_methodology.pdf": EMBER_BASE + "ember_subnational_data_methodology.pdf",
    # optional: country-level context
    "release_generation_monthly_global.csv": EMBER_BASE + "generation/outputs/release_generation_monthly_global.csv",
}

OPEN_METEO = "https://archive-api.open-meteo.com/v1/archive"
DAILY_VARS = ["shortwave_radiation_sum", "sunshine_duration", "wind_speed_10m_max",
              "temperature_2m_mean", "precipitation_sum"]
START_DATE = "2019-01-01"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, out: Path, params: dict | None = None, force: bool = False) -> dict:
    if out.exists() and not force:
        print(f"  exists, skipping: {out.relative_to(ROOT)}")
        status = "existing"
    else:
        for attempt in range(1, 5):  # retry transient timeouts / 5xx / 429
            try:
                r = requests.get(url, params=params, timeout=60)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                r.raise_for_status()
                break
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
                if attempt == 4:
                    raise
                wait = 5 * attempt
                print(f"  attempt {attempt} failed ({e.__class__.__name__}); retrying in {wait}s")
                time.sleep(wait)
        out.write_bytes(r.content)
        print(f"  downloaded {len(r.content)/1e6:.2f} MB -> {out.relative_to(ROOT)}")
        status = "downloaded"
    full_url = requests.Request("GET", url, params=params).prepare().url
    return {"file": str(out.relative_to(ROOT)), "url": full_url, "status": status,
            "bytes": out.stat().st_size, "sha256": sha256(out),
            "modified_utc": datetime.fromtimestamp(out.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")}


def last_ember_month(monthly_csv: Path) -> str:
    """Last day of the last month present in the Ember monthly file (YYYY-MM-DD)."""
    with open(monthly_csv, newline="") as f:
        reader = csv.DictReader(f)
        last = max(row["Date"] for row in reader)
    import calendar
    y, m, _ = map(int, last.split("-"))
    return f"{y:04d}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"


def slug(state: str) -> str:
    return state.lower().replace(" ", "_").replace("&", "and")


def main(force: bool = False) -> list[dict]:
    RAW.mkdir(parents=True, exist_ok=True)
    WEATHER_RAW.mkdir(parents=True, exist_ok=True)
    manifest = []

    print("Ember files")
    for name, url in EMBER_FILES.items():
        manifest.append(download(url, RAW / name, force=force))

    end_date = last_ember_month(RAW / "india_monthly_full_release_long_format.csv")
    print(f"Weather: {START_DATE} to {end_date} (aligned to last Ember month)")
    with open(SITES, newline="") as f:
        sites = list(csv.DictReader(f))
    for site in sites:
        out = WEATHER_RAW / f"{slug(site['state'])}.csv"
        params = {"latitude": site["lat"], "longitude": site["lon"],
                  "start_date": START_DATE, "end_date": end_date,
                  "daily": ",".join(DAILY_VARS), "timezone": "Asia/Kolkata", "format": "csv"}
        existed = out.exists() and not force
        entry = download(OPEN_METEO, out, params=params, force=force)
        entry["state"], entry["site"] = site["state"], site["site"]
        manifest.append(entry)
        if not existed:
            time.sleep(1)  # be polite to the free API

    MANIFEST.write_text(json.dumps({"generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                    "files": manifest}, indent=2))
    print(f"Manifest written: {MANIFEST.relative_to(ROOT)}")
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    main(force=ap.parse_args().force)
    sys.exit(0)
