"""Compare forecast options using only what was known at each past week.

Evidence for the choice in pipeline/forecast.py. Run after the pipeline:
    python -m scripts.compare_forecasts
"""

import duckdb
import numpy as np
import pandas as pd

from pipeline.clean import MISSING_HARVEST_NOTE
from pipeline.config import AS_OF, DB_PATH
from pipeline.forecast import _expected_date, _expected_days, leave_one_out

CUTOFFS = pd.date_range("2026-09-04", "2026-10-23", freq="7D")
OPTIONS = ["next_week", "zone", "usda", "usda_extrapolated", "mean_zone_usda"]


def state_reaches(weeks, target, extrapolate):
    """Return when a state reached `target`, using reports published so far."""
    if weeks.empty:
        return pd.NaT
    pct = weeks["pct_harvested"].values
    if pct[-1] >= target:
        days = weeks["week_ending"].map(pd.Timestamp.toordinal).astype(float).values
        return pd.Timestamp.fromordinal(int(np.interp(target, pct, days)))
    if not extrapolate or len(pct) < 3 or pct[-1] <= pct[-3]:
        return pd.NaT
    weekly_pace = (pct[-1] - pct[-3]) / 2
    return weeks["week_ending"].iloc[-1] + pd.Timedelta(days=7 * (target - pct[-1]) / weekly_pace)


def forecasts(trial, known, reports, cutoff):
    days = _expected_days(known, trial.maturity_zone)[0]
    zone = trial.planting_date + pd.Timedelta(days=float(days))
    # Only percentages already published at the cutoff.
    seen = known.merge(reports, left_on=["state", "usda_week"], right_on=["state", "week_ending"])
    target = seen["pct_harvested"].median()
    weeks = reports[reports["state"] == trial.state]

    reached = state_reaches(weeks, target, extrapolate=False)
    usda = zone if pd.isna(reached) else reached
    extrapolated = state_reaches(weeks, target, extrapolate=True)
    usda_extrapolated = zone if pd.isna(extrapolated) else extrapolated
    return {
        "next_week": cutoff + pd.Timedelta(days=7),
        "zone": zone,
        "usda": usda,
        "usda_extrapolated": usda_extrapolated,
        "mean_zone_usda": zone + (usda - zone) / 2,
    }


def window_coverage(trials, still_open_truth):
    """Count how often the harvest fell inside the window of each past week."""
    inside = outside = unknown = 0
    for cutoff in CUTOFFS:
        known = trials[trials["harvest_date"] <= cutoff]
        margin = pd.Timedelta(days=leave_one_out(known)["p80_days"])
        for trial in trials[~(trials["harvest_date"] <= cutoff)].itertuples():
            days = _expected_days(known, trial.maturity_zone)[0]
            expected = _expected_date(trial.planting_date, days)
            if pd.notna(trial.harvest_date):
                in_window = expected - margin <= trial.harvest_date <= expected + margin
                inside += in_window
                outside += not in_window
            elif expected + margin < still_open_truth:
                outside += 1
            else:
                unknown += 1
    return inside, outside, unknown


def final_window_coverage(trials):
    """Check the window of today on all trials, not only the harvested ones."""
    result = leave_one_out(trials[trials["harvested"]])
    still_open = trials[~trials["harvested"]]
    missed = result["trials"] - result["trials_within_margin"]
    missed_at_most = missed + (still_open["forecast_status"] == "overdue").sum()
    return result["trials_within_margin"], len(trials) - missed_at_most, len(trials)


def state_calendar_signal(trials, usda):
    """Rank correlation between the zone error and the date each state reached 50%."""
    harvested = trials[trials["harvested"]]
    rows = []
    for trial in harvested.itertuples():
        others = harvested.drop(trial.Index)
        days = _expected_days(others, trial.maturity_zone)[0]
        error = (trial.harvest_date - _expected_date(trial.planting_date, days)).days
        weeks = usda[usda["state"] == trial.state]
        if weeks["pct_harvested"].iloc[-1] >= 50:
            rows.append((error, state_reaches(weeks, 50, extrapolate=False).toordinal()))
    signal = pd.DataFrame(rows, columns=["error", "state_date"])
    return len(signal), round(signal["error"].rank().corr(signal["state_date"].rank()), 2)


