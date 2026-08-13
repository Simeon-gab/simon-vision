import sys, pathlib
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
from anomaly import AnomalyMonitor, is_open

LAGOS = ZoneInfo("Africa/Lagos")
HOURS = {"mon": ["09:00", "19:00"], "sat": ["10:00", "18:00"], "sun": None}


class FakeEmitter:
    dwell_thresholds = [60]
    def __init__(self):
        self.events = []
    def emit(self, etype, track_id, ts, zone_id=None, metadata=None):
        self.events.append((etype, track_id, zone_id, metadata or {}))


def test_is_open_basic_and_closed_day():
    assert is_open(datetime(2026, 8, 10, 12, 0, tzinfo=LAGOS), HOURS)   # Mon noon
    assert not is_open(datetime(2026, 8, 10, 20, 0, tzinfo=LAGOS), HOURS)  # Mon night
    assert not is_open(datetime(2026, 8, 16, 12, 0, tzinfo=LAGOS), HOURS)  # Sun (null)
    assert not is_open(datetime(2026, 8, 11, 12, 0, tzinfo=LAGOS), HOURS)  # Tue missing


def test_is_open_overnight_span():
    hours = {"fri": ["20:00", "02:00"]}
    assert is_open(datetime(2026, 8, 14, 23, 0, tzinfo=LAGOS), hours)
    assert not is_open(datetime(2026, 8, 14, 12, 0, tzinfo=LAGOS), hours)


def _ts(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=LAGOS).timestamp()


def test_after_hours_entry_emits_anomaly():
    em = FakeEmitter()
    mon = AnomalyMonitor(em, "Africa/Lagos", HOURS)
    mon.emit("enter_site", track_id=1, ts=_ts(2026, 8, 10, 23))  # Mon 23:00
    types = [e[0] for e in em.events]
    assert types == ["enter_site", "anomaly"]
    assert em.events[1][3] == {"kind": "after_hours"}


def test_open_hours_entry_is_clean():
    em = FakeEmitter()
    mon = AnomalyMonitor(em, "Africa/Lagos", HOURS)
    mon.emit("enter_site", track_id=1, ts=_ts(2026, 8, 10, 12))  # Mon noon
    assert [e[0] for e in em.events] == ["enter_site"]


def test_restricted_zone_entry_emits_anomaly():
    em = FakeEmitter()
    mon = AnomalyMonitor(em, "Africa/Lagos", HOURS, restricted_zone_ids={"Z-R"})
    mon.emit("enter_zone", track_id=1, ts=_ts(2026, 8, 10, 12), zone_id="Z-R")
    mon.emit("enter_zone", track_id=1, ts=_ts(2026, 8, 10, 12), zone_id="Z-OK")
    anomalies = [e for e in em.events if e[0] == "anomaly"]
    assert len(anomalies) == 1
    assert anomalies[0][2] == "Z-R"
    assert anomalies[0][3] == {"kind": "restricted_zone"}


def test_no_business_hours_disables_after_hours_check():
    em = FakeEmitter()
    mon = AnomalyMonitor(em, "UTC", None)
    mon.emit("enter_site", track_id=1, ts=_ts(2026, 8, 16, 3))  # any time
    assert [e[0] for e in em.events] == ["enter_site"]


def test_passthrough_preserves_dwell_thresholds():
    em = FakeEmitter()
    mon = AnomalyMonitor(em, "UTC", None)
    assert mon.dwell_thresholds == [60]
