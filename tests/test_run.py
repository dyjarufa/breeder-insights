from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest

from pipeline.run import main, publish_tables, save_table


def test_a_future_date_is_rejected():
    with pytest.raises(ValueError, match="in the future"):
        main(date.today() + timedelta(days=1))


def test_rerun_replaces_the_table(tmp_path):
    db_path = tmp_path / "test.duckdb"
    save_table("trials", pd.DataFrame({"trial_id": [1]}), db_path)
    save_table("trials", pd.DataFrame({"trial_id": [2]}), db_path)

    with duckdb.connect(str(db_path)) as db:
        assert db.execute("SELECT trial_id FROM trials").fetchall() == [(2,)]


def test_publish_replaces_every_table_and_leaves_no_temporary_file(tmp_path):
    db_path = tmp_path / "test.duckdb"
    save_table("old_table", pd.DataFrame({"a": [1]}), db_path)

    publish_tables({"trials": pd.DataFrame({"trial_id": [2]})}, db_path)

    with duckdb.connect(str(db_path)) as db:
        assert db.execute("SHOW TABLES").fetchall() == [("trials",)]
    assert [path.name for path in tmp_path.iterdir()] == ["test.duckdb"]


def test_failed_publish_keeps_the_previous_run(tmp_path):
    db_path = tmp_path / "test.duckdb"
    save_table("trials", pd.DataFrame({"trial_id": [1]}), db_path)

    with pytest.raises(duckdb.Error):
        publish_tables({"bad name": pd.DataFrame({"trial_id": [2]})}, db_path)

    with duckdb.connect(str(db_path)) as db:
        assert db.execute("SELECT trial_id FROM trials").fetchall() == [(1,)]
