"""v0.8.3: grafiek vlak buiten S1/S2; gemeten bereik uit uurdata; capaciteitsuren."""
import types

import learn
from chart import render_svg


def test_chart_draws_flat_outside_points():
    res = {"dewarmte_curve": {"s1": [-3.0, 42.0], "s2": [9.0, 30.0]},
           "recommended_curve": {"s1": [-10.0, 39.5], "s2": [11.0, 29.0]},
           "current_supply_design": 42.0, "current_supply_foot": 30.0,
           "advice_supply_design": 39.5, "advice_supply_foot": 29.0,
           "day_points": [{"datum": "2026-12-01", "buiten": 2.0, "benodigd": 33.0, "vermogen_w": 4000,
                           "in_berekening": True}]}
    svg = render_svg(res, -10, 15)
    assert svg.count("<polyline") >= 2 and "S1 42,0" in svg and "S2 29,0" in svg


def test_dw_line_flat():
    f = learn._dw_line({"current_curve_source": "DeWarmte-stooklijn (S1/S2)",
                        "dewarmte_curve": {"s1": (-3.0, 42.0), "s2": (9.0, 30.0)}})
    assert f(-8) == 42.0 and f(12) == 30.0 and f(3) == 36.0
    assert learn._dw_line({}) is None
