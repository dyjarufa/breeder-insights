"""Breeder Insights: the three answers as a table, a map and a chat."""

import pandas as pd
import pydeck as pdk
import streamlit as st

from agent import graph
from agent import tools as data

GOOD = "#0ca30c"
WARNING = "#fab219"
SERIOUS = "#ec835a"
CRITICAL = "#d03b3b"
NEUTRAL = "#8a8983"

DROUGHT_LEGEND = {
    "drought": CRITICAL,
    "abnormally dry": WARNING,
    "no drought": GOOD,
    "pending": NEUTRAL,
    "not analyzed": NEUTRAL,
}
HARVEST_LEGEND = {"harvested": GOOD, "not harvested": WARNING, "not analyzed": NEUTRAL}
FORECAST_LEGEND = {
    "check first": CRITICAL,
    "overdue, state also slow": SERIOUS,
    "in window": WARNING,
    "upcoming": GOOD,
    "check record": NEUTRAL,
    "no history": NEUTRAL,
    "harvested": GOOD,
    "not analyzed": NEUTRAL,
}

DROUGHT_TABLE = {
    "trial_id": "Trial",
    "state": "State",
    "pollination_date": "Pollination",
    "usdm_at_pollination": "USDM that week",
    "usdm_worst_in_window": "Worst of 3 weeks",
    "drought_status": "Result",
    "dq_notes": "Data notes",
}
HARVEST_TABLE = {
    "trial_id": "Trial",
    "state": "State",
    "harvest_date": "Harvested",
    "days_to_harvest": "Days",
    "usda_week": "USDA week",
    "usda_pct": "State harvested %",
    "usda_status": "USDA match",
    "dq_notes": "Data notes",
}
FORECAST_TABLE = {
    "forecast_priority": "Priority",
    "trial_id": "Trial",
    "state": "State",
    "expected_harvest": "Expected",
    "window_start": "Window from",
    "window_end": "Window to",
    "forecast_status": "Status",
    "usda_pct": "State harvested %",
    "days_since_planting": "Days since planting",
    "dq_notes": "Data notes",
}
STATE_TABLE = {
    "state": "State",
    "trials_harvested": "Trials harvested",
    "trials": "Trials",
    "pct_trials_harvested": "Trials %",
    "usda_pct": "USDA %",
    "gap_points": "Gap (points)",
    "usda_week": "USDA week",
}

st.set_page_config(page_title="Breeder Insights", layout="wide")


def show_table(df, columns):
    table = df[list(columns)].rename(columns=columns)
    for name in table.columns:
        if pd.api.types.is_datetime64_any_dtype(table[name]):
            table[name] = table[name].dt.strftime("%Y-%m-%d")
    st.dataframe(table, hide_index=True, width="stretch")


def harvest_group(trial):
    if trial.dq_status == "excluded":
        return "not analyzed"
    return "harvested" if trial.harvested else "not harvested"


def forecast_group(trial):
    if pd.isna(trial.forecast_priority) or trial.forecast_priority == 3:
        return trial.forecast_status
    return "check first" if trial.forecast_priority == 1 else "overdue, state also slow"


def rgb(color):
    return [int(color[i : i + 2], 16) for i in (1, 3, 5)] + [230]


def show_map(trials, legend):
    counts = trials["group"].value_counts()
    items = [
        f'<span style="color:{color}">●</span> {group}: {counts[group]}'
        for group, color in legend.items()
        if group in counts
    ]
    st.markdown(" &nbsp;&nbsp; ".join(items), unsafe_allow_html=True)

    points = trials.copy()
    points["fill"] = points["group"].map(lambda group: rgb(legend[group]))
    points["detail"] = points["group"].where(points["state"].notna(), "outside the US")
    points["place"] = points["state"].fillna("no state")
    layer = pdk.Layer(
        "ScatterplotLayer",
        points[["longitude", "latitude", "trial_id", "place", "detail", "fill"]],
        get_position=["longitude", "latitude"],
        get_fill_color="fill",
        get_line_color=[255, 255, 255],
        line_width_min_pixels=2,
        stroked=True,
        radius_min_pixels=7,
        radius_max_pixels=10,
        pickable=True,
    )
    view = pdk.ViewState(latitude=39.5, longitude=-89, zoom=3.3)
    tooltip = {"text": "Trial {trial_id} ({place})\n{detail}"}
    deck = pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip)
    st.pydeck_chart(deck, height=420)


