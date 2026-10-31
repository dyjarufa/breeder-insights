import json
from datetime import date

import pandas as pd
import pytest

from pipeline.drought import (
    add_drought_summary,
    class_at,
    load_map,
    required_map_dates,
    trial_drought_weeks,
    usdm_week,
)

AS_OF = date(2026, 10, 30)


def square(dm_class, west, south, east, north):
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {
        "type": "Feature",
        "properties": {"DM": dm_class},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


def write_map(folder, map_date, features):
    path = folder / f"usdm_{map_date:%Y%m%d}.json"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    return path


def make_trial(trial_id=1, status="ok", pollination="2026-07-22", lat=40.5, lon=-90.5):
    return {
        "trial_id": trial_id,
        "dq_status": status,
        "pollination_date": pd.Timestamp(pollination),
        "latitude": lat,
        "longitude": lon,
    }


def test_usdm_week_is_the_tuesday_on_or_before_the_day():
    assert usdm_week(date(2026, 7, 21)) == date(2026, 7, 21)
    assert usdm_week(date(2026, 7, 27)) == date(2026, 7, 21)
    assert usdm_week(date(2026, 7, 28)) == date(2026, 7, 28)


def test_required_maps_cover_one_week_each_side_and_skip_excluded_trials():
    trials = pd.DataFrame([make_trial(), make_trial(2, "excluded", "2026-05-01")])
    assert required_map_dates(trials, AS_OF) == [
        date(2026, 7, 14),
        date(2026, 7, 21),
        date(2026, 7, 28),
    ]


def test_maps_not_published_yet_are_not_requested():
    trials = pd.DataFrame([make_trial()])
    assert required_map_dates(trials, date(2026, 7, 23)) == [
        date(2026, 7, 14),
        date(2026, 7, 21),
    ]


def test_class_at_reads_the_polygon_of_the_point(tmp_path):
    path = write_map(tmp_path, date(2026, 7, 21), [square(2, -91, 40, -90, 41)])
    drought_map = load_map(path)
    assert class_at(drought_map, 40.5, -90.5) == 2
    assert class_at(drought_map, 45.0, -90.5) == -1


def test_class_at_uses_longitude_as_x(tmp_path):
    path = write_map(tmp_path, date(2026, 7, 21), [square(1, -91, 40, -90, 41)])
    assert class_at(load_map(path), -90.5, 40.5) == -1


def test_shared_border_takes_the_worst_class(tmp_path):
    features = [square(1, -91, 40, -90, 41), square(3, -90, 40, -89, 41)]
    path = write_map(tmp_path, date(2026, 7, 21), features)
    assert class_at(load_map(path), 40.5, -90.0) == 3


@pytest.fixture
def maps_dir(tmp_path):
    write_map(tmp_path, date(2026, 7, 14), [])
    write_map(tmp_path, date(2026, 7, 21), [square(0, -91, 40, -90, 41)])
    write_map(tmp_path, date(2026, 7, 28), [square(2, -91, 40, -90, 41)])
    return tmp_path


def test_one_row_per_trial_week_with_the_offset(maps_dir):
    weeks = trial_drought_weeks(pd.DataFrame([make_trial()]), AS_OF, maps_dir)
    assert weeks["week_offset"].tolist() == [-1, 0, 1]
    assert weeks["usdm_class"].tolist() == ["none", "D0", "D2"]


def test_map_on_disk_after_as_of_is_not_used(maps_dir):
    trials = pd.DataFrame([make_trial()])
    weeks = trial_drought_weeks(trials, date(2026, 7, 23), maps_dir)
    assert weeks["week_offset"].tolist() == [-1, 0]
    summary = add_drought_summary(trials, weeks).iloc[0]
    assert summary["usdm_worst_in_window"] == "D0"
    assert summary["drought_status"] == "pending"


def test_drought_in_a_neighbor_week_counts(maps_dir):
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, maps_dir)).iloc[0]
    assert summary["pollination_week"] == pd.Timestamp("2026-07-21")
    assert summary["usdm_at_pollination"] == "D0"
    assert summary["usdm_worst_in_window"] == "D2"
    assert summary["drought_status"] == "drought"


def test_d0_is_abnormally_dry_not_drought(tmp_path):
    write_map(tmp_path, date(2026, 7, 14), [])
    write_map(tmp_path, date(2026, 7, 21), [square(0, -91, 40, -90, 41)])
    write_map(tmp_path, date(2026, 7, 28), [])
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, tmp_path)).iloc[0]
    assert summary["drought_status"] == "abnormally dry"


def test_excluded_trial_is_not_analyzed_and_stays_in_the_table(maps_dir):
    trials = pd.DataFrame([make_trial(), make_trial(2, "excluded")])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, maps_dir))
    assert summary["drought_status"].tolist() == ["drought", "not analyzed"]
    assert pd.isna(summary.iloc[1]["usdm_worst_in_window"])


def test_no_polygon_in_any_week_is_no_drought(tmp_path):
    for map_date in (date(2026, 7, 14), date(2026, 7, 21), date(2026, 7, 28)):
        write_map(tmp_path, map_date, [])
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, tmp_path)).iloc[0]
    assert summary["drought_status"] == "no drought"


def test_incomplete_window_without_drought_is_pending(tmp_path):
    write_map(tmp_path, date(2026, 7, 14), [])
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, tmp_path)).iloc[0]
    assert summary["drought_status"] == "pending"


def test_incomplete_window_with_drought_is_already_drought(tmp_path):
    write_map(tmp_path, date(2026, 7, 14), [square(1, -91, 40, -90, 41)])
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, tmp_path)).iloc[0]
    assert summary["drought_status"] == "drought"


def test_season_without_published_maps_is_pending(tmp_path):
    trials = pd.DataFrame([make_trial()])
    summary = add_drought_summary(trials, trial_drought_weeks(trials, AS_OF, tmp_path)).iloc[0]
    assert summary["drought_status"] == "pending"
