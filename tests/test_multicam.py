import sys, pathlib
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge"))
from main import select_camera
import run_site


def _cfg(cams):
    return {"cameras": cams, "buffer": {"sqlite_path": "/var/lib/sv/outbox.db"}}


CAM_A = {"camera_id": "aaaaaaaa-0000-0000-0000-000000000001", "rtsp_url": "rtsp://a", "zones": []}
CAM_B = {"camera_id": "bbbbbbbb-0000-0000-0000-000000000002", "rtsp_url": "rtsp://b", "zones": []}


def test_legacy_single_camera_block_passes_through():
    cfg = {"camera": CAM_A, "buffer": {"sqlite_path": "outbox.db"}}
    out = select_camera(cfg)
    assert out["camera"] is CAM_A and out["buffer"]["sqlite_path"] == "outbox.db"


def test_single_entry_list_needs_no_flag_and_keeps_buffer_path():
    out = select_camera(_cfg([CAM_A]))
    assert out["camera"] == CAM_A
    assert out["buffer"]["sqlite_path"] == "/var/lib/sv/outbox.db"


def test_multi_camera_requires_flag_and_gets_own_outbox():
    with pytest.raises(SystemExit):
        select_camera(_cfg([CAM_A, CAM_B]))
    out = select_camera(_cfg([CAM_A, CAM_B]), CAM_B["camera_id"])
    assert out["camera"] == CAM_B
    assert out["buffer"]["sqlite_path"] == "/var/lib/sv/outbox-bbbbbbbb.db"
    # the original config is not mutated (the supervisor reuses it)
    assert "camera" not in _cfg([CAM_A, CAM_B])


def test_unknown_camera_id_is_an_error():
    with pytest.raises(SystemExit):
        select_camera(_cfg([CAM_A, CAM_B]), "nope")


def test_supervisor_lists_cameras_from_either_shape():
    assert run_site.camera_ids(_cfg([CAM_A, CAM_B])) == [CAM_A["camera_id"], CAM_B["camera_id"]]
    assert run_site.camera_ids({"camera": CAM_A}) == [CAM_A["camera_id"]]


def test_child_backoff_doubles_and_resets(monkeypatch):
    c = run_site.Child("cfg.yaml", CAM_A["camera_id"], [])

    class Dead:
        pid = 1
        def poll(self):
            return 1

    # a dead child schedules a restart with growing backoff
    c.proc = Dead(); c.started_at = 100.0
    c.poll(now=101.0)
    assert c.proc is None and c.next_start == 103.0 and c.backoff == 4.0
    c.proc = Dead(); c.started_at = 103.0
    c.poll(now=104.0)
    assert c.next_start == 108.0 and c.backoff == 8.0

    class Alive:
        pid = 2
        def poll(self):
            return None

    # a long healthy run resets the backoff
    c.proc = Alive(); c.started_at = 0.0
    c.poll(now=run_site.HEALTHY_AFTER_S + 1)
    assert c.backoff == run_site.BACKOFF_MIN_S
