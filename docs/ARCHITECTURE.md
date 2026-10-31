# Architecture

**Principle: code calculates, the language model only explains.** The answers exist as tables
before any model runs, so the app stays correct and useful without one.

![Architecture diagram](architecture.png)

The same diagram as editable source:

```mermaid
flowchart LR
    subgraph sources[Sources]
        csv[Trial file]
        fcc[FCC area API<br/>coordinate to county]
        nass[USDA Quick Stats<br/>harvest progress]
        usdm[Drought Monitor<br/>weekly GeoJSON]
    end

    subgraph pipeline["Pipeline, one run per as-of date"]
        raw[Raw snapshots<br/>one per date or map]
        clean[clean.py<br/>dq_status on every trial]
        drought[drought.py<br/>class at the point]
        harvest[harvest.py<br/>trial vs state]
        forecast["forecast.py<br/>expected date, priority, backtest"]
    end

    db[(DuckDB<br/>swapped whole<br/>after each run)]

    subgraph app[Streamlit app]
        tables[Tables and map]
        tools[Fixed queries<br/>agent/tools.py]
        agent[LangGraph agent<br/>local Ollama model<br/>optional]
        log[JSONL log]
    end

    csv --> clean
    fcc --> clean
    nass --> raw
    usdm --> raw
    raw --> clean
    raw --> drought
    clean --> drought --> harvest --> forecast --> db
    db --> tools
    tools --> tables
    tools --> agent
    agent --> log
    breeder((Breeder)) --> tables
    breeder --> agent
    cron[GitHub Actions<br/>every Friday] -.-> pipeline
```

## Tables

| Table | Grain | Holds |
|---|---|---|
| `trials` | Trial | Clean trial, location, `dq_status`, `dq_notes` |
| `usda_harvest` | State and week | Corn grain percent harvested |
| `trial_drought` | Trial and week | Drought class at the point |
| `trial_insights` | Trial | One row with every answer |
| `state_harvest` | State | Trials harvested against USDA |
| `forecast_backtest` | Week | Model error against a naive rule |
| `run_info` | Run | Date of the run and of the newest sources |

## Decisions

| Decision | Why | Rejected |
|---|---|---|
| Every run takes one `as_of` date | The same date gives the same tables, and data published later is never used | Reading "the latest" |
| Raw responses are saved | Reruns need no API and the source of a number can be traced | Keeping only clean tables |
| Point in polygon | The question is about a location | County percentage, which blurs the location |
| Pollination week ±1 | 70 days is an approximation | Single week |
| `dq_status` instead of deleting | Breeders can see and fix problems | Silent cleaning |
| Median of days per zone | Explainable. One exploratory growing degree day test gained under 1 day; its script is not in this repo | Complex model on 26 examples |
| DuckDB | One file, real SQL, no server | Postgres for 7 small tables |
| Fixed queries, bound parameters | Numbers can be tested, and the model cannot write SQL | Text to SQL |
| One agent, four tools | Questions need one or two lookups | Several agents, RAG, vector store |
| Local model | The case is confidential, it costs nothing, and Gemini's free tier forbids confidential data | Free hosted APIs |
| Table comes from the tool, not the model | A wrong sentence cannot change the numbers shown | Model writes the table |

## Trust boundaries

- The model reaches data only through four read-only tools.
- Filters are bound parameters, and tool results are treated as data.
- Each tool returns the data date, the source and the limitation.
- Questions are logged locally with the tools used, tokens and latency. Logs stay out of git.

## Agent status

The loop, tools, error handling and chat screen are tested with a scripted model. The 13 reference
questions in `tests/test_reference_questions.py` have not run on a real model. See the README.
