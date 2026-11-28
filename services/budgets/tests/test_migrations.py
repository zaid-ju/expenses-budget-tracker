# Tests for the migration runner: order, run-once, and rollback on failure.

import pytest

from fakes import FakeConnection
from migrate import apply_migrations


@pytest.fixture
def migrations_folder(tmp_path):
    (tmp_path / "002_second.sql").write_text("ALTER TABLE t ADD c INT;")
    (tmp_path / "001_first.sql").write_text("CREATE TABLE t (id INT);")
    (tmp_path / "notes.txt").write_text("not a migration")
    return tmp_path


def test_new_migrations_run_in_name_order(migrations_folder):
    # results: create table (nothing), SELECT version (nothing applied yet)
    connection = FakeConnection(results=[[], []])
    assert apply_migrations(connection, migrations_folder) == ["001_first.sql", "002_second.sql"]
    sql = connection.all_sql()
    assert sql.index("CREATE TABLE t (id INT);") < sql.index("ALTER TABLE t ADD c INT;")


def test_only_new_migrations_run_and_are_recorded(migrations_folder):
    connection = FakeConnection(results=[[], [{"version": "001_first.sql"}]])
    assert apply_migrations(connection, migrations_folder) == ["002_second.sql"]
    assert "CREATE TABLE t (id INT);" not in connection.all_sql()
    record = ("INSERT INTO schema_migrations (version) VALUES (%s)", ("002_second.sql",))
    assert record in connection.executed


def test_second_start_applies_nothing(migrations_folder, capsys):
    connection = FakeConnection(
        results=[[], [{"version": "001_first.sql"}, {"version": "002_second.sql"}]]
    )
    assert apply_migrations(connection, migrations_folder) == []
    assert "up to date" in capsys.readouterr().out


def test_failed_migration_is_rolled_back_and_not_recorded(migrations_folder):
    connection = FakeConnection(results=[[], []], fail_on="ALTER TABLE")
    with pytest.raises(RuntimeError):
        apply_migrations(connection, migrations_folder)
    assert connection.rollbacks == 1
    recorded = []
    for sql, params in connection.executed:
        if "INSERT INTO schema_migrations" in sql:
            recorded.append(params)
    assert recorded == [("001_first.sql",)]  # 002 was not recorded