def hindsight_test(trials, usda):
    """Leave-one-out with the whole season's curve. It sees the future, so it flatters USDA."""
    harvested = trials[trials["harvested"]]
    rows = []
    for trial in harvested.itertuples():
        others = harvested.drop(trial.Index)
        days = _expected_days(others, trial.maturity_zone)[0]
        zone = _expected_date(trial.planting_date, days)
        weeks = usda[usda["state"] == trial.state]
        reached = state_reaches(weeks, others["usda_pct"].median(), extrapolate=False)
        if pd.notna(reached):
            mean_date = zone + (reached - zone) / 2
            rows.append((abs((zone - trial.harvest_date).days), abs((mean_date - trial.harvest_date).days)))
    errors = pd.DataFrame(rows, columns=["zone", "mean_zone_usda"])
    return len(errors), round(errors["zone"].mean(), 1), round(errors["mean_zone_usda"].mean(), 1)


def main():
    with duckdb.connect(str(DB_PATH), read_only=True) as db:
        trials = db.execute("SELECT * FROM trial_insights WHERE dq_status <> 'excluded'").df()
        usda = db.execute("SELECT * FROM usda_harvest ORDER BY state, week_ending").df()

    trials = trials[~trials["dq_notes"].str.contains(MISSING_HARVEST_NOTE)]
    published = pd.to_datetime(usda["load_time"]).dt.normalize()
    still_open_truth = pd.Timestamp(AS_OF) + pd.Timedelta(days=1)

    rows = []
    for cutoff in CUTOFFS:
        known = trials[trials["harvest_date"] <= cutoff]
        reports = usda[published <= cutoff]
        next_day = cutoff + pd.Timedelta(days=1)
        for trial in trials[~(trials["harvest_date"] <= cutoff)].itertuples():
            still_open = pd.isna(trial.harvest_date)
            actual = still_open_truth if still_open else trial.harvest_date
            for option, date in forecasts(trial, known, reports, cutoff).items():
                signed = (max(date, next_day) - actual).days
                rows.append((cutoff, trial.trial_id, still_open, option, signed))

    scored = pd.DataFrame(rows, columns=["cutoff", "trial_id", "still_open", "option", "error"])
    scored["abs_error"] = scored["error"].abs()
    done = scored[~scored["still_open"]]

    print("Mean absolute error, harvested trials:")
    print(done.groupby("option")["abs_error"].mean().round(1).reindex(OPTIONS).to_string())
    print("\nSame, counting open trials as harvested tomorrow (a lower bound for them):")
    print(scored.groupby("option")["abs_error"].mean().round(1).reindex(OPTIONS).to_string())
    print("\nBy week, including open trials:")
    print(scored.pivot_table("abs_error", "cutoff", "option").round(1)[OPTIONS].to_string())
    print("\nMedian signed error, harvested trials (negative means too early):")
    print(done.groupby("option")["error"].median().reindex(OPTIONS).to_string())

    inside, outside, unknown = window_coverage(trials, still_open_truth)
    total = inside + outside + unknown
    print(f"\nWeekly window coverage: {inside / total:.0%} to {(inside + unknown) / total:.0%}")
    lowest, highest, total = final_window_coverage(trials)
    print(f"Window today: {lowest / total:.0%} to {highest / total:.0%}")
    count, correlation = state_calendar_signal(trials, usda)
    print(f"State calendar vs zone error: {count} trials, rank correlation {correlation}")
    count, zone, mean_zone_usda = hindsight_test(trials, usda)
    print(f"Hindsight test, {count} trials: zone {zone}, mean of zone and USDA {mean_zone_usda}")


if __name__ == "__main__":
    main()
