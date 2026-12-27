import live

DATA = {"current_supply_design": 45.0, "current_supply_foot": 30.0,
        "advice_supply_design": 35.0, "advice_supply_foot": 25.0,
        "room_temp_used": 20.0, "heat_loss_w_per_k": 160.0, "balance_point": 16.0}
OPTS = {"design_temp": -10, "foot_temp": 15, "min_running_elec_w": 80}


def test_live_values():
    lv = {"outdoor": 5.0, "room": 20.4, "supply": 34.0, "return": 31.0,
          "heat_w": 3000.0, "elec_w": 750.0}
    r = live.compute(lv, DATA, OPTS)
    assert r["delta_t_now"] == 3.0
    assert r["cop_now"] == 4.0
    assert r["curve_target_now"] == 36.0      # 45 - 15*15/25
    assert r["advice_target_now"] == 29.0     # 35 - 10*15/25
    assert r["supply_vs_curve_now"] == -2.0
    assert r["room_vs_target_now"] == 0.4
    assert r["heat_demand_now"] == 1760       # 160*(16-5)
    assert set(r) == set(live.KEYS)


def test_live_missing_and_off():
    r = live.compute({"outdoor": None, "elec_w": 10.0, "heat_w": 0.0}, None, OPTS)
    assert r["cop_now"] is None and r["curve_target_now"] is None and r["heat_demand_now"] is None