def show_chat():
    if not graph.model_ready():
        st.info(
            f"The chat needs Ollama running with `{graph.MODEL}`: run `ollama pull {graph.MODEL}`. "
            "Tables and the map work without it."
        )
        return

    if "agent" not in st.session_state:
        st.session_state.agent = graph.build_agent(graph.default_model())
        st.session_state.history = []
        st.session_state.shown = []

    st.caption(
        "Answers come only from fixed queries on the tables in this app. "
        "Ask about drought, harvest, forecasts or a single trial."
    )
    for turn in st.session_state.shown:
        with st.chat_message(turn["role"]):
            show_turn(turn)

    question = st.chat_input("Which trials should we check first?")
    if not question:
        return

    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"), st.spinner("Checking the data"):
        answer = graph.ask(st.session_state.agent, question, st.session_state.history)
        turn = {"role": "assistant", "text": answer.text, "tables": answer.tables}
        show_turn(turn)

    st.session_state.shown += [{"role": "user", "text": question, "tables": []}, turn]
    if answer.messages:
        st.session_state.history = answer.messages


def show_turn(turn):
    st.write(turn["text"])
    for table in turn["tables"]:
        st.dataframe(pd.DataFrame(table["rows"]), hide_index=True, width="stretch")


def main():
    dates = data.data_dates()
    trials = data.all_trials()
    overall = data.overall()

    st.title("Breeder Insights")
    st.caption(
        f"Data as of {dates['as_of']}. USDA reports through {dates['usda_latest_week']}, "
        f"Drought Monitor maps through {dates['usdm_latest_map']}."
    )

    droughts = (trials["drought_status"] == "drought").sum()
    analyzed = (trials["drought_status"] != "not analyzed").sum()
    check_first = (trials["forecast_priority"] == 1).sum()
    first, second, third = st.columns(3)
    first.metric("Trials with drought at pollination", f"{droughts} of {analyzed} analyzed")
    comparison = (
        f"{overall['pct_trials_harvested']}% vs {overall['usda_pct']}%"
        if overall
        else "No USDA report yet"
    )
    second.metric("Trials harvested vs USDA", comparison)
    third.metric("Open trials to check first", int(check_first))

    drought_tab, harvest_tab, forecast_tab, chat_tab = st.tabs(
        ["Drought", "Harvest vs USDA", "Harvest forecast", "Ask"]
    )

    with drought_tab:
        st.write("Drought Monitor class at each trial, in the pollination week and one week around it.")
        show_map(trials.assign(group=trials["drought_status"]), DROUGHT_LEGEND)
        order = {status: rank for rank, status in enumerate(DROUGHT_LEGEND)}
        ranked = trials.sort_values(
            ["drought_status", "usdm_worst_in_window"],
            key=lambda column: column.map(order) if column.name == "drought_status" else column,
            ascending=[True, False],
        )
        show_table(ranked, DROUGHT_TABLE)
        st.caption(data.LIMIT_DROUGHT)

    with harvest_tab:
        if overall:
            st.write(
                f"{overall['trials_harvested']} of {overall['trials']} trials are harvested. "
                "USDA is weighted by trials per state, so both sides cover the same places."
            )
        show_table(data.state_table(), STATE_TABLE)
        groups = [harvest_group(trial) for trial in trials.itertuples()]
        show_map(trials.assign(group=groups), HARVEST_LEGEND)
        analyzed = trials[trials["usda_status"] != "not analyzed"]
        show_table(analyzed, HARVEST_TABLE)
        st.caption(data.LIMIT_HARVEST)

    with forecast_tab:
        st.write(
            "Expected date is planting plus the zone median of days to harvest. "
            "Check first: past the window while the state is above 50% harvested."
        )
        rows = pd.DataFrame(data.forecast_report()["rows"])
        if rows.empty:
            st.info("Every analyzed trial is harvested.")
        else:
            for column in ("expected_harvest", "window_start", "window_end"):
                rows[column] = pd.to_datetime(rows[column])
            show_table(rows, FORECAST_TABLE)
        st.caption(data.LIMIT_FORECAST)
        groups = [forecast_group(trial) for trial in trials.itertuples()]
        show_map(trials.assign(group=groups), FORECAST_LEGEND)

    with chat_tab:
        show_chat()


main()
