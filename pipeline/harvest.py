"""Compare trial harvests with the USDA harvest progress of their state."""

import pandas as pd

FINISHED_PCT = 100
WEEK_DAYS = 7
COMPARISON_COLUMNS = ["usda_week", "usda_pct", "usda_status"]


def add_usda_comparison(trials, usda):
    """Add the state percentage for the harvest week, or the latest one if not harvested."""
    reports = {state: weeks for state, weeks in usda.groupby("state")}
    empty = usda.iloc[0:0]
    newest_week = usda["week_ending"].max()

    results = [
        _compare(trial, reports.get(trial.state, empty), newest_week)
        for trial in trials.itertuples()
    ]
    df = trials.copy()
    comparison = pd.DataFrame(results, columns=COMPARISON_COLUMNS, index=df.index)
    df["usda_week"] = pd.to_datetime(comparison["usda_week"])
    df["usda_pct"] = pd.to_numeric(comparison["usda_pct"])
    df["usda_status"] = comparison["usda_status"]
    return df


def state_progress(trials, usda):
    """Compare the share of trials harvested with USDA, on the date of the latest report."""
    latest = usda.sort_values("week_ending").groupby("state").tail(1)
    df = trials[trials["dq_status"] != "excluded"].merge(latest, on="state", how="left")
    # A state with no report yet has no date to compare on, so every harvest counts.
    cutoff = df["week_ending"].fillna(df["harvest_date"])
    df["harvested_by_report"] = df["harvest_date"] <= cutoff

    states = df.groupby("state", as_index=False).agg(
        trials=("trial_id", "size"),
        trials_harvested=("harvested_by_report", "sum"),
        usda_week=("week_ending", "first"),
        usda_pct=("pct_harvested", "first"),
    )
    states["pct_trials_harvested"] = (100 * states["trials_harvested"] / states["trials"]).round()
    states["gap_points"] = states["pct_trials_harvested"] - states["usda_pct"]
    return states


def overall_progress(states):
    """Weight USDA by trials per state, so both sides cover the same places.

    Not harvested trials stay in, otherwise only the earliest harvests would be compared.
    """
    compared = states.dropna(subset=["usda_pct"])
    if compared.empty:
        return None
    trials = compared["trials"].sum()
    harvested = compared["trials_harvested"].sum()
    return {
        "trials": int(trials),
        "trials_harvested": int(harvested),
        "pct_trials_harvested": round(float(100 * harvested / trials), 1),
        "usda_pct": round(float((compared["usda_pct"] * compared["trials"]).sum() / trials), 1),
    }


def _compare(trial, weeks, newest_week):
    if trial.dq_status == "excluded":
        return None, None, "not analyzed"
    if weeks.empty:
        return None, None, "no report"

    latest = weeks.iloc[-1]
    if pd.isna(trial.harvest_date):
        return latest["week_ending"], latest["pct_harvested"], "latest report"

    next_reports = weeks[weeks["week_ending"] >= trial.harvest_date]
    if next_reports.empty:
        # A state behind the newest week stopped reporting, sometimes below 100% (GA, SC).
        if latest["pct_harvested"] == FINISHED_PCT or latest["week_ending"] < newest_week:
            return latest["week_ending"], latest["pct_harvested"], "state finished"
        return None, None, "report pending"

    week = next_reports.iloc[0]
    if (week["week_ending"] - trial.harvest_date).days >= WEEK_DAYS:
        return None, None, "no report that week"
    return week["week_ending"], week["pct_harvested"], "harvest week"
