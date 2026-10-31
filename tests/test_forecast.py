from datetime import date

import pandas as pd

from pipeline.clean import MISSING_HARVEST_NOTE
from pipeline.forecast import (
    MIN_FORECAST_TRIALS,
    add_forecast,
    add_priority,
    backtest,
    leave_one_out,
)

AS_OF = date(2026, 10, 30)


def make_trial(trial_id, zone=5, planted="2026-05-01", days=None, status="ok", notes=""):
    planting = pd.Timestamp(planted)
    return {
        "trial_id": trial_id,
        "maturity_zone": zone,
        "planting_date": planting,
        "harvest_date": planting + pd.Timedelta(days=days) if days else pd.NaT,
        "days_to_harvest": days if days else float("nan"),
        "harvested": days is not None,
        "dq_status": status,
        "dq_notes": notes,
    }


def history(zone=5, days=(150, 160, 170), other_zone_days=(100, 100)):
    rows = [make_trial(i, zone, days=d) for i, d in enumerate(days, 1)]
    rows += [make_trial(10 + i, 9, days=d) for i, d in enumerate(other_zone_days)]
    filler = max(MIN_FORECAST_TRIALS - len(rows), 0)
    return rows + [make_trial(100 + i, 3, days=100) for i in range(filler)]


def forecast(*open_trials, past=None, as_of=AS_OF):
    rows = (past if past is not None else history()) + list(open_trials)
    df = add_forecast(pd.DataFrame(rows), as_of)
    return df.set_index("trial_id")


def test_expected_date_is_planting_plus_the_zone_median():
    result = forecast(make_trial(99, 5, "2026-05-10")).loc[99]
    assert result["expected_harvest"] == pd.Timestamp("2026-05-10") + pd.Timedelta(days=160)
    assert result["forecast_basis"] == "zone median"


def test_half_day_median_keeps_a_whole_date():
    past = history(days=(150, 161))
    result = forecast(make_trial(99, 5, "2026-05-10"), past=past).loc[99]
    assert result["expected_harvest"] == pd.Timestamp("2026-10-12")


def test_zone_with_one_trial_uses_all_trials():
    past = history(other_zone_days=(100,))
    result = forecast(make_trial(99, 9, "2026-05-10"), past=past).loc[99]
    all_trials = pd.DataFrame(past)["days_to_harvest"].median()
    assert result["forecast_basis"] == "all trials median"
    assert result["expected_harvest"] == pd.Timestamp("2026-05-10") + pd.Timedelta(days=all_trials)


def test_window_uses_the_leave_one_out_error():
    trials = pd.DataFrame(history())
    margin = leave_one_out(trials)["p80_days"]
    result = forecast(make_trial(99, 5, "2026-05-10")).loc[99]
    assert result["window_start"] == result["expected_harvest"] - pd.Timedelta(days=margin)
    assert result["window_end"] == result["expected_harvest"] + pd.Timedelta(days=margin)


def test_status_follows_the_as_of_date():
    trial = make_trial(99, 5, "2026-05-10")
    expected = pd.Timestamp("2026-10-17")
    assert forecast(trial, as_of=date(2026, 8, 1)).loc[99, "forecast_status"] == "upcoming"
    assert forecast(trial, as_of=expected.date()).loc[99, "forecast_status"] == "in window"
    assert forecast(trial, as_of=date(2026, 12, 31)).loc[99, "forecast_status"] == "overdue"


def test_harvested_trial_has_no_forecast():
    result = forecast().loc[1]
    assert result["forecast_status"] == "harvested"
    assert pd.isna(result["expected_harvest"])


def test_excluded_trial_is_not_analyzed_and_not_used():
    excluded = make_trial(50, 5, days=10, status="excluded")
    df = forecast(make_trial(99, 5, "2026-05-10"), excluded)
    assert df.loc[50, "forecast_status"] == "not analyzed"
    assert df.loc[99, "expected_harvest"] == pd.Timestamp("2026-05-10") + pd.Timedelta(days=160)


def test_probably_missing_record_is_sent_to_check():
    trial = make_trial(99, status="warning", notes=MISSING_HARVEST_NOTE)
    result = forecast(trial).loc[99]
    assert result["forecast_status"] == "check record"
    assert pd.isna(result["expected_harvest"])


def test_too_little_history_gives_no_date():
    past = history()[:MIN_FORECAST_TRIALS - 1]
    result = forecast(make_trial(99, 5, "2026-05-10"), past=past).loc[99]
    assert result["forecast_status"] == "no history"
    assert pd.isna(result["expected_harvest"])


def test_season_without_harvests_does_not_break():
    result = forecast(make_trial(99), past=[]).loc[99]
    assert result["forecast_status"] == "no history"


def test_priority_ranks_open_trials_for_a_field_check():
    trials = pd.DataFrame(
        {
            "forecast_status": ["overdue", "overdue", "in window", "upcoming", "harvested"],
            "usda_pct": [74, 35, 80, 80, 80],
        }
    )
    assert add_priority(trials)["forecast_priority"].tolist()[:3] == [1, 2, 3]
    assert add_priority(trials)["forecast_priority"].isna().tolist()[3:] == [True, True]


def test_leave_one_out_does_not_use_the_trial_itself():
    # Alone, the outlier would fit its own zone with no error.
    trials = pd.DataFrame([make_trial(i, 5, days=d) for i, d in enumerate((150, 150, 190))])
    result = leave_one_out(trials)
    assert result["p80_days"] >= 20
    assert result["trials_within_margin"] >= 2


def test_backtest_uses_only_harvests_known_at_the_cutoff():
    trials = pd.DataFrame(
        [make_trial(i, 5, days=150) for i in range(5)]
        + [make_trial(9, 5, days=170), make_trial(20), make_trial(21, status="excluded")]
    )
    rows = backtest(trials, date(2026, 10, 18))
    # Harvests on 9/28 and 10/18; the cutoff of 10/11 knows only the first five.
    row = rows[rows["cutoff"] == pd.Timestamp("2026-10-11")].iloc[0]
    assert row["trials_known"] == 5
    assert row["trials_scored"] == 1
    assert row["trials_still_open"] == 1
    assert row["mae_model_days"] == 6  # Expected date passed, so the forecast is 10/12.
    assert row["mae_next_week_days"] == 0


def test_backtest_without_enough_history_is_empty():
    trials = pd.DataFrame([make_trial(i, 5, days=150) for i in range(3)])
    assert backtest(trials, AS_OF).empty
