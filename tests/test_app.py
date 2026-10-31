import pytest
from streamlit.testing.v1 import AppTest
from test_agent import ScriptedModel, final, tool_call

from agent import graph
from agent import tools as data
from pipeline.config import DB_PATH, ROOT

pytestmark = pytest.mark.skipif(not DB_PATH.exists(), reason="run the pipeline first")


def open_app():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()


def test_page_shows_the_three_answers():
    app = open_app()
    assert not app.exception
    assert [tab.label for tab in app.tabs] == [
        "Drought",
        "Harvest vs USDA",
        "Harvest forecast",
        "Ask",
    ]
    assert [metric.label for metric in app.metric] == [
        "Trials with drought at pollination",
        "Trials harvested vs USDA",
        "Open trials to check first",
    ]


def test_page_works_before_the_first_usda_report(monkeypatch):
    monkeypatch.setattr(data, "overall", lambda: None)
    app = open_app()
    assert not app.exception
    assert app.metric[1].value == "No USDA report yet"


def test_page_works_when_every_trial_is_harvested(monkeypatch):
    monkeypatch.setattr(data, "forecast_report", lambda: {"rows": []})
    app = open_app()
    assert not app.exception
    assert "Every analyzed trial is harvested." in [info.value for info in app.info]


@pytest.mark.parametrize("status", ["upcoming", "no history"])
def test_forecast_map_shows_early_season_statuses(monkeypatch, status):
    trials = data.all_trials().assign(forecast_status=status, forecast_priority=float("nan"))
    monkeypatch.setattr(data, "all_trials", lambda: trials)
    app = open_app()
    assert not app.exception
    assert any(f"{status}: 39" in item.value for item in app.markdown)


def test_without_the_model_the_chat_explains_and_the_rest_works(monkeypatch):
    monkeypatch.setattr(graph, "model_ready", lambda: False)
    app = open_app()
    assert not app.exception
    assert "ollama pull" in app.info[0].value
    assert not app.chat_input


def test_chat_answers_and_keeps_the_conversation(monkeypatch, tmp_path):
    monkeypatch.setattr(graph, "model_ready", lambda: True)
    monkeypatch.setattr(graph, "LOG_PATH", tmp_path / "log.jsonl")
    monkeypatch.setattr(
        graph,
        "default_model",
        lambda: ScriptedModel(tool_call(), final("First answer."), final("Second answer.")),
    )
    app = open_app()

    app.chat_input[0].set_value("Did trial 103 have drought?").run()
    assert not app.exception
    assert app.chat_message[-1].markdown[0].value == "First answer."
    assert len(app.chat_message[-1].dataframe) == 1

    app.chat_input[0].set_value("And the next one?").run()
    assert not app.exception
    assert [message.markdown[0].value for message in app.chat_message] == [
        "Did trial 103 have drought?",
        "First answer.",
        "And the next one?",
        "Second answer.",
    ]
    assert len((tmp_path / "log.jsonl").read_text().splitlines()) == 2
