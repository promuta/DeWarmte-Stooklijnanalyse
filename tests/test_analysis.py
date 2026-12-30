from analysis import Config, analyse, line_at
from chart import render_svg
from simulation import season

S = season()
ANA = S[-60 * 24:]
CUR = dict(current_design_set=line_at((-10, 45), (15, 30), -10),
           current_foot_set=line_at((-10, 45), (15, 30), 15),
           current_set_source="DeWarmte-stooklijn (S1/S2)", min_modulation=2350)


def test_heat_loss_recovered():
    r = analyse(ANA, Config(**CUR), S)
    assert r["status"] == "ok"
    assert abs(r["heat_loss_w_per_k"] - 160) < 12
    assert abs(r["emitter_k"] - 170) < 5


def test_advice_follows_required_supply():
    r = analyse(ANA, Config(**CUR), S)
    d, f = r["advice_supply_design"], r["advice_supply_foot"]
    dev = [d + (f - d) * (p["buiten"] + 10) / 25 - p["benodigd"]
           for p in r["day_points"] if p["in_berekening"]]
    assert min(dev) > 0            # lijn nergens onder de benodigde aanvoer (marge 1 K)
    assert sum(dev) / len(dev) < 2.0


def test_weinig_starts_respects_floor():
    """Ondergrens geldt tot floor_upto (sinds 0.6.1), niet tot het voetpunt."""
    r = analyse(ANA, Config(**CUR, advice_mode="weinig_starts"), S)
    d, f = r["advice_supply_design"], r["advice_supply_foot"]
    td, tf = r["design_temp"], r["foot_temp"]
    line = lambda t: d + (f - d) * (t - td) / (tf - td)
    floor_pts = [p for p in r["curve"] if p["bron"] == "ondergrens"]
    assert floor_pts
    for p in floor_pts:
        assert p["buiten"] <= r["floor_upto"] + 1e-9
        assert line(p["buiten"]) >= r["supply_floor"] - 0.1


def test_current_line_and_chart_period():
    r = analyse(ANA, Config(**CUR), S)
    assert (r["current_supply_design"], r["current_supply_foot"]) == (45.0, 30.0)
    assert r["chart_days"] == 273 and r["chart_run_hours"] == len(r["run_points"])


def test_insufficient_data():
    assert analyse(ANA, Config(**CUR, min_days=100))["status"] == "onvoldoende data"


def test_chart_renders():
    r = analyse(ANA, Config(**CUR), S)
    svg = render_svg(r, -10, 15)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "onvoldoende" in render_svg({}, -10, 15)
