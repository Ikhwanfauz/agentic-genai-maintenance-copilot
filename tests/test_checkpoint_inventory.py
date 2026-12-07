import sqlite3

import pytest

from app.agent.checkpoint_admin import sqlite_inventory


def test_inventory_reads_frozen_sqlite_without_modifying_it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "legacy.sqlite"
    connection = sqlite3.connect(source)
    try:
        connection.execute("CREATE TABLE checkpoints (thread_id TEXT)")
        connection.executemany("INSERT INTO checkpoints VALUES (?)", [("one",), ("one",), ("two",)])
        connection.commit()
    finally:
        connection.close()
    original = source.read_bytes()
    assert sqlite_inventory(source) == (3, 2)
    assert source.read_bytes() == original
    assert set(tmp_path.iterdir()) == {source}

    (tmp_path / "legacy.sqlite-wal").touch()
    with pytest.raises(ValueError, match="frozen copy"):
        sqlite_inventory(source)
