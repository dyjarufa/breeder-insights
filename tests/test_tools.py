import pandas as pd
import pytest

from agent import tools as data
from pipeline.run import save_table


def trial(trial_id, state="IA", drought="drought", forecast="harvested", priority=None, usda="harvest week"):
    return {
        "trial_id": trial_id,
        "state": state,
        "county": "Test",
        "pollination_date": pd.Timestamp("2026-07-20"),
        "pollination_week": pd.Timestamp("2026-07-14"),
        "usdm_at_pollination": "D1",
        "usdm_worst_in_window": "D2",
        "drought_status": drought,
        "dq_status": "ok",
        "dq_notes": "",
        "planting_date": pd.Timestamp("2026-05-01"),
        "harvest_date": pd.NaT,
        "days_to_harvest": None,
        "usda_week": pd.Timestamp("2026-10-25"),
        "usda_pct": 47,
        "usda_status": usda,
        "maturity_zone": 5,
        "days_since_planting": 180,
        "expected_harvest": pd.Timestamp("2026-10-10"),
        "window_start": pd.Timestamp("2026-09-29"),
        "window_end": pd.Timestamp("2026-10-21"),
        "forecast_status": forecast,
        "forecast_priority": priority,
        "forecast_basis": "zone median",
    }


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.duckdb"
    rows = [
        trial(1),
        trial(2, "TX", "no drought", "overdue", 2),
        trial(3, "TX", "no drought", "overdue", 1),
        trial(4, "ON", "not analyzed", "not analyzed", usda="not analyzed"),
    ]
    states = pd.DataFrame(
        [
            {"state": "IA", "trials": 1, "trials_harvested": 1, "usda_week": pd.Timestamp("2026-10-25"),
             "usda_pct": 47.0, "pct_trials_harvested": 100.0, "gap_points": 53.0},
            {"state": "TX", "trials": 2, "trials_harvested": 0, "usda_week": pd.Timestamp("2026-10-25"),
             "usda_pct": 95.0, "pct_trials_harvested": 0.0, "gap_points": -95.0},
        ]
    )
    info = pd.DataFrame(
        [
            {
                "as_of": pd.Timestamp("2026-10-30"),
                "usda_latest_week": pd.Timestamp("2026-10-25"),
                "usdm_latest_map": pd.Timestamp("2026-08-04"),
            }
        ]
    )
    save_table("trial_insights", pd.DataFrame(rows), path)
    save_table("state_harvest", states, path)
    save_table("run_info", info, path)
    return path


def test_every_report_says_when_and_where_the_data_comes_from(db):
    for report in (
        data.get_trial(1, db),
        data.drought_report(db_path=db),
        data.harvest_report(db_path=db),
        data.forecast_report(db_path=db),
    ):
        assert report["as_of"] == "2026-10-30"
        assert report["sources"]


def test_reports_carry_their_limitation(db):
    assert data.drought_report(db_path=db)["limitation"] == data.LIMIT_DROUGHT
    assert data.harvest_report(db_path=db)["limitation"] == data.LIMIT_HARVEST
    assert data.forecast_report(db_path=db)["limitation"] == data.LIMIT_FORECAST


def test_get_trial_returns_plain_json_values(db):
    row = data.get_trial(1, db)["rows"][0]
    assert row["planting_date"] == "2026-05-01"
    assert row["harvest_date"] is None


def test_unknown_trial_is_an_error_not_an_empty_answer(db):
    report = data.get_trial(999, db)
    assert report["rows"] == []
    assert report["error"] == "Trial 999 does not exist."


def test_filters_narrow_the_drought_report(db):
    assert data.drought_report("no drought", "TX", db)["row_count"] == 2
    assert data.drought_report("drought", "TX", db)["row_count"] == 0


def test_state_code_accepts_lower_case(db):
    assert data.drought_report(state=" tx ", db_path=db)["row_count"] == 2


def test_unknown_state_is_an_error_not_a_negative_result(db):
    for report in (
        data.drought_report(state="Iowa", db_path=db),
        data.harvest_report("Iowa", db),
        data.forecast_report(state="Iowa", db_path=db),
    ):
        assert report["rows"] == []
        assert "IOWA" in report["error"]
        assert "IA" in report["error"]


def test_filter_values_never_enter_the_sql(db):
    assert data.drought_report(state="IA' OR '1'='1", db_path=db)["row_count"] == 0


def test_harvest_report_keeps_the_overall_figure_when_filtered(db):
    report = data.harvest_report("IA", db)
    assert [row["state"] for row in report["states"]] == ["IA"]
    assert report["overall"]["trials"] == 3
    assert report["overall"]["trials_harvested"] == 1


def test_harvest_report_leaves_out_excluded_trials(db):
    assert 4 not in [row["trial_id"] for row in data.harvest_report(db_path=db)["rows"]]


def test_forecast_report_lists_open_trials_most_urgent_first(db):
    rows = data.forecast_report(db_path=db)["rows"]
    assert [row["trial_id"] for row in rows] == [3, 2]
