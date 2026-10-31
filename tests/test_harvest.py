import pandas as pd
import pytest

from pipeline.harvest import add_usda_comparison, overall_progress, state_progress


def make_trial(trial_id=1, state="IA", harvest=None, status="ok"):
    return {
        "trial_id": trial_id,
        "state": state,
        "harvest_date": pd.Timestamp(harvest) if harvest else pd.NaT,
        "dq_status": status,
    }


def make_usda(*reports):
    rows = [
        {"state": state, "week_ending": pd.Timestamp(week), "pct_harvested": pct}
        for state, week, pct in reports
    ]
    return pd.DataFrame(rows, columns=["state", "week_ending", "pct_harvested"])


USDA = make_usda(("IA", "2026-10-11", 20), ("IA", "2026-10-18", 35), ("IA", "2026-10-25", 47))


def compare(trial, usda=USDA):
    return add_usda_comparison(pd.DataFrame([trial]), usda).iloc[0]


@pytest.mark.parametrize(
    "harvest, week, pct",
    [
        ("2026-10-12", "2026-10-18", 35),  # Monday opens the week.
        ("2026-10-18", "2026-10-18", 35),  # Sunday closes it.
        ("2026-10-19", "2026-10-25", 47),
    ],
)
def test_harvest_takes_the_report_of_its_week(harvest, week, pct):
    result = compare(make_trial(harvest=harvest))
    assert result["usda_status"] == "harvest week"
    assert result["usda_week"] == pd.Timestamp(week)
    assert result["usda_pct"] == pct


def test_harvest_in_the_first_reported_week_has_a_value():
    usda = make_usda(("TX", "2026-08-16", 42))
    result = compare(make_trial(state="TX", harvest="2026-08-10"), usda)
    assert result["usda_status"] == "harvest week"
    assert result["usda_pct"] == 42


def test_harvest_before_the_first_reported_week_is_not_zero():
    usda = make_usda(("TX", "2026-08-16", 42))
    result = compare(make_trial(state="TX", harvest="2026-08-09"), usda)
    assert result["usda_status"] == "no report that week"
    assert pd.isna(result["usda_pct"])


def test_week_missing_inside_the_season_has_no_value():
    usda = make_usda(("IA", "2026-10-04", 10), ("IA", "2026-10-18", 35))
    result = compare(make_trial(harvest="2026-10-07"), usda)
    assert result["usda_status"] == "no report that week"
    assert pd.isna(result["usda_pct"])


def test_harvest_after_the_state_finished_is_100():
    usda = make_usda(("MS", "2026-10-04", 100))
    result = compare(make_trial(state="MS", harvest="2026-10-20"), usda)
    assert result["usda_status"] == "state finished"
    assert result["usda_pct"] == 100


def test_state_that_stopped_below_100_is_finished_not_pending():
    usda = make_usda(("GA", "2026-09-27", 95), ("IA", "2026-10-25", 47))
    result = compare(make_trial(state="GA", harvest="2026-10-10"), usda)
    assert result["usda_status"] == "state finished"
    assert result["usda_pct"] == 95


def test_harvest_after_the_latest_report_of_an_open_state_is_pending():
    result = compare(make_trial(harvest="2026-10-28"))
    assert result["usda_status"] == "report pending"
    assert pd.isna(result["usda_pct"])


def test_not_harvested_takes_the_latest_report():
    result = compare(make_trial())
    assert result["usda_status"] == "latest report"
    assert result["usda_week"] == pd.Timestamp("2026-10-25")
    assert result["usda_pct"] == 47


def test_excluded_trial_is_not_analyzed():
    result = compare(make_trial(state=None, harvest="2026-10-12", status="excluded"))
    assert result["usda_status"] == "not analyzed"
    assert pd.isna(result["usda_pct"])


def test_state_without_reports_has_no_value():
    result = compare(make_trial(state="WY"))
    assert result["usda_status"] == "no report"


def test_season_without_reports_does_not_break():
    assert compare(make_trial(), make_usda())["usda_status"] == "no report"


def test_state_progress_compares_on_the_date_of_the_report():
    trials = pd.DataFrame(
        [
            make_trial(1, harvest="2026-10-12"),
            make_trial(2, harvest="2026-10-28"),  # Later than the latest report.
            make_trial(3),
            make_trial(4),
        ]
    )
    state = state_progress(trials, USDA).iloc[0]
    assert state["trials"] == 4
    assert state["trials_harvested"] == 1
    assert state["pct_trials_harvested"] == 25
    assert state["usda_week"] == pd.Timestamp("2026-10-25")
    assert state["usda_pct"] == 47
    assert state["gap_points"] == -22


def test_state_progress_leaves_excluded_trials_out():
    trials = pd.DataFrame([make_trial(), make_trial(2, status="excluded")])
    assert state_progress(trials, USDA).iloc[0]["trials"] == 1


def test_state_progress_without_reports_keeps_the_state():
    state = state_progress(pd.DataFrame([make_trial()]), make_usda()).iloc[0]
    assert state["trials"] == 1
    assert pd.isna(state["usda_pct"])


def test_overall_progress_weights_usda_by_trials():
    usda = make_usda(("IA", "2026-10-25", 40), ("MN", "2026-10-25", 80))
    trials = pd.DataFrame(
        [
            make_trial(1, "IA", "2026-10-12"),
            make_trial(2, "IA"),
            make_trial(3, "IA"),
            make_trial(4, "MN", "2026-10-12"),
        ]
    )
    overall = overall_progress(state_progress(trials, usda))
    assert overall["trials"] == 4
    assert overall["trials_harvested"] == 2
    assert overall["pct_trials_harvested"] == 50
    assert overall["usda_pct"] == 50


def test_overall_progress_leaves_states_without_reports_out():
    usda = make_usda(("IA", "2026-10-25", 40))
    trials = pd.DataFrame([make_trial(1, "IA"), make_trial(2, "TX", "2026-08-10")])
    overall = overall_progress(state_progress(trials, usda))
    assert overall["trials"] == 1
    assert overall["usda_pct"] == 40


def test_overall_progress_without_reports_is_none():
    assert overall_progress(state_progress(pd.DataFrame([make_trial()]), make_usda())) is None


def test_state_progress_counts_harvests_before_the_first_report():
    trials = pd.DataFrame([make_trial(state="TX", harvest="2026-08-10"), make_trial(2, state="TX")])
    state = state_progress(trials, make_usda()).iloc[0]
    assert state["trials_harvested"] == 1
    assert state["pct_trials_harvested"] == 50
    assert pd.isna(state["gap_points"])
