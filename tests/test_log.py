import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "edge" / "pipeline"))
import log


def test_text_line_has_tag_message_and_fields():
    log._CONTEXT.clear()
    line = log.format_line("info", "hb", "status=ok", {"fps": 7.5}, as_json=False)
    assert line == "[hb] status=ok (fps=7.5)"
    assert log.format_line("warn", "zones", "remote fetch failed", {}, as_json=False) \
        == "[zones] WARN: remote fetch failed"


def test_json_line_is_parseable_and_carries_bound_context():
    log._CONTEXT.clear()
    log.bind(camera="1861f79a", ignored=None)
    rec = json.loads(log.format_line("info", "hb", "ok", {"fps": 7.5, "buffer": 3},
                                     as_json=True, ts=0))
    assert rec == {"ts": "1970-01-01T00:00:00Z", "level": "info", "tag": "hb",
                   "msg": "ok", "camera": "1861f79a", "fps": 7.5, "buffer": 3}
    log._CONTEXT.clear()


def test_json_mode_from_env(monkeypatch):
    monkeypatch.setenv("SIMON_LOG", "json")
    assert log.json_mode()
    monkeypatch.setenv("SIMON_LOG", "text")
    assert not log.json_mode()
