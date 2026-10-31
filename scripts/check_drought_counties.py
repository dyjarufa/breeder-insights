"""Check the drought class at each trial against the official county statistics.

The class found at the point must cover part of its county that week. This shows the two
sources agree, not the condition of the field. Run after the pipeline:
    python -m scripts.check_drought_counties
"""

import duckdb
import pandas as pd
import requests

from pipeline.config import DB_PATH

STATS_URL = (
    "https://usdmdataservices.unl.edu/api/CountyStatistics/"
    "GetDroughtSeverityStatisticsByAreaPercent"
)
# Percent of the county in each class alone, not in that class or worse.
CATEGORICAL = 2


def county_weeks(fips, start, end):
    params = {
        "aoi": fips,
        "startdate": f"{start:%-m/%-d/%Y}",
        "enddate": f"{end:%-m/%-d/%Y}",
        "statisticsType": CATEGORICAL,
    }
    headers = {"Accept": "application/json"}
    response = requests.get(STATS_URL, params=params, headers=headers, timeout=60)
    response.raise_for_status()
    return {pd.Timestamp(week["mapDate"]): week for week in response.json()}


def main():
    query = """SELECT d.trial_id, d.map_date, d.usdm_class, t.county_fips
        FROM trial_drought d JOIN trial_insights t USING (trial_id)"""
    with duckdb.connect(str(DB_PATH), read_only=True) as db:
        rows = db.execute(query).df()

    mismatches = []
    for fips, weeks in rows.groupby("county_fips"):
        stats = county_weeks(fips, weeks["map_date"].min(), weeks["map_date"].max())
        for week in weeks.itertuples():
            share = stats.get(week.map_date, {}).get(week.usdm_class.lower(), 0)
            if share <= 0:
                mismatches.append((week.trial_id, week.map_date.date(), week.usdm_class))

    print(f"{len(rows) - len(mismatches)} of {len(rows)} trial weeks match the county statistics")
    for mismatch in mismatches:
        print("no match:", *mismatch)


if __name__ == "__main__":
    main()
