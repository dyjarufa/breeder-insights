# Production scenario

This exercise runs on one machine at no cost, with 39 trials and one season. This is how it would
grow to thousands of locations, several seasons and more data sources.

**Target on Azure:** a scheduled Container Apps job runs the pipeline, Blob Storage keeps raw files
and each published database, and a Container App behind Entra ID serves the interface. The same
Docker image and the same `--as-of` command run in both.

| Topic | Today | In production |
|---|---|---|
| **Orchestration** | GitHub Actions every Friday, with manual reruns by date | Start as a Container Apps job. Move to Data Factory or Airflow as weather and other sources arrive, with one pipeline per source and retries per step |
| **Incremental processing** | USDM maps cached by date, USDA snapshot per run, derived tables rebuilt | Partition by season and week. Each run handles only new maps, new reports and changed trials, and writes by key, so reruns are safe. A full rebuild of one season stays available |
| **Data quality** | `dq_status` per trial. Runs stop on missing USDA data, a repeated state and week, a percentage outside 0-100 or conflicting trial rows | Add a weekly quality report to breeders, plus checks on row counts and non-decreasing USDA percentages |
| **Monitoring** | Failed workflow emails the owner, `run_info` shows data age | Alert when USDA or USDM data is late, when a run fails, and when forecast error rises at the end of a season |
| **Lineage** | Raw files by date, `run_info`, `dq_notes`, git history | Record the commit and source file hashes in `run_info`, and keep each published database |
| **Governance** | Sources and limits stated in every answer | A named data owner, one definition of drought and of harvest, versioned rules, and trial file delivered by GDM's system of record |
| **Security** | Secrets in `.env` or GitHub Secrets, read-only queries, local port only | Key Vault, managed identity, Entra ID, private network, no public image |
| **Storage** | DuckDB file swapped whole | Parquet in Blob Storage by season and week, with versioning and cooler tiers for old raw files. DuckDB reads it for batch work. Postgres or Synapse serves the app once many users share it |
| **Reliability** | A run replaces the database only after every step ends. Rerunning a date gives identical tables | Add retries on source calls and one-click rollback to the previous database |
| **Cost** | Zero | A small Container App, a weekly job and storage should stay low. Confirm with the Azure calculator before committing to a figure |

## What changes at scale

- **Thousands of locations.** Today each trial is tested against each polygon in Python. Use one
  spatial join per map on unique locations, and keep the result, because a published map does not
  change. Replace the FCC calls with a local county boundary file.
- **Several seasons.** Add `season` to every table and keep the trial file of each date. Train the
  forecast on past seasons and test it by holding out a whole season.
- **Weather and new datasets.** Each source follows the same contract: raw snapshot by date,
  publication date for `as_of`, quality checks, one table keyed by location and date. Weather
  enters the forecast only if a season hold-out shows a gain.
- **Downstream analytics and AI.** Publish versioned tables and a read API, so dashboards, notebooks
  and agents share one definition of each number. New agent abilities arrive as new tested tools.

## Language model

A company-approved endpoint such as Azure OpenAI, or a local model, would serve the chat under
terms that do not train on trial data. Run the reference questions on every change of model or
prompt, and sample logged answers for review. The app must keep working when the model is down.

## Integration with breeders' work

- Friday email or Teams message with the priority list and new drought cases.
- Links from the breeder's trial system to the trial in this app.
- A way for breeders to correct a date or a coordinate at the source, so fixes are not lost.

## Next improvements, in order

1. Load prior seasons. This removes the early-season bias of the forecast and enables a real test.
2. Replace coordinates and zones with official sources.
3. Test USDA curves from past years to read how late a state is running.
4. Compare with county or nearby weather data, where trial-level detail would add value.

## Known limits

- Rerunning a past date with today's trial file raises warnings for later harvests, and keeps
  trials that were not planted yet. Production should keep the trial file of each date.
- USDM release dates assume a Thursday publication.
- Weekly runs depend on the USDA API, the Drought Monitor and the FCC API being available.
- The pipeline handles one season: USDA is requested for the year of the as-of date, and the trial
  file has no season column.
- The weekly job has not run on GitHub yet. Its pipeline and test steps were run by hand from a
  clean copy.
- The weekly job keeps the database and the USDA file as artifacts for 90 days. Nothing deploys
  them, so the local app needs the database copied by hand.
