"""Find the Drought Monitor class at each trial around its pollination week."""

import json
from datetime import timedelta

import pandas as pd
from shapely.geometry import Point, shape

from pipeline.config import DROUGHT_WINDOW_WEEKS, RAW_DIR

# A map dated Tuesday is published on Thursday.
USDM_RELEASE_DAYS = 2

# Inside the US, a point outside every polygon has no drought class.
NO_CLASS = -1
FIRST_DROUGHT_CLASS = 1  # D0 means abnormally dry, not drought.

WEEK_COLUMNS = ["trial_id", "map_date", "week_offset", "dm_class", "usdm_class"]


def usdm_week(day):
    """Return the map that covers a day. Maps are dated Tuesday and last until next Monday."""
    return day - timedelta(days=(day.weekday() - 1) % 7)


def required_map_dates(trials, as_of):
    dates = {
        usdm_week(day) + timedelta(weeks=week)
        for day in _usable(trials)["pollination_date"].dt.date
        for week in _window()
    }
    return sorted(d for d in dates if _published(d, as_of))


def load_map(path):
    features = json.loads(path.read_text())["features"]
    return [(f["properties"]["DM"], shape(f["geometry"])) for f in features]


def class_at(drought_map, lat, lon):
    point = Point(lon, lat)
    return max((dm for dm, area in drought_map if area.covers(point)), default=NO_CLASS)


def trial_drought_weeks(trials, as_of, maps_dir=RAW_DIR / "usdm"):
    """Return one row per trial and week. Weeks without a published map are skipped."""
    maps = {}
    rows = []
    for trial in _usable(trials).itertuples():
        pollination_week = usdm_week(trial.pollination_date.date())
        for week_offset in _window():
            map_date = pollination_week + timedelta(weeks=week_offset)
            path = maps_dir / f"usdm_{map_date:%Y%m%d}.json"
            # Files from a later run may be on disk; `as_of` decides what is known.
            if not _published(map_date, as_of) or not path.exists():
                continue
            if map_date not in maps:
                maps[map_date] = load_map(path)
            dm_class = class_at(maps[map_date], trial.latitude, trial.longitude)
            rows.append(
                {
                    "trial_id": trial.trial_id,
                    "map_date": pd.Timestamp(map_date),
                    "week_offset": week_offset,
                    "dm_class": dm_class,
                    "usdm_class": class_label(dm_class),
                }
            )
    return pd.DataFrame(rows, columns=WEEK_COLUMNS)


def add_drought_summary(trials, weeks):
    """Add the answer to "did this trial have drought around pollination?"."""
    worst = weeks.groupby("trial_id")["dm_class"].max()
    weeks_seen = weeks.groupby("trial_id")["dm_class"].size()
    pollination = weeks[weeks["week_offset"] == 0].set_index("trial_id")

    df = trials.copy()
    df["pollination_week"] = pollination["map_date"].reindex(df["trial_id"]).values
    df["usdm_at_pollination"] = pollination["usdm_class"].reindex(df["trial_id"]).values
    worst_class = worst.reindex(df["trial_id"]).values
    df["usdm_worst_in_window"] = [
        None if pd.isna(c) else class_label(int(c)) for c in worst_class
    ]
    seen = weeks_seen.reindex(df["trial_id"], fill_value=0).values
    df["drought_status"] = [
        _status(c, n, status == "excluded")
        for c, n, status in zip(worst_class, seen, df["dq_status"])
    ]
    return df


def class_label(dm_class):
    return "none" if dm_class == NO_CLASS else f"D{dm_class}"


def _status(worst_class, weeks_seen, excluded):
    if excluded:
        return "not analyzed"
    if worst_class >= FIRST_DROUGHT_CLASS:
        return "drought"
    # Absence of drought is only a result once every week of the window is published.
    if weeks_seen < len(_window()):
        return "pending"
    return "abnormally dry" if worst_class == 0 else "no drought"


def _published(map_date, as_of):
    return map_date + timedelta(days=USDM_RELEASE_DAYS) <= as_of


def _usable(trials):
    return trials[trials["dq_status"] != "excluded"]


def _window():
    return range(-DROUGHT_WINDOW_WEEKS, DROUGHT_WINDOW_WEEKS + 1)
