"""Estimate when trials not harvested yet are ready, from the days other trials took.

Harvested trials are the earliest of the season, so a date already past means
"probably ready now", not that the trial was missed.
"""

import numpy as np
import pandas as pd

from pipeline.clean import MISSING_HARVEST_NOTE

# One trial is not a pattern for its zone.
MIN_ZONE_TRIALS = 2
# In the backtest, fewer harvests than this are only the earliest trials of the season.
MIN_FORECAST_TRIALS = 15
MIN_BACKTEST_TRIALS = 5
# A reference margin from harvested trials. Open trials make the real coverage lower.
WINDOW_QUANTILE = 0.8
BACKTEST_WEEKS = 8
NEXT_WEEK_DAYS = 7
MID_HARVEST_PCT = 50

FORECAST_COLUMNS = [
    "expected_harvest",
    "window_start",
    "window_end",
    "forecast_basis",
    "forecast_status",
]


def add_forecast(trials, as_of):
    history = _history(trials)
    margin = leave_one_out(history)["p80_days"] if len(history) >= MIN_FORECAST_TRIALS else None

    rows = [_forecast(trial, history, margin, as_of) for trial in trials.itertuples()]
    forecast = pd.DataFrame(rows, columns=FORECAST_COLUMNS, index=trials.index)
    df = trials.copy()
    for column in ["expected_harvest", "window_start", "window_end"]:
        df[column] = pd.to_datetime(forecast[column])
    df["forecast_basis"] = forecast["forecast_basis"]
    df["forecast_status"] = forecast["forecast_status"]
    return df


def add_priority(trials):
    """Rank open trials for a field check. A state past mid-harvest makes a delay stand out."""
    overdue = trials["forecast_status"] == "overdue"
    in_window = trials["forecast_status"] == "in window"
    busy_state = trials["usda_pct"] >= MID_HARVEST_PCT
    df = trials.copy()
    df["forecast_priority"] = pd.Series(pd.NA, index=df.index, dtype="Int64")
    df.loc[in_window, "forecast_priority"] = 3
    df.loc[overdue, "forecast_priority"] = 2
    df.loc[overdue & busy_state, "forecast_priority"] = 1
    return df


def leave_one_out(history):
    """Predict each harvested trial from the others. Optimistic: it uses the whole season."""
    errors = pd.Series(
        [
            abs(trial.days_to_harvest - _expected_days(history.drop(trial.Index), trial.maturity_zone)[0])
            for trial in history.itertuples()
        ]
    )
    margin = int(np.ceil(errors.quantile(WINDOW_QUANTILE)))
    return {
        "trials": len(errors),
        "mae_days": round(float(errors.mean()), 1),
        "p80_days": margin,
        "trials_within_margin": int((errors <= margin).sum()),
    }


def backtest(trials, as_of):
    """Forecast from past weeks, knowing only the harvests of that date.

    Errors cover harvested trials. The open ones, the hardest cases, have no answer yet.
    """
    history = _history(trials)
    still_open = (~trials["harvested"]) & (trials["dq_status"] != "excluded")
    cutoffs = pd.date_range(end=pd.Timestamp(as_of), periods=BACKTEST_WEEKS + 1, freq="7D")[:-1]

    rows = []
    for cutoff in cutoffs:
        known = history[history["harvest_date"] <= cutoff]
        later = history[history["harvest_date"] > cutoff]
        if len(known) < MIN_BACKTEST_TRIALS or later.empty:
            continue

        next_day = cutoff + pd.Timedelta(days=1)
        model_errors, next_week_errors = [], []
        for trial in later.itertuples():
            days = _expected_days(known, trial.maturity_zone)[0]
            expected = max(_expected_date(trial.planting_date, days), next_day)
            next_week = cutoff + pd.Timedelta(days=NEXT_WEEK_DAYS)
            model_errors.append(abs((expected - trial.harvest_date).days))
            next_week_errors.append(abs((next_week - trial.harvest_date).days))

        rows.append(
            {
                "cutoff": cutoff,
                "trials_known": len(known),
                "trials_scored": len(later),
                "trials_still_open": int(still_open.sum()),
                "mae_model_days": round(float(np.mean(model_errors)), 1),
                "mae_next_week_days": round(float(np.mean(next_week_errors)), 1),
            }
        )
    columns = [
        "cutoff",
        "trials_known",
        "trials_scored",
        "trials_still_open",
        "mae_model_days",
        "mae_next_week_days",
    ]
    return pd.DataFrame(rows, columns=columns)


def _forecast(trial, history, margin, as_of):
    if trial.dq_status == "excluded":
        return None, None, None, None, "not analyzed"
    if trial.harvested:
        return None, None, None, None, "harvested"
    if MISSING_HARVEST_NOTE in trial.dq_notes:
        return None, None, None, None, "check record"
    if margin is None:
        return None, None, None, None, "no history"

    days, basis = _expected_days(history, trial.maturity_zone)
    expected = _expected_date(trial.planting_date, days)
    start = expected - pd.Timedelta(days=margin)
    end = expected + pd.Timedelta(days=margin)
    return expected, start, end, basis, _status(pd.Timestamp(as_of), start, end)


def _status(as_of, start, end):
    if as_of < start:
        return "upcoming"
    return "overdue" if as_of > end else "in window"


def _expected_days(history, zone):
    same_zone = history.loc[history["maturity_zone"] == zone, "days_to_harvest"]
    if len(same_zone) >= MIN_ZONE_TRIALS:
        return same_zone.median(), "zone median"
    return history["days_to_harvest"].median(), "all trials median"


def _expected_date(planting_date, days):
    return (planting_date + pd.Timedelta(days=float(days))).normalize()


def _history(trials):
    return trials[trials["harvested"] & (trials["dq_status"] != "excluded")]
