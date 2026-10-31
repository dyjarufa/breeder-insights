import argparse
import os
from datetime import date

import duckdb
import pandas as pd

from pipeline.clean import clean_trials, clean_usda_harvest
from pipeline.config import AS_OF, DB_PATH, TRIALS_CSV
from pipeline.drought import add_drought_summary, required_map_dates, trial_drought_weeks
from pipeline.forecast import add_forecast, add_priority, backtest
from pipeline.harvest import add_usda_comparison, overall_progress, state_progress
from pipeline.ingest import county_lookup, fetch_usda_harvest, fetch_usdm_maps


def save_table(name, rows, db_path=DB_PATH):
    with duckdb.connect(str(db_path)) as db:
        db.register("new_rows", rows)
        db.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM new_rows")


def publish_tables(tables, db_path=DB_PATH):
    """Build a new database and swap it in, so the app never reads a half-written run."""
    tmp_path = db_path.with_name(f"{db_path.stem}.tmp{db_path.suffix}")
    tmp_path.unlink(missing_ok=True)
    for name, rows in tables.items():
        save_table(name, rows, tmp_path)
    os.replace(tmp_path, db_path)


def main(as_of=AS_OF):
    # The USDA file saved for a date is never refreshed, so a future date would freeze old data.
    if as_of > date.today():
        raise ValueError(f"as_of {as_of} is in the future")

    raw = pd.read_csv(TRIALS_CSV)
    trials = clean_trials(raw, county_lookup(), as_of)
    harvest = clean_usda_harvest(fetch_usda_harvest(as_of), as_of)
    map_dates = required_map_dates(trials, as_of)
    fetch_usdm_maps(map_dates)
    drought_weeks = trial_drought_weeks(trials, as_of)
    insights = add_usda_comparison(add_drought_summary(trials, drought_weeks), harvest)
    insights = add_priority(add_forecast(insights, as_of))
    states = state_progress(trials, harvest)
    forecast_backtest = backtest(trials, as_of)
    run_info = pd.DataFrame(
        [
            {
                "as_of": pd.Timestamp(as_of),
                "usda_latest_week": harvest["week_ending"].max(),
                "usdm_latest_map": drought_weeks["map_date"].max(),
            }
        ]
    )

    publish_tables(
        {
            "trials": trials,
            "usda_harvest": harvest,
            "trial_drought": drought_weeks,
            "trial_insights": insights,
            "state_harvest": states,
            "forecast_backtest": forecast_backtest,
            "run_info": run_info,
        }
    )

    print(f"as of {as_of}")
    print(f"trials: {len(raw)} raw rows -> {len(trials)} trials")
    print(trials["dq_status"].value_counts().to_string())
    print(f"usda_harvest: {len(harvest)} rows, {harvest['state'].nunique()} states")
    print(f"usdm maps: {len(map_dates)}")
    print(f"trial_drought: {len(drought_weeks)} trial weeks")
    print(insights["drought_status"].value_counts().to_string())
    print(insights["usda_status"].value_counts().to_string())
    print(f"state_harvest: {len(states)} states")
    print(f"overall harvest: {overall_progress(states)}")
    print(insights["forecast_status"].value_counts().to_string())
    print(forecast_backtest.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild the tables as of one date.")
    parser.add_argument("--as-of", type=date.fromisoformat, default=AS_OF)
    main(parser.parse_args().as_of)
