"""Advieslijn: voetpunt (S2) heeft geen invloed, ontwerptemperatuur (S1) bepaalt het bereik."""
import pytest

from analysis import Config, analyse, line_at
from simulation import season

S = season()
ANA = S[-60 * 24:]
PROBES = (-10, -5, 0, 5, 10)
WIDE = dict(min_supply=0, max_supply=99, min_modulation=2350)


def _line(r):
    d, f = r["design_temp"], r["foot_temp"]
    return lambda t: line_at((d, r["advice_supply_design"]), (f, r["advice_supply_foot"]), t)


@pytest.mark.parametrize("mode", ["efficient", "weinig_starts"])
@pytest.mark.parametrize("design", [-15, -10, -5])
def test_foot_point_has_no_influence(mode, design):
    ref = None
    for foot in (5, 10, 15, 20):
        r = analyse(ANA, Config(design_temp=design, foot_temp=foot, advice_mode=mode, **WIDE), S)
        assert r["status"] == "ok", (design, foot, r["messages"])
        vals = [_line(r)(t) for t in PROBES]
        ref = ref or vals
        assert vals == pytest.approx(ref, abs=0.15), (mode, design, foot)


@pytest.mark.parametrize("mode", ["efficient", "weinig_starts"])
@pytest.mark.parametrize("design", [-15, -10, -5])
def test_design_temp_sets_coverage(mode, design):
    r = analyse(ANA, Config(design_temp=design, advice_mode=mode, **WIDE), S)
    assert r["advice_range"][0] == design
    line = _line(r)
    for p in r["curve"]:
        if p["aanvoer"] is not None:
            assert line(p["buiten"]) >= p["aanvoer"] - 0.1, (mode, design, p)


def test_result_exposes_points():
    r = analyse(ANA, Config(**WIDE), S)
    assert (r["design_temp"], r["foot_temp"]) == (-10.0, 15.0)


def test_range_ends_at_heating_limit():
    r = analyse(ANA, Config(min_modulation=2350), S)
    assert r["advice_range"][1] == r["balance_point"]


def test_min_supply_does_not_shift_line():
    """v0.6.0: minimale aanvoer begrenst het moment, niet S1/S2 (anders verschuift de lijn)."""
    free = analyse(ANA, Config(min_modulation=2350, foot_temp=20, min_supply=0), S)
    capped = analyse(ANA, Config(min_modulation=2350, foot_temp=20, min_supply=25), S)
    assert capped["advice_supply_design"] == free["advice_supply_design"]
    assert capped["advice_supply_foot"] == free["advice_supply_foot"] < 25
    assert any("minimale aanvoer" in m for m in capped["messages"])
