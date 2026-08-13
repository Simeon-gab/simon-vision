import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
from buffer import LocalBuffer, trim_synced


def test_buffer_roundtrip_and_depth(tmp_path):
    b = LocalBuffer(str(tmp_path / "outbox.db"))
    b.put({"event_type": "enter_site"})
    b.put_heartbeat({"status": "ok"})
    assert b.depth() == 2


def test_trim_deletes_only_old_synced_rows(tmp_path):
    b = LocalBuffer(str(tmp_path / "outbox.db"))
    db = b.db
    db.execute("insert into outbox (kind, payload, synced, created_at) values "
               "('event', '{}', 1, datetime('now', '-10 days'))")   # old, synced
    db.execute("insert into outbox (kind, payload, synced, created_at) values "
               "('event', '{}', 0, datetime('now', '-30 days'))")   # old, UNSYNCED
    db.execute("insert into outbox (kind, payload, synced, created_at) values "
               "('event', '{}', 1, datetime('now'))")               # new, synced
    db.commit()

    assert trim_synced(db, older_than_days=7) == 1
    remaining = db.execute("select count(*) from outbox").fetchone()[0]
    assert remaining == 2
    # the month-old unsynced row survives — offline data is never dropped
    assert db.execute("select count(*) from outbox where synced = 0").fetchone()[0] == 1


def test_bare_filename_buffer_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = LocalBuffer("outbox.db")   # no directory component — must not crash
    b.put({"event_type": "enter_site"})
    assert b.depth() == 1
