"""v0.8.0: S1/S2 voor DeWarmte (vlak buiten S1/S2), ontdooien, huidige lijn vlak."""
import types

import learn
import live

# advieslijn uit echte data (Pomp MP): 39,4 bij -10 en 28,1 bij +15, ondergrens 29,0, stookgrens 19,8
B = (28.1 - 39.4) / 25
A = 39.4 - B * -10


def dw(points, t):
    return live._piecewise(points, t)


def test_s2_where_line_meets_floor():
    r = learn.recommend_curve(A, B, -10, 19.8, 29.0, 20, 55, {"out_step": 1, "sup_step": 0.5})
    assert r["s1"] == [-10, 39.5] and r["s2"][0] == 13
    assert r["s2"][1] >= 29.0 and "ondergrens" in r["s2_reden"]
    for t10 in range(-100, 250):                      # DeWarmte-lijn nooit onder de advieslijn
        t = t10 / 10
        assert dw(r, t) >= min(A + B * t, 55) - 0.06 or t > r["s2"][0]
        if t >= r["s2"][0]:
            assert dw(r, t) >= 29.0                   # boven S2 nooit onder de ondergrens


def test_steps_and_limits_from_entities():
    r = learn.recommend_curve(A, B, -10.4, 19.8, 29.0, 20, 55,
                              {"out_step": 1, "sup_step": 1, "s2_out_max": 10})
    assert r["s1"][0] == -11 and r["s2"][0] == 10
    assert float(r["s1"][1]).is_integer() and float(r["s2"][1]).is_integer()


def test_no_floor_uses_heating_limit():
    r = learn.recommend_curve(A, B, -10, 17.6, None, 20, 55)
    assert r["s2"][0] == 17 and "stookgrens" in r["s2_reden"]


def test_line_below_floor_everywhere_gives_fixed_supply():
    r = learn.recommend_curve(30.0, -0.1, -10, 18, 33.0, 20, 55)
    assert r["s2"][0] == -9 and r["s2"][1] == 33.0 and r["s1"][1] >= 33.0


def test_max_supply_moves_s1_warmer():
    r = learn.recommend_curve(40.0, -1.5, -20, 18, 25, 20, 55)
    assert r["s1"][0] == -10 and r["s1"][1] <= 55


def test_current_dewarmte_line_flat_outside_points():
    data = {"current_curve_source": "DeWarmte-stooklijn (S1/S2)",
            "dewarmte_curve": {"s1": (-10.0, 43.0), "s2": (8.0, 30.0)},
            "recommended_curve": {"s1": [-10, 39.5], "s2": [13, 29.0]}}
    r = live.compute({"outdoor": 12.0}, data, {})
    assert r["curve_target_now"] == 30.0 and r["advice_target_now"] == 29.5    # 39,5 + (29-39,5)*22/23
    r = live.compute({"outdoor": 16.0}, data, {})
    assert r["advice_target_now"] == 29.0
    r = live.compute({"outdoor": -15.0}, data, {})
    assert r["curve_target_now"] == 43.0


def _rows(heat_seq, start=0):
    return [(start + i * 300, 2.0, 20.0, 33.0, 900.0 if h is not None else 10.0, 31.0,
             h if h is not None else 0.0) for i, h in enumerate(heat_seq)]


def test_defrost_detected_but_not_startup():
    obs = learn.hourly_obs(_rows([None, 0.0, 3000, 3000, -400, -300, 3000, 3000, 3000, 3000, 3000, 3000]))
    assert obs[0][4] == 1 and obs[0][6] == 2          # 1 start; opstart (warmte 0) is geen ontdooien
    old = learn.hourly_obs([r[:5] for r in _rows([3000] * 12)])
    assert old[0][6] == 0                              # zonder retour/warmte: geen ontdooien


def _refine(obs):
    res = {"status": "ok", "messages": [], "min_modulation_w": 2000,
           "need_params": {"room": 20.0, "H": 160.0, "tb": 16.0, "K": 170.0, "n": 1.3, "c": 0.001,
                           "margin": 1.0}}
    cfg = types.SimpleNamespace(min_running_power=300, design_temp=-10.0, foot_temp=15.0,
                                advice_mode="efficient", min_supply=20.0, max_supply=55.0)
    return learn.refine(res, cfg, [], obs)


def test_cold_room_after_defrost_does_not_raise_advice():
    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0) for i in range(10)]
    cold = [((20 + i) * 3600, 8.4, 19.2, 31.0, 0, 1.0, 1) for i in range(6)]
    honest = [((20 + i) * 3600, 8.4, 19.2, 31.0, 0, 1.0, 0) for i in range(6)]
    with_defrost = _refine(base + cold)
    without = _refine(base + honest)

    def at8(r):
        return r["advice_supply_design"] + (r["advice_supply_foot"] - r["advice_supply_design"]) * 18 / 25

    assert at8(without) >= 31.5 - 0.1                # echte koude kamer: lijn omhoog bij 8 °C
    assert at8(with_defrost) < 31.0                  # koud na ontdooien: geen ophoging
    assert with_defrost["defrost_hours"] == 6
    assert "recommended_curve" in with_defrost
