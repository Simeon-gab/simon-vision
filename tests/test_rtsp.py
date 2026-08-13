import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
from rtsp import backoff_delay, health_status, LatestFrame


def test_backoff_doubles_and_caps():
    assert backoff_delay(0) == 1.0
    assert backoff_delay(1) == 2.0
    assert backoff_delay(3) == 8.0
    assert backoff_delay(10) == 60.0   # capped
    assert backoff_delay(100) == 60.0  # no overflow blowup


def test_health_camera_down_when_disconnected_or_stalled():
    assert health_status(False, 0.1, 8.0, 8, 0) == "camera_down"
    assert health_status(True, None, 8.0, 8, 0) == "camera_down"
    assert health_status(True, 30.0, 8.0, 8, 0) == "camera_down"  # frames stale


def test_health_sync_lag_beats_degraded():
    assert health_status(True, 0.1, 1.0, 8, 9999) == "sync_lag"


def test_health_degraded_on_low_processed_fps():
    assert health_status(True, 0.1, 2.0, 8, 0) == "degraded"
    assert health_status(True, 0.1, 7.5, 8, 0) == "ok"


def test_health_ok_without_fps_sample_yet():
    assert health_status(True, 0.1, None, 8, 0) == "ok"


def test_latest_frame_hands_out_each_frame_once():
    lf = LatestFrame()
    assert lf.take() == (None, None)          # nothing yet
    lf.put("f1", 1.0)
    assert lf.take() == ("f1", 1.0)
    assert lf.take() == (None, None)          # same frame not re-served
    lf.put("f2", 2.0)
    lf.put("f3", 3.0)                         # f2 superseded before consumption
    assert lf.take() == ("f3", 3.0)
    assert lf.last_ts == 3.0
