"""v0.6.1: ondergrens alleen tot het 95e percentiel van de buitentemperatuur in stookuren."""
from analysis import Config, analyse
from simulation import season

S = season()
ANA = S[-60 * 24:]


def _line(r):
    d, f = r["design_temp"], r["foot_temp"]
    return lambda t: r["advice_supply_design"] + (r["advice_supply_foot"] - r["advice_supply_design"]) * (t - d) / (f - d)


def test_floor_range_below_heating_limit():
    r = analyse(ANA, Config(min_modulation=2350, advice_mode="weinig_starts"), S)
    assert r["floor_upto"] <= r["balance_point"]
    line = _line(r)
    assert line(r["floor_upto"]) >= r["supply_floor"] - 0.1
    for p in r["curve"]:
        if p["aanvoer"] is not None:
            assert line(p["buiten"]) >= p["aanvoer"] - 0.1


def test_full_range_reproduces_old_behaviour():
    old = analyse(ANA, Config(min_modulation=2350, advice_mode="weinig_starts", floor_quantile=1.0), S)
    new = analyse(ANA, Config(min_modulation=2350, advice_mode="weinig_starts"), S)
    assert new["advice_supply_foot"] <= old["advice_supply_foot"] + 0.05


def test_efficient_unchanged():
    a = analyse(ANA, Config(min_modulation=2350), S)
    b = analyse(ANA, Config(min_modulation=2350, floor_quantile=1.0), S)
    assert (a["advice_supply_design"], a["advice_supply_foot"]) == (b["advice_supply_design"], b["advice_supply_foot"])
