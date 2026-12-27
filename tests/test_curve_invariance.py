"""Advieslijn hangt niet af van de punten waarop hij wordt uitgedrukt (v0.5.7)."""
import pytest

from analysis import Config, analyse, line_at
from simulation import season

S = season()
ANA = S[-60 * 24:]
POINTS = [(-10, 15), (-5, 10), (-15, 20), (-10, 10), (-5, 15), (0, 15), (-20, 5)]
PROBES = (-10, -5, 0, 5, 10)


def _line(r, d, f):
    return lambda t: line_at((d, r["advice_supply_design"]), (f, r["advice_supply_foot"]), t)


@pytest.mark.parametrize("mode", ["efficient", "weinig_starts"])
def test_same_line_for_any_expression_points(mode):
    ref = None
    for d, f in POINTS:
        r = analyse(ANA, Config(design_temp=d, foot_temp=f, min_modulation=2350,
                                advice_mode=mode, min_supply=0, max_supply=99), S)
        assert r["status"] == "ok", (d, f, r["messages"])
        line = _line(r, d, f)
        vals = [line(t) for t in PROBES]
        if ref is None:
            ref = vals
        # alleen afronding (0,1 K op de uitdrukpunten) mag verschil geven
        assert vals == pytest.approx(ref, abs=0.15), (mode, d, f)


@pytest.mark.parametrize("mode", ["efficient", "weinig_starts"])
def test_line_never_below_required_in_range(mode):
    r = analyse(ANA, Config(min_modulation=2350, advice_mode=mode), S)
    line = _line(r, -10, 15)
    lo, hi = r["advice_range"]
    for p in r["curve"]:
        if p["aanvoer"] is not None and lo <= p["buiten"] <= hi:
            assert line(p["buiten"]) >= p["aanvoer"] - 0.1, (mode, p)


def test_cover_temp_is_the_knob():
    cold = analyse(ANA, Config(cover_temp=-15, min_modulation=2350, advice_mode="weinig_starts"), S)
    mild = analyse(ANA, Config(cover_temp=-5, min_modulation=2350, advice_mode="weinig_starts"), S)
    assert cold["advice_range"][0] == -15 and mild["advice_range"][0] == -5
    assert _line(cold, -10, 15)(-15) >= _line(mild, -10, 15)(-15) - 0.1


def test_range_ends_at_heating_limit():
    r = analyse(ANA, Config(min_modulation=2350), S)
    assert r["advice_range"][1] == r["balance_point"]
    assert max(p["buiten"] for p in r["curve"]) <= r["balance_point"]


def test_clamp_is_reported():
    r = analyse(ANA, Config(min_modulation=2350, foot_temp=20, min_supply=25), S)
    assert r["advice_supply_foot"] == 25
    assert any("begrensd" in m for m in r["messages"])
