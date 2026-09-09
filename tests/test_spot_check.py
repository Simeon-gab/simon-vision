import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import spot_check as sc


def test_error_pct():
    assert sc.error_pct(40, 44) == 10.0
    assert sc.error_pct(40, 36) == 10.0
    assert sc.error_pct(0, 0) is None
    assert sc.error_pct(0, 3) == 100.0


def test_summary_gates_on_count_and_median():
    rows = [{"error_pct": e} for e in ["5", "8", "12", "3", "9", "7", "6", "11", "4", "10"]]
    s = sc.summary(rows)
    assert "10 checks" in s and "median abs error 7.5%" in s and "exit MET" in s
    assert "not met" in sc.summary(rows[:5])
    assert "no checks yet" == sc.summary([])
    # six bad hours among sixteen drag the median to 10.5% -> gate fails
    bad = rows + [{"error_pct": e} for e in ["30", "35", "40", "45", "50", "55"]]
    assert "not met" in sc.summary(bad)
