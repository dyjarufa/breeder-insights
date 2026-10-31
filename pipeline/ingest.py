import json
import os

import pandas as pd
import requests
from dotenv import load_dotenv

from pipeline.config import RAW_DIR, ROOT

FCC_AREA_URL = "https://geo.fcc.gov/api/census/area"
NASS_URL = "https://quickstats.nass.usda.gov/api/api_GET/"
USDM_URL = "https://droughtmonitor.unl.edu/data/json"

NASS_FILTERS = {
    "source_desc": "SURVEY",
    "sector_desc": "CROPS",
    "group_desc": "FIELD CROPS",
    "commodity_desc": "CORN",
    "statisticcat_desc": "PROGRESS",
    "unit_desc": "PCT HARVESTED",
    "domain_desc": "TOTAL",
    "agg_level_desc": "STATE",
}


def county_lookup(cache_path=RAW_DIR / "geocode.json"):
    """Return lookup(lat, lon). Answers are saved, so reruns do not call the API again."""
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}

    def lookup(lat, lon):
        key = f"{lat},{lon}"
        if key not in cache:
            params = {"lat": lat, "lon": lon, "format": "json"}
            response = requests.get(FCC_AREA_URL, params=params, timeout=30)
            response.raise_for_status()
            cache[key] = response.json()["results"]
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cache, indent=2))

        if not cache[key]:
            return None
        place = cache[key][0]
        return {
            "state": place["state_code"],
            "county": place["county_name"],
            "county_fips": place["county_fips"],
        }

    return lookup


def fetch_usda_harvest(as_of, raw_dir=RAW_DIR):
    """Return the raw USDA response. One saved file per as-of date keeps reruns identical."""
    path = raw_dir / f"usda_harvest_{as_of}.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_request_nass(as_of.year))
    return pd.read_csv(path)


def _request_nass(year):
    load_dotenv(ROOT / ".env")
    key = os.environ.get("NASS_API_KEY")
    if not key:
        raise RuntimeError("NASS_API_KEY is not set")

    params = {**NASS_FILTERS, "key": key, "year": year, "format": "csv"}
    # Errors stay generic because the exceptions from requests print the URL with the key.
    try:
        response = requests.get(NASS_URL, params=params, timeout=60)
    except requests.RequestException as error:
        raise RuntimeError(f"NASS request failed: {type(error).__name__}") from None
    if response.status_code != 200:
        raise RuntimeError(f"NASS request failed: {response.status_code} {response.text[:200]}")
    return response.text


def fetch_usdm_maps(map_dates, raw_dir=RAW_DIR / "usdm"):
    """Save the weekly drought map of each date. Maps already saved are not downloaded again."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    for map_date in map_dates:
        name = f"usdm_{map_date:%Y%m%d}.json"
        path = raw_dir / name
        if path.exists():
            continue
        response = requests.get(f"{USDM_URL}/{name}", timeout=120)
        response.raise_for_status()
        if response.json().get("type") != "FeatureCollection":
            raise ValueError(f"Unexpected USDM file: {name}")
        path.write_bytes(response.content)
