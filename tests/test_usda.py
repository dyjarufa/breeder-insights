from datetime import date

import pandas as pd
import pytest

from pipeline.clean import GRAIN_HARVESTED, clean_usda_harvest

AS_OF = date(2026, 10, 30)
SILAGE_HARVESTED = "CORN, SILAGE - PROGRESS, MEASURED IN PCT HARVESTED"


def usda_row(short_desc=GRAIN_HARVESTED, state="IA", week="2026-10-25", value=47, loaded=None):
    return {
        "short_desc": short_desc,
        "state_alpha": state,
        "week_ending": week,
        "Value": value,
        "load_time": str(loaded or pd.Timestamp(week) + pd.Timedelta(days=1, hours=16)),
    }


def test_keeps_grain_and_drops_silage():
    raw = pd.DataFrame([usda_row(), usda_row(SILAGE_HARVESTED, value=90)])
    harvest = clean_usda_harvest(raw, AS_OF)
    assert harvest["pct_harvested"].tolist() == [47]


def test_drops_january_report_from_previous_season():
    raw = pd.DataFrame([usda_row(), usda_row(week="2026-01-04", value=100)])
    assert len(clean_usda_harvest(raw, AS_OF)) == 1


def test_weeks_after_as_of_do_not_change_the_result():
    raw = pd.DataFrame([usda_row(), usda_row(week="2026-11-01", value=60)])
    assert clean_usda_harvest(raw, AS_OF)["pct_harvested"].tolist() == [47]


def test_week_ending_on_as_of_is_not_published_yet():
    raw = pd.DataFrame([usda_row(week="2026-10-18", value=35), usda_row()])
    assert clean_usda_harvest(raw, date(2026, 10, 25))["pct_harvested"].tolist() == [35]
    assert clean_usda_harvest(raw, date(2026, 10, 26))["pct_harvested"].tolist() == [35, 47]


def test_holiday_report_counts_from_its_real_publication_date():
    raw = pd.DataFrame([usda_row(week="2026-10-11", value=20, loaded="2026-10-13 16:00:00")])
    assert clean_usda_harvest(raw, date(2026, 10, 12)).empty
    assert clean_usda_harvest(raw, date(2026, 10, 13))["pct_harvested"].tolist() == [20]


def test_as_of_before_the_first_harvest_report_gives_an_empty_table():
    assert clean_usda_harvest(pd.DataFrame([usda_row()]), date(2026, 6, 1)).empty


def test_no_grain_rows_stop_the_pipeline():
    raw = pd.DataFrame([usda_row("CORN, GRAIN - A NEW LABEL")])
    with pytest.raises(ValueError, match="no grain harvest data"):
        clean_usda_harvest(raw, AS_OF)


def test_repeated_state_and_week_stop_the_pipeline():
    raw = pd.DataFrame([usda_row(), usda_row(value=48)])
    with pytest.raises(ValueError, match="more than one value"):
        clean_usda_harvest(raw, AS_OF)


def test_percentage_outside_range_stops_the_pipeline():
    with pytest.raises(ValueError, match="outside 0-100"):
        clean_usda_harvest(pd.DataFrame([usda_row(value=101)]), AS_OF)
