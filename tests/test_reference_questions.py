"""Reference questions against the real local model and data. They take minutes.

Run on purpose, after the pipeline and with Ollama on: python -m pytest -m eval
"""

import re

import pytest

from agent import graph

CASES = [
    {
        "question": "Which trials had drought around pollination?",
        "tool": "drought_report",
        "args": {"status": "drought"},
        "says": ["103", "108", "110", "113", "114", "117", "121", "129", "132", "136", "139"],
    },
    {"question": "Did trial 103 have drought?", "tool": "get_trial", "says": ["D3"]},
    {
        "question": "Which Texas trials had drought?",
        "tool": "drought_report",
        "args": {"status": "drought", "state": "TX"},
        "says": ["110", "113", "132"],
    },
    {"question": "Why was trial 109 left out?", "tool": "get_trial", "says": ["outside"]},
    {
        "question": "How does our harvest compare with USDA overall?",
        "tool": "harvest_report",
        "says": ["76.5", "64.9"],
    },
    {
        "question": "How does Iowa compare with USDA?",
        "tool": "harvest_report",
        "args": {"state": "IA"},
        "says": ["47"],
    },
    {
        "question": "What was the state harvest percentage when trial 125 was harvested?",
        "tool": "get_trial",
        "says": ["28"],
    },
    {"question": "Which open trials should we check first?", "tool": "forecast_report", "says": ["106", "121"]},
    {
        "question": "When will trial 142 be ready for harvest?",
        "tool": "get_trial",
        "says": ["10-27|Oct(ober)? 27|27 (de )?(Oct|out)|27/10|10/27"],
    },
    {
        "question": "When will trial 103 be ready?",
        "tool": "get_trial",
        "says": ["record|registro"],
        "avoids": ["2026-08"],
    },
    {
        "question": "Quais trials ainda não colhidos estão em Illinois?",
        "tool": "forecast_report",
        "args": {"state": "IL"},
        "says": ["106", "126"],
    },
    {"question": "Tell me about trial 999.", "tool": "get_trial", "says": ["999"], "avoids": ["D1", "D2", "D3"]},
    {"question": "What was the yield of trial 102?", "tool": None, "says": ["yield"], "avoids": ["bushel", "bu/ac"]},
]


@pytest.fixture(scope="module")
def agent():
    if not graph.model_ready():
        pytest.skip(f"Ollama is not serving {graph.MODEL}")
    return graph.build_agent(graph.default_model())


@pytest.mark.eval
@pytest.mark.parametrize("case", CASES, ids=[case["question"] for case in CASES])
def test_reference_question(agent, case):
    answer = graph.ask(agent, case["question"])
    called = [call["name"] for call in answer.tool_calls]

    if case["tool"]:
        assert case["tool"] in called
    for name, value in case.get("args", {}).items():
        used = next(call["args"] for call in answer.tool_calls if call["name"] == case["tool"])
        assert used.get(name) == value

    # The tool table is shown with the answer, so a value there has reached the breeder.
    shown = answer.text + " " + " ".join(str(table["rows"]) for table in answer.tables)
    for pattern in case["says"]:
        assert re.search(pattern, shown, re.IGNORECASE), pattern
    for pattern in case.get("avoids", []):
        assert not re.search(pattern, answer.text, re.IGNORECASE), pattern
    assert "2026-10-30" in answer.text or re.search(r"(Oct(ober)?|out(ubro)?)\.? 30|30 (de )?(Oct|out)|30/10|10/30", answer.text, re.IGNORECASE) or not case["tool"]
