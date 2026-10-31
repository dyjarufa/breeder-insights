from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRIALS_CSV = ROOT / "data" / "trials.csv"
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "breeder.duckdb"

# Default date of the business case answers. The weekly run passes its own with --as-of.
AS_OF = date(2026, 10, 30)

# Exercise assumption from the business case (section 4.3).
POLLINATION_DAYS = 70

# Drought is checked in the pollination week and in this many weeks on each side.
DROUGHT_WINDOW_WEEKS = 1

# Longest harvested trial took 168 days, so 200 days with no date is a missing record.
MAX_PLAUSIBLE_DAYS = 200

# Allowed distance from the zone median before days to harvest is flagged.
HARVEST_OUTLIER_DAYS = 20
