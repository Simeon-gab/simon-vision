import sys, pathlib
import pytest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "edge"))
sys.path.insert(0, str(ROOT / "scripts"))
import doctor
import rollup_supabase as rs


GOOD = {
    "site_id": "s1",
    "cameras": [{"camera_id": "aaaaaaaa-1", "rtsp_url": "rtsp://admin:x@10.0.0.5:554/s1",
                 "zones": [{"zone_id": "z1"}]}],
    "supabase": {"url": "https://ref.supabase.co", "service_key_env": "SB_TEST_KEY"},
    "buffer": {"sqlite_path": "/var/lib/simon-vision/outbox.db"},
}


def test_validate_config_clean(monkeypatch):
    monkeypatch.setenv("SB_TEST_KEY", "k")
    assert doctor.validate_config(GOOD) == []


def test_validate_config_flags_placeholders(monkeypatch):
    monkeypatch.delenv("SB_TEST_KEY", raising=False)
    cfg = {**GOOD,
           "cameras": [{"camera_id": "bbbbbbbb-2", "rtsp_url": "rtsp://user:pass@1.2.3.4/x",
                        "zones": [{"zone_id": "REPLACE-ZONE-UUID"}]}],
           "supabase": {"url": "https://YOUR-PROJECT.supabase.co"}}
    problems = doctor.validate_config(cfg)
    fatal = [p for p in problems if not p.startswith("warn:")]
    warns = [p for p in problems if p.startswith("warn:")]
    assert any("rtsp_url is a placeholder" in p for p in fatal)
    assert any("placeholder zone ids" in p for p in warns)
    assert any("supabase.url" in p for p in warns)
    assert any("service key" in p for p in warns)


def test_validate_config_missing_essentials():
    problems = doctor.validate_config({})
    assert any("site_id" in p for p in problems)
    assert any("no cameras" in p for p in problems)
    assert any("sqlite_path" in p for p in problems)


def test_sites_to_roll_all_or_pinned():
    rows = [{"site_id": "a"}, {"site_id": "b"}]
    assert rs.sites_to_roll(rows, None) == ["a", "b"]
    assert rs.sites_to_roll(rows, "b") == ["b"]
    with pytest.raises(SystemExit):
        rs.sites_to_roll(rows, "zzz")
