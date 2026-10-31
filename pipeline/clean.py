"""Turn the raw trial file into the `trials` table.

No row disappears silently. Each trial ends with a `dq_status`:
  ok         used as is
  corrected  an obvious error was fixed
  warning    used, but a breeder should check it
  excluded   kept visible, left out of the analyses
"""

import pandas as pd

from pipeline.config import HARVEST_OUTLIER_DAYS, MAX_PLAUSIBLE_DAYS, POLLINATION_DAYS

SEVERITY = {"ok": 0, "corrected": 1, "warning": 2, "excluded": 3}
GRAIN_HARVESTED = "CORN, GRAIN - PROGRESS, MEASURED IN PCT HARVESTED"
MISSING_HARVEST_NOTE = "harvest date is probably missing"


def clean_usda_harvest(raw, as_of):
    """Keep one grain harvest value per state and week. Silage is a different statistic."""
    df = raw[raw["short_desc"] == GRAIN_HARVESTED].copy()
    if df.empty:
        raise ValueError("USDA returned no grain harvest data")

    df["week_ending"] = pd.to_datetime(df["week_ending"])
    # January reports close the previous season. `load_time` is the real publication date:
    # Monday reports move to Tuesday on holidays, and later data would change a past result.
    published = pd.to_datetime(df["load_time"]).dt.normalize() <= pd.Timestamp(as_of)
    df = df[(df["week_ending"].dt.month >= 3) & published]
    df["pct_harvested"] = pd.to_numeric(df["Value"])

    if df.duplicated(["state_alpha", "week_ending"]).any():
        raise ValueError("USDA returned more than one value for a state and week")
    if not df["pct_harvested"].between(0, 100).all():
        raise ValueError("USDA returned a percentage outside 0-100")

    df = df.rename(columns={"state_alpha": "state"})
    columns = ["state", "week_ending", "pct_harvested", "load_time"]
    return df[columns].sort_values(["state", "week_ending"]).reset_index(drop=True)


def clean_trials(raw, lookup, as_of):
    """`lookup(lat, lon)` returns {state, county, county_fips}, or None outside the US."""
    df = raw.copy()
    df["planting_date"] = pd.to_datetime(df["planting_date"], format="%m/%d/%Y")
    df["harvest_date"] = pd.to_datetime(df["harvest_date"], format="%m/%d/%Y")
    df["dq_status"] = "ok"
    df["dq_notes"] = [[] for _ in range(len(df))]

    df = _remove_duplicates(df)
    _fix_swapped_coordinates(df)
    df = _add_location(df, lookup)
    _hide_future_harvests(df, as_of)
    _add_derived_columns(df, as_of)

    valid_zone = df["maturity_zone"].between(1, 10)
    shared_coordinates = df.duplicated(["latitude", "longitude"], keep=False)
    _flag(df, df["state"].isna(), "excluded", "coordinates are outside the US")
    _flag(df, ~valid_zone, "excluded", "maturity zone is not 1-10")
    _flag(df, ~valid_zone & shared_coordinates, "excluded", "coordinates repeat another trial")

    _flag(df, df["days_to_harvest"] < 0, "excluded", "harvest date is before planting date")

    missing_date = ~df["harvested"] & (df["days_since_planting"] > MAX_PLAUSIBLE_DAYS)
    _flag(df, missing_date, "warning", MISSING_HARVEST_NOTE)

    zone_median = df.groupby("maturity_zone")["days_to_harvest"].transform("median")
    outlier = (df["days_to_harvest"] - zone_median).abs() > HARVEST_OUTLIER_DAYS
    _flag(df, outlier, "warning", "days to harvest far from the zone median")

    df["dq_notes"] = df["dq_notes"].map("; ".join)
    return df.sort_values("trial_id").reset_index(drop=True)


def _flag(df, mask, status, note):
    for i in df.index[mask]:
        df.at[i, "dq_notes"] = df.at[i, "dq_notes"] + [note]
        if SEVERITY[status] > SEVERITY[df.at[i, "dq_status"]]:
            df.at[i, "dq_status"] = status


def _remove_duplicates(df):
    columns = df.columns.drop(["dq_status", "dq_notes"]).tolist()
    repeated = df.duplicated(columns)
    removed_ids = df.loc[repeated, "trial_id"]
    df = df[~repeated].reset_index(drop=True)

    conflicts = df.loc[df["trial_id"].duplicated(), "trial_id"].tolist()
    if conflicts:
        raise ValueError(f"Rows disagree for trial_id: {conflicts}")

    _flag(df, df["trial_id"].isin(removed_ids), "corrected", "duplicate row removed")
    return df


def _fix_swapped_coordinates(df):
    # In the US, latitude is always positive and longitude always negative.
    swapped = (df["latitude"] < 0) & (df["longitude"] > 0)
    df.loc[swapped, ["latitude", "longitude"]] = df.loc[swapped, ["longitude", "latitude"]].values
    _flag(df, swapped, "corrected", "latitude and longitude were swapped")


def _add_location(df, lookup):
    places = [lookup(lat, lon) or {} for lat, lon in zip(df["latitude"], df["longitude"])]
    location = pd.DataFrame(places, columns=["state", "county", "county_fips"], index=df.index)
    return df.join(location)


def _hide_future_harvests(df, as_of):
    future = df["harvest_date"] > pd.Timestamp(as_of)
    df.loc[future, "harvest_date"] = pd.NaT
    _flag(df, future, "warning", "harvest date is after the as-of date")


def _add_derived_columns(df, as_of):
    df["harvested"] = df["harvest_date"].notna()
    df["relative_maturity"] = (75 + 5 * df["maturity_zone"]).where(df["maturity_zone"].between(1, 10))
    df["pollination_date"] = df["planting_date"] + pd.Timedelta(days=POLLINATION_DAYS)
    df["days_to_harvest"] = (df["harvest_date"] - df["planting_date"]).dt.days
    df["days_since_planting"] = (pd.Timestamp(as_of) - df["planting_date"]).dt.days
