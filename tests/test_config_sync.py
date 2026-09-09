import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
import config_sync as cs
from zones import ZoneEngine


CFG_ZONES = [{"zone_id": "A", "name": "a", "type": "display",
              "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]]}]
REMOTE = [{"zone_id": "B", "name": "b", "type": "staff",
           "polygon": [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]}]


def _cfg(url="https://x.supabase.co"):
    return {"camera": {"camera_id": "cam1", "zones": CFG_ZONES},
            "supabase": {"url": url, "service_key_env": "TEST_SB_KEY"}}


def test_no_creds_uses_config(tmp_path, monkeypatch):
    monkeypatch.delenv("TEST_SB_KEY", raising=False)
    zones, src = cs.resolve_zones(_cfg(), str(tmp_path / "c.json"))
    assert src == "config" and zones[0]["zone_id"] == "A"


def test_remote_wins_and_writes_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SB_KEY", "k")
    cache = str(tmp_path / "c.json")
    zones, src = cs.resolve_zones(_cfg(), cache, fetcher=lambda u, k, c: REMOTE)
    assert src == "supabase" and zones[0]["zone_id"] == "B"
    assert json.load(open(cache))["camera_id"] == "cam1"


def test_remote_down_falls_back_to_cache_then_config(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SB_KEY", "k")
    cache = str(tmp_path / "c.json")

    def boom(u, k, c):
        raise ConnectionError("isp down")

    # no cache yet -> config
    zones, src = cs.resolve_zones(_cfg(), cache, fetcher=boom)
    assert src == "config"
    # warm the cache, then go offline -> cache
    cs.resolve_zones(_cfg(), cache, fetcher=lambda u, k, c: REMOTE)
    zones, src = cs.resolve_zones(_cfg(), cache, fetcher=boom)
    assert src == "cache" and zones[0]["zone_id"] == "B"


def test_cache_for_other_camera_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SB_KEY", "k")
    cache = str(tmp_path / "c.json")
    cs.save_cache(cache, "other-cam", REMOTE)
    zones, src = cs.resolve_zones(_cfg(), cache, fetcher=lambda u, k, c: [])
    assert src == "config"


def test_empty_remote_does_not_override(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SB_KEY", "k")
    zones, src = cs.resolve_zones(_cfg(), str(tmp_path / "c.json"),
                                  fetcher=lambda u, k, c: [])
    assert src == "config"


def test_force_config_skips_remote(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SB_KEY", "k")
    called = []
    zones, src = cs.resolve_zones(_cfg(), str(tmp_path / "c.json"),
                                  fetcher=lambda *a: called.append(1) or REMOTE,
                                  force_config=True)
    assert src == "config" and not called


def test_zones_changed_ignores_formatting():
    a = [{"zone_id": "A", "name": "a", "type": "display", "polygon": [(0, 0), (1, 0), (1, 1)]}]
    b = [{"zone_id": "A", "name": "a", "type": "display", "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]}]
    assert not cs.zones_changed(a, b)
    b[0]["type"] = "staff"
    assert cs.zones_changed(a, b)


class FakeEmitter:
    dwell_thresholds = [5]
    def __init__(self):
        self.events = []
    def emit(self, etype, track_id, ts, zone_id=None, metadata=None):
        self.events.append((etype, track_id, zone_id, ts, metadata or {}))


def test_replace_zones_closes_open_visits_and_keeps_tracks():
    em = FakeEmitter()
    z = ZoneEngine(CFG_ZONES, em)
    z.update([{"track_id": 1, "point": (0.25, 0.5)}], ts=0)      # enter_site, enter A
    closed = z.replace_zones(REMOTE, ts=10)                        # A -> B geometry
    assert closed == 1
    ex = [e for e in em.events if e[0] == "exit_zone"][-1]
    assert ex[2] == "A" and ex[4]["dwell_s"] == 10 and ex[4]["closed_on_zone_update"]
    z.update([{"track_id": 1, "point": (0.25, 0.5)}], ts=11)     # same spot, now inside B
    types = [e[0] for e in em.events]
    assert types.count("enter_site") == 1          # no duplicate session
    assert em.events[-1][0] == "enter_zone" and em.events[-1][2] == "B"
