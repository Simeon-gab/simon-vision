import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
from zones import ZoneEngine, point_in_poly


class FakeEmitter:
    dwell_thresholds = [5]
    def __init__(self):
        self.events = []
    def emit(self, etype, track_id, ts, zone_id=None, metadata=None):
        self.events.append((etype, track_id, zone_id, ts, metadata or {}))


ZONES = [
    {"zone_id": "L", "name": "left", "type": "display",
     "polygon": [(0, 0), (0.5, 0), (0.5, 1), (0, 1)]},
    {"zone_id": "Q", "name": "queue", "type": "queue",
     "polygon": [(0.5, 0), (1, 0), (1, 1), (0.5, 1)]},
]


def test_point_in_poly():
    sq = [(0, 0), (1, 0), (1, 1), (0, 1)]
    assert point_in_poly((0.5, 0.5), sq)
    assert not point_in_poly((1.5, 0.5), sq)


def test_enter_exit_and_crossing():
    em = FakeEmitter()
    z = ZoneEngine(ZONES, em)
    z.update([{"track_id": 1, "point": (0.25, 0.5)}], ts=0)   # enter site + left
    z.update([{"track_id": 1, "point": (0.75, 0.5)}], ts=2)   # cross into queue
    types = [e[0] for e in em.events]
    assert types == ["enter_site", "enter_zone", "exit_zone", "enter_zone", "queue_join"]
    dwell = [e for e in em.events if e[0] == "exit_zone"][0][4]["dwell_s"]
    assert dwell == 2


def test_dwell_threshold_fires_once():
    em = FakeEmitter()
    z = ZoneEngine(ZONES, em)
    for t in range(0, 8):
        z.update([{"track_id": 1, "point": (0.25, 0.5)}], ts=float(t))
    fires = [e for e in em.events if e[0] == "dwell_threshold"]
    assert len(fires) == 1 and fires[0][4]["threshold_s"] == 5


def test_track_loss_closes_zones_before_exit_site():
    em = FakeEmitter()
    z = ZoneEngine(ZONES, em, lost_after_s=1.0)
    z.update([{"track_id": 1, "point": (0.25, 0.5)}], ts=0)
    z.update([], ts=5.0)   # track vanished while inside "left"
    types = [e[0] for e in em.events]
    assert types[-2:] == ["exit_zone", "exit_site"]
    assert em.events[-2][4].get("closed_on_track_loss") is True
