import json

import pytest
from langchain_core.messages import AIMessage

from agent import graph


REAL_REPORT_SAMPLE = {
    "trial_id": 103,
    "state": "MS",
    "planting_date": "2026-03-22",
    "harvest_date": "2026-08-13",
    "days_to_harvest": 144,
    "usda_week": "2026-10-04",
    "usda_pct": 100,
    "usda_status": "latest report",
    "dq_status": "warning",
    "dq_notes": "harvest date is probably missing",
}


class ScriptedModel:
    """Replays fixed replies, so the loop is tested without calling the API."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply.model_copy(update={"id": None})  # The API gives every reply its own id.


def tool_call(name="get_trial", args=None):
    call = {"name": name, "args": args or {"trial_id": 103}, "id": "call_1", "type": "tool_call"}
    return AIMessage(content="", tool_calls=[call])


def final(text="Trial 103 had D3 drought."):
    usage = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}
    return AIMessage(content=text, usage_metadata=usage)


@pytest.fixture(autouse=True)
def fake_data(monkeypatch):
    report = {"as_of": "2026-10-30", "rows": [{"trial_id": 103, "usdm_at_pollination": "D3"}]}
    monkeypatch.setattr(graph.data, "get_trial", lambda trial_id: report)
    monkeypatch.setattr(graph.data, "data_dates", lambda: {"as_of": "2026-10-30"})


def run(model, tmp_path, question="Did trial 103 have drought?", history=()):
    return graph.ask(graph.build_agent(model), question, history, tmp_path / "log.jsonl")


def test_invalid_tool_arguments_go_back_to_the_model(tmp_path):
    model = ScriptedModel(tool_call(args={"trial_id": "abc"}), final("Which trial do you mean?"))

    answer = run(model, tmp_path)

    assert answer.text == "Which trial do you mean?"
    assert answer.tables == []
    assert len(model.seen) == 2


def read_log(tmp_path):
    lines = (tmp_path / "log.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_answer_keeps_the_tool_rows_for_the_table(tmp_path):
    answer = run(ScriptedModel(tool_call(), final()), tmp_path)
    assert answer.text == "Trial 103 had D3 drought."
    assert answer.tables == [
        {"tool": "get_trial", "rows": [{"trial_id": 103, "usdm_at_pollination": "D3"}]}
    ]
    assert answer.tool_calls == [{"name": "get_trial", "args": {"trial_id": 103}}]


def test_every_question_is_logged_with_tools_tokens_and_time(tmp_path):
    run(ScriptedModel(tool_call(), final()), tmp_path)
    entry = read_log(tmp_path)[0]
    assert entry["as_of"] == "2026-10-30"
    assert entry["model"] == graph.MODEL
    assert entry["tool_calls"][0]["name"] == "get_trial"
    assert entry["input_tokens"] == 10
    assert entry["output_tokens"] == 5
    assert entry["latency_seconds"] >= 0
    assert entry["error"] is None


def test_the_system_prompt_stays_out_of_the_history(tmp_path):
    answer = run(ScriptedModel(final()), tmp_path)
    assert [message.type for message in answer.messages] == ["human", "ai"]


def test_a_follow_up_sees_the_earlier_messages(tmp_path):
    first = run(ScriptedModel(final()), tmp_path)
    model = ScriptedModel(final("Yes."))
    run(model, tmp_path, "And the next one?", first.messages)
    assert [message.type for message in model.seen[0]] == ["system", "human", "ai", "human"]


def test_a_loop_of_tool_calls_stops(tmp_path):
    answer = run(ScriptedModel(tool_call()), tmp_path)
    assert "too many steps" in answer.text
    assert read_log(tmp_path)[0]["error"]


def test_an_empty_reply_is_not_shown_as_an_answer(tmp_path):
    answer = run(ScriptedModel(final("")), tmp_path)
    assert "no answer" in answer.text


def test_a_model_that_is_down_gives_a_short_message(tmp_path):
    answer = run(ScriptedModel(ConnectionError("internal detail")), tmp_path)
    assert answer.text == "The local model is unavailable. Is Ollama running?"
    assert "internal" not in (tmp_path / "log.jsonl").read_text()


def test_context_fits_the_largest_report():
    # About 4 characters per token, which is generous for JSON.
    largest = len(json.dumps(REAL_REPORT_SAMPLE)) * 40
    assert largest / 4 < graph.CONTEXT_TOKENS
