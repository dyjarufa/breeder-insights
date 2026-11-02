# Breeder Insights

Combines GDM corn trials with the U.S. Drought Monitor and USDA harvest progress, so breeders can
see which trials had drought, how harvest compares with USDA and which open trials to check first.

**Code calculates, the language model only explains.** Every answer exists as a table before any
model runs.

## Results as of 2026-10-30

| Question | Answer |
|---|---|
| Which trials had drought around pollination? | 11 of the 34 analyzed |
| How does harvest compare with USDA? | Ahead: 76.5% of trials against 64.9% for USDA in the same states |
| When will open trials be ready? | All 7 with a forecast are past their expected date, so probably ready now |

This is one season of data: drought shows risk, not damage, and the forecast is a check list, not
an exact date. See [the full answers](docs/ANSWERS.md).

## How it works

![Architecture diagram](docs/architecture.png)

| Folder | Purpose |
|---|---|
| `pipeline/` | Loads the sources, cleans them and publishes the tables for one date |
| `agent/` | Fixed read-only queries and the optional chat |
| `app.py` | Interface with tables and maps |
| `scripts/` | Evidence behind the forecast and drought choices |
| `tests/` | Tests for the pipeline, queries, agent and app |
| `docs/` | Answers, architecture and production plan |

## Run it

You need a free [USDA Quick Stats key](https://quickstats.nass.usda.gov/api). Request it on that page;
it arrives by email within minutes.

### Option A: Docker (no Python needed)

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and open it.
2. Copy `.env.example` to `.env` and put your key after `NASS_API_KEY=`.
3. In a terminal, in this folder:

```bash
docker build -t breeder-insights .
docker run --rm --env-file .env -v breeder-data:/app/data -p 127.0.0.1:8501:8501 breeder-insights
```

4. Open http://localhost:8501. The first start takes a few minutes while it builds the tables.

### Option B: Python

1. Install Python 3.14 from [python.org](https://www.python.org/downloads/). On Windows, tick
   "Add python.exe to PATH".
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`) and put your key after `NASS_API_KEY=`.
3. In a terminal, in this folder:

```bash
python3.14 -m venv .venv                  # on Windows: py -3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt # on Windows: .venv\Scripts\pip
.venv/bin/python -m pipeline.run          # first run takes a few minutes
.venv/bin/streamlit run app.py            # then open http://localhost:8501
```

On Windows, use `.venv\Scripts\python` and `.venv\Scripts\streamlit` in place of `.venv/bin/...`.

The tests run with `.venv/bin/python -m pytest -q`.

This repository and the image hold confidential case data, so keep them private.

## Chat

The chat is optional and runs on a local model, so trial data stays on the machine. It has only
been tested with a scripted model, so treat it as unvalidated. To try it:

```bash
ollama serve
ollama pull qwen3.5:9b
.venv/bin/python -m pytest -m eval   # 13 reference questions
```

## Documentation

| Document | Content |
|---|---|
| [Answers](docs/ANSWERS.md) | Results, methods, data quality and open questions |
| [Architecture](docs/ARCHITECTURE.md) | Tables and design decisions, with what was rejected |
| [Production](docs/PRODUCTION.md) | How this grows to thousands of locations |
