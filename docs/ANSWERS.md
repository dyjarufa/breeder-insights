# Answers

As of 2026-10-30. USDA reports through 2026-10-25. Drought Monitor maps through 2026-08-04.
Rebuild with `python -m pipeline.run`.

## 1. Which trials had drought around pollination?

**11 of the 34 analyzed trials.** Eight were in drought in the pollination week itself. Trials
110, 121 and 129 count only through a neighbor week.

| Trial | State | Pollination | That week | Worst of 3 weeks |
|---:|---|---|---|---|
| 103 | MS | 2026-05-31 | D3 | D3 |
| 108 | NE | 2026-07-15 | D2 | D2 |
| 117 | SD | 2026-07-22 | D2 | D2 |
| 139 | AR | 2026-06-15 | D2 | D2 |
| 113 | TX | 2026-05-28 | D1 | D1 |
| 114 | IA | 2026-07-22 | D1 | D1 |
| 132 | TX | 2026-05-15 | D1 | D1 |
| 136 | SD | 2026-07-19 | D1 | D1 |
| 110 | TX | 2026-05-28 | D0 | D1 |
| 121 | MN | 2026-07-13 | D0 | D1 |
| 129 | AR | 2026-06-18 | D0 | D1 |

Abnormally dry, which is not drought: 104, 105, 107, 118, 120, 122, 123, 127.
No drought: 102, 106, 112, 115, 119, 125, 126, 128, 133, 135, 138, 140, 141, 142, 143.
Not analyzed: 109, 111, 131, 134, 137.

**Method.** Pollination is planting plus 70 days, as the case states. Each coordinate is checked
against the weekly map polygons for the pollination week and one week on each side. D1 or worse
counts as drought, and D0 does not.

**Check.** In all 102 trial weeks, the class at the point exists in the official county statistics
for that week. This shows the two sources agree, not the condition of the field. Reproduce with
`python -m scripts.check_drought_counties`.

**Limitation.** The Drought Monitor is a broad map, so this shows risk, not confirmed damage.
Trials 103 and 132 also carry data warnings.

## 2. How does harvest at the trials compare with USDA?

**Ahead overall: 76.5% of trials harvested against 64.9% for USDA in the same states.** Without
trial 103, which probably lacks a record, the figures are 78.8% against 63.8%. USDA is weighted by
trials per state, so both sides cover the same places. Comparison date is the latest report of
each state.

| State | Trials harvested | Trials % | USDA % | Gap (points) |
|---|---:|---:|---:|---:|
| IA | 3 of 3 | 100 | 47 | +53 |
| NE | 2 of 2 | 100 | 55 | +45 |
| ND | 4 of 4 | 100 | 58 | +42 |
| SD | 2 of 3 | 67 | 44 | +23 |
| MI | 1 of 2 | 50 | 28 | +22 |
| KS | 2 of 2 | 100 | 79 | +21 |
| MO | 1 of 1 | 100 | 79 | +21 |
| MN | 3 of 4 | 75 | 65 | +10 |
| TX | 3 of 3 | 100 | 95 | +5 |
| AR | 2 of 2 | 100 | 100 | 0 |
| IN | 1 of 2 | 50 | 61 | -11 |
| IL | 2 of 4 | 50 | 74 | -24 |
| OH | 0 of 1 | 0 | 35 | -35 |
| MS | 0 of 1 | 0 | 100 | -100 |

Trial by trial, 19 of the 34 were harvested before their state reached 50%, at least 12 came
after it, and 3 are undetermined (117, 128, 142). Each trial's percentage for its harvest week is
in `trial_insights.usda_pct`.

**Why not only harvested trials.** Looking at the 26 harvested trials alone leaves out the latest
ones and overstates the lead.

**Limitation.** USDA values close each week and average a whole state. Each state has 1 to 4
trials, so one trial moves its gap by 25 to 100 points. Trials are not a sample of commercial
fields, so the table describes the gap and does not explain it. The -100 in MS comes from a
probable missing record, not a delay.

## 3. When will the open trials be ready?

**All seven trials with a forecast are past their expected date, so they are probably ready now.**
Trial 103 needs its record checked first.

| Priority | Trial | State | Expected | Window | Status | State harvested |
|---:|---:|---|---|---|---|---:|
| 1 | 121 | MN | 2026-10-11 | 09-30 to 10-22 | overdue | 65% |
| 1 | 106 | IL | 2026-10-13 | 10-02 to 10-24 | overdue | 74% |
| 2 | 117 | SD | 2026-10-12 | 10-01 to 10-23 | overdue | 44% |
| 2 | 128 | OH | 2026-10-14 | 10-03 to 10-25 | overdue | 35% |
| 3 | 119 | IN | 2026-10-23 | 10-12 to 11-03 | in window | 61% |
| 3 | 142 | MI | 2026-10-27 | 10-16 to 11-07 | in window | 28% |
| 3 | 126 | IL | 2026-10-28 | 10-17 to 11-08 | in window | 74% |
| Check | 103 | MS | none | none | probable missing record | 100% |

**Method.** Planting date plus the zone median of days to harvest. A zone with fewer than two
harvested trials uses the median of all trials. Priority 1 means past the window while the state
is above 50% harvested, so state pace does not explain the delay.

**How good it is.**

| Check | Result |
|---|---|
| Leave-one-out, whole season | Mean error 7.3 days |
| Weekly backtest, September | Mean error 14 to 15 days |
| Weekly backtest, 16 October | 3.1 days on 7 harvested trials; at least 7.8 with open trials |
| Window coverage, whole season | 64% to 73% |
| Window coverage, weekly backtest | 25% to 31% |

The ±11 days is a reference margin, not an 80% interval. Below 15 harvested trials the app gives
no date, because the backtest shows those early harvests do not represent the season.

**USDA curve.** Two simple uses were tested: the date the state reached the typical percentage,
with and without extrapolating its pace. Without extrapolation it ties the zone median at 12.5
days. Extrapolating gives 51.3 days. A hindsight test looked better (6.0 against 7.0 days on 25
trials) but used the whole season's curve. State calendar also does not explain the zone error (rank correlation -0.05,
20 trials). This covers only those simple uses in one season. USDA stays as context for priority.
Reproduce with `python -m scripts.compare_forecasts`.

**Limitation.** One season, trained on the earliest harvests, so dates lean early, by a median of
13 days in the backtest. From 25 September on, saying "next week" ties or beats the model on
harvested trials. Harvest dates also reflect logistics, not only readiness. The useful output on
this date is the check list, not an exact day. Prior seasons are the main fix.

## Data quality

Of 40 rows, 39 are trials. Nothing is dropped silently: each has a `dq_status` and a note.

| Status | Trials | Reason |
|---|---|---|
| corrected | 120 | Latitude and longitude were swapped |
| corrected | 140 | Exact duplicate row removed |
| warning | 103 | No harvest date after 222 days |
| warning | 132 | 166 days against a zone median of 144 |
| warning | 141 | 134 days against a zone median of 158 |
| excluded | 109, 131, 134, 137 | Coordinates outside the US, maturity zone 0 |
| excluded | 111 | Maturity zone 0, coordinates repeat trial 110 |

The case says all locations are in the US, but four coordinates are not.

## Assumptions to confirm with GDM

1. Are the points outside the US and zone 0 errors, or real trials?
2. What is the cut-off date of the file, and does an empty harvest date mean not harvested?
3. What is the real coordinate of trial 111?
4. Is D1 or worse, one week around pollination, the drought rule breeders want?
5. Is Azure or AWS preferred, and is there a shapefile of the maturity zones?
6. May trial data go to an external language model?
