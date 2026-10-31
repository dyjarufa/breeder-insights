"""Fixed queries behind the agent and the interface. Code calculates; the model only explains."""

import duckdb
import pandas as pd

from pipeline.config import DB_PATH
from pipeline.harvest import overall_progress

DROUGHT_COLUMNS = """trial_id, state, county, pollination_date, pollination_week,
    usdm_at_pollination, usdm_worst_in_window, drought_status, dq_status, dq_notes"""
HARVEST_COLUMNS = """trial_id, state, planting_date, harvest_date, days_to_harvest,
    usda_week, usda_pct, usda_status, dq_status, dq_notes"""
FORECAST_COLUMNS = """trial_id, state, maturity_zone, planting_date, days_since_planting,
    expected_harvest, window_start, window_end, forecast_status, forecast_priority,
    usda_pct, forecast_basis, dq_status, dq_notes"""

SOURCE_TRIALS = "GDM trial file"
SOURCE_USDM = "U.S. Drought Monitor weekly maps"
SOURCE_USDA = "USDA NASS Crop Progress, corn grain percent harvested by state"

LIMIT_DROUGHT = (
    "The Drought Monitor is a broad map, not a field reading, and pollination is planting "
    "plus 70 days. The result shows risk, not confirmed damage."
)
LIMIT_HARVEST = (
    "USDA values close each week and average a whole state. Each state has 1 to 4 trials, so "
    "one trial moves its gap by 25 to 100 points. Trials are not a sample of commercial fields."
)
LIMIT_FORECAST = (
    "Based on one season and on harvested trials, the earliest of the season, so dates lean "
    "early. A date already past means probably ready now. The window is a reference margin, "
    "not a confidence interval. Harvest dates also reflect logistics, not only readiness."
)


def data_dates(db_path=DB_PATH):
    row = _read("SELECT * FROM run_info", db_path=db_path).iloc[0]
    return {
        "as_of": _date(row["as_of"]),
        "usda_latest_week": _date(row["usda_latest_week"]),
        "usdm_latest_map": _date(row["usdm_latest_map"]),
    }


def get_trial(trial_id, db_path=DB_PATH):
    rows = _read("SELECT * FROM trial_insights WHERE trial_id = ?", [trial_id], db_path)
    if rows.empty:
        return _report([], [SOURCE_TRIALS], db_path, error=f"Trial {trial_id} does not exist.")
    return _report(rows, [SOURCE_TRIALS, SOURCE_USDM, SOURCE_USDA], db_path)


def drought_report(status=None, state=None, db_path=DB_PATH):
    state = _state_code(state)
    if error := _unknown_state(state, db_path):
        return _report([], [SOURCE_TRIALS], db_path, error=error)
    sql = f"SELECT {DROUGHT_COLUMNS} FROM trial_insights"
    rows = _read(*_filtered(sql, {"drought_status": status, "state": state}), db_path)
    return _report(rows, [SOURCE_TRIALS, SOURCE_USDM], db_path, limitation=LIMIT_DROUGHT)


def harvest_report(state=None, db_path=DB_PATH):
    state = _state_code(state)
    if error := _unknown_state(state, db_path):
        return _report([], [SOURCE_TRIALS], db_path, error=error)
    sql = f"SELECT {HARVEST_COLUMNS} FROM trial_insights WHERE usda_status <> 'not analyzed'"
    rows = _read(*_filtered(sql, {"state": state}), db_path)
    states = _read(*_filtered("SELECT * FROM state_harvest", {"state": state}), db_path)
    return _report(
        rows,
        [SOURCE_TRIALS, SOURCE_USDA],
        db_path,
        limitation=LIMIT_HARVEST,
        overall=overall_progress(_read("SELECT * FROM state_harvest", db_path=db_path)),
        states=_records(states),
    )


def forecast_report(status=None, state=None, db_path=DB_PATH):
    state = _state_code(state)
    if error := _unknown_state(state, db_path):
        return _report([], [SOURCE_TRIALS], db_path, error=error)
    sql = f"""SELECT {FORECAST_COLUMNS} FROM trial_insights
        WHERE forecast_status NOT IN ('harvested', 'not analyzed')"""
    filters = {"forecast_status": status, "state": state}
    sql, params = _filtered(sql, filters)
    rows = _read(f"{sql} ORDER BY forecast_priority NULLS LAST, expected_harvest", params, db_path)
    return _report(rows, [SOURCE_TRIALS, SOURCE_USDA], db_path, limitation=LIMIT_FORECAST)


def all_trials(db_path=DB_PATH):
    return _read("SELECT * FROM trial_insights ORDER BY trial_id", db_path=db_path)


def state_table(db_path=DB_PATH):
    return _read("SELECT * FROM state_harvest ORDER BY gap_points DESC", db_path=db_path)


def overall(db_path=DB_PATH):
    return overall_progress(_read("SELECT * FROM state_harvest", db_path=db_path))


def _state_code(state):
    return state.strip().upper() if state else None


def _unknown_state(state, db_path):
    """Keep a misspelled state from reading as "no trials there"."""
    if state is None:
        return None
    rows = _read("SELECT DISTINCT state FROM trial_insights WHERE state IS NOT NULL", db_path=db_path)
    known = sorted(rows["state"])
    return None if state in known else f"No trials in state {state}. States with trials: {known}."


def _filtered(sql, filters):
    """Add bound filters. Column names come from this file, values never enter the SQL text."""
    conditions = [f"{column} = ?" for column, value in filters.items() if value is not None]
    params = [value for value in filters.values() if value is not None]
    if not conditions:
        return sql, params
    joiner = " AND " if "WHERE" in sql else " WHERE "
    return sql + joiner + " AND ".join(conditions), params


def _report(rows, sources, db_path, limitation=None, error=None, **extra):
    report = {
        **data_dates(db_path),
        "sources": sources,
        "row_count": len(rows),
        "rows": rows if isinstance(rows, list) else _records(rows),
    }
    if limitation:
        report["limitation"] = limitation
    if error:
        report["error"] = error
    return report | extra


def _read(sql, params=None, db_path=DB_PATH):
    with duckdb.connect(str(db_path), read_only=True) as db:
        return db.execute(sql, params or []).df()


def _records(df):
    """Turn rows into plain JSON values for the model and the chat table."""
    records = []
    for row in df.to_dict("records"):
        records.append({key: _plain(value) for key, value in row.items()})
    return records


def _plain(value):
    if value is None or value is pd.NA or pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return _date(value)
    return value.item() if hasattr(value, "item") else value


def _date(value):
    return None if pd.isna(value) else value.date().isoformat()
