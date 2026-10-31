# Breeder Insights

Combines GDM corn trials with the U.S. Drought Monitor and USDA harvest progress, and shows the
results in a table, a map and an optional chat. Every number comes from code. The language
model can only choose a fixed query and explain its result.

| Read this | For |
|---|---|
| [docs/ANSWERS.md](docs/ANSWERS.md) | The three answers, data quality and open questions |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Diagram, tables and design decisions |
| [docs/PRODUCTION.md](docs/PRODUCTION.md) | How this would run in production |

## Run it

Needs Python 3.14 and a free [USDA Quick Stats key](https://quickstats.nass.usda.gov/api).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env              # then fill NASS_API_KEY
.venv/bin/python -m pipeline.run  # rebuilds data/breeder.duckdb as of 2026-10-30
.venv/bin/streamlit run app.py    # http://localhost:8501
```

Other date: `python -m pipeline.run --as-of 2026-10-23`. Future dates are rejected. Each date
keeps its own raw USDA file, so a rerun gives the same tables.

With Docker, after the pipeline:

```bash
docker build -t breeder-insights .
docker run --rm -p 127.0.0.1:8501:8501 breeder-insights
```

The image holds the confidential results, so keep it private.

## Test it

```bash
.venv/bin/python -m pytest -q             # pipeline, tools, agent loop and app
.venv/bin/python -m scripts.compare_forecasts  # evidence for the forecast choice
.venv/bin/python -m scripts.check_drought_counties  # drought classes against county statistics
```

## Optional chat

The app works without it. The chat runs on a local model, so trial data never leaves the machine:

```bash
ollama serve
ollama pull qwen3.5:9b
.venv/bin/python -m pytest -m eval   # 13 reference questions
```

**Status:** the agent loop, tools and chat screen are tested with a scripted model. They have
not run on the real model, because the model registry was blocked on the network available
during development. Treat the chat as unvalidated until the reference questions pass.
