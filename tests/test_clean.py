from datetime import date

import pandas as pd
import pytest

from pipeline.clean import clean_trials
from pipeline.config import TRIALS_CSV

AS_OF = date(2026, 10, 30)
OUTSIDE_US = {42.794709, 45.235559, 45.314847, 49.725344}


def fake_lookup(lat, lon):
    if lat in OUTSIDE_US:
        return None
    return {"state": "XX", "county": "Test County", "county_fips": "00000"}


@pytest.fixture(scope="module")
def trials():
    return clean_trials(pd.read_csv(TRIALS_CSV), fake_lookup, AS_OF).set_index("trial_id")


def statuses(trials, status):
    return set(trials.index[trials["dq_status"] == status])


def test_no_trial_is_lost(trials):
    assert len(trials) == 39


def test_harvest_after_as_of_is_not_known_yet():
    raw = pd.read_csv(TRIALS_CSV).iloc[[0]]
    trial = clean_trials(raw, fake_lookup, date(2026, 9, 1)).iloc[0]
    assert not trial["harvested"]
    assert pd.isna(trial["days_to_harvest"])
    assert trial["dq_status"] == "warning"
    assert trial["dq_notes"] == "harvest date is after the as-of date"


def test_exact_duplicate_is_removed_and_recorded(trials):
    assert trials.loc[140, "dq_notes"] == "duplicate row removed"


def test_swapped_coordinates_are_fixed(trials):
    assert trials.loc[120, "latitude"] == 44.331052
    assert trials.loc[120, "longitude"] == -95.7694708
    assert trials.loc[120, "dq_notes"] == "latitude and longitude were swapped"


def test_swapped_coordinates_are_fixed_in_the_eastern_us():
    raw = pd.read_csv(TRIALS_CSV).iloc[[0]].assign(longitude=39.988591, latitude=-84.6034705)
    trial = clean_trials(raw, fake_lookup, AS_OF).iloc[0]
    assert trial["latitude"] == 39.988591
    assert trial["dq_status"] == "corrected"


def test_harvest_before_planting_is_excluded():
    raw = pd.read_csv(TRIALS_CSV).iloc[[0]].assign(harvest_date="4/1/2026")
    assert clean_trials(raw, fake_lookup, AS_OF).iloc[0]["dq_status"] == "excluded"


def test_status_of_each_trial(trials):
    assert statuses(trials, "corrected") == {120, 140}
    assert statuses(trials, "warning") == {103, 132, 141}
    assert statuses(trials, "excluded") == {109, 111, 131, 134, 137}
    assert len(statuses(trials, "ok")) == 29


def test_invalid_zone_inside_us_is_excluded_for_repeated_coordinates(trials):
    assert "coordinates repeat another trial" in trials.loc[111, "dq_notes"]
    assert trials.loc[110, "dq_status"] == "ok"


def test_outside_us_has_no_location(trials):
    assert pd.isna(trials.loc[137, "state"])
    assert "outside the US" in trials.loc[137, "dq_notes"]


def test_missing_harvest_date_needs_more_than_200_days(trials):
    assert trials.loc[103, "days_since_planting"] == 222
    assert trials.loc[121, "dq_status"] == "ok"


def test_derived_columns(trials):
    trial = trials.loc[104]
    assert trial["pollination_date"] == pd.Timestamp("2026-07-22")
    assert trial["days_to_harvest"] == 149
    assert trial["relative_maturity"] == 95
    assert bool(trial["harvested"]) is True
    assert pd.isna(trials.loc[109, "relative_maturity"])


def test_rows_with_same_id_and_different_values_stop_the_pipeline():
    raw = pd.read_csv(TRIALS_CSV)
    conflict = raw.iloc[[0]].assign(harvest_date="9/4/2026")
    with pytest.raises(ValueError, match="102"):
        clean_trials(pd.concat([raw, conflict]), fake_lookup, AS_OF)
