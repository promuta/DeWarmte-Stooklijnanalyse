"""v0.8.4: stroom zonder warmte = pendelgedrag; capaciteit per uur; koud-bewijs zonder pendel."""
import types

import learn


def _rows(spec, start=0):
    """spec: lijst (elec_w, warmte_w, aanvoer, retour) per 5 min."""
    return [(start + i * 300, 7.2, 19.8, s, e, r, h) for i, (e, h, s, r) in enumerate(spec)]


def test_long_no_heat_is_pendel_not_defrost():
    # 23-12 MP: 1 uur ~200 W, warmte 0, aanvoer = retour
    obs = learn.hourly_obs(_rows([(200, 0, 19.0, 19.0)] * 12))
    h = obs[0]
    assert h[5] == 1.0 and h[6] == 0 and h[8] == 12      # aan, geen ontdooien, 12x geen afgifte
    assert h[3] is None                                    # afkoelend water telt niet als aanvoer


def test_short_no_heat_in_run_is_defrost():
    spec = [(900, 3000, 33, 30)] * 4 + [(900, -300, 29, 31)] * 2 + [(900, 3000, 33, 30)] * 6
    h = learn.hourly_obs(_rows(spec))[0]
    assert h[6] == 2 and h[8] == 0 and h[4] == 1 and h[3] == 33.0


def _refine(obs, target=None):
    res = {"status": "ok", "messages": [], "min_modulation_w": 2000,
           "need_params": {"room": 20.0, "H": 160.0, "tb": 16.0, "K": 170.0, "n": 1.3, "c": 0.001,
                           "margin": 1.0}}
    cfg = types.SimpleNamespace(min_running_power=300, design_temp=-10.0, foot_temp=15.0,
                                advice_mode="weinig_starts", min_supply=20.0, max_supply=55.0)
    samples = [types.SimpleNamespace(ts=o[0], t_out=o[1], p_heat_min=None, target=target, supply=None,
                                     ret=None, t_room=None, p_heat=None) for o in obs]
    return learn.refine(res, cfg, samples, obs)


def test_no_heat_hours_count_as_pendel_and_not_as_stable():
    base = [(i * 3600, 7.0, 20.1, 30.0, 0, 1.0, 0, None, 0) for i in range(20)]
    idle = [((30 + i) * 3600, 7.2, 19.8, None, 0, 1.0, 0, None, 12) for i in range(6)]
    r = _refine(base + idle)
    assert r["noheat_hours"] == 6
    assert r["floor_source"].startswith("model")      # geen aanvoer in die uren -> model blijft
    assert any("zonder warmteafgifte" in m for m in r["messages"])


def test_capacity_uses_target_of_that_hour():
    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]
    cold_old_curve = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, 30.5, 0) for i in range(6)]
    cold_capacity = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, 33.0, 0) for i in range(6)]
    cold_unknown = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, None, 0) for i in range(6)]
    a, b, c = _refine(base + cold_old_curve), _refine(base + cold_capacity), _refine(base + cold_unknown)
    assert a["capacity_hours"] == 0 and c["capacity_hours"] == 0 and b["capacity_hours"] == 6

    def at8(r):
        return r["advice_supply_design"] + (r["advice_supply_foot"] - r["advice_supply_design"]) * 18 / 25

    assert at8(a) > at8(b) and abs(at8(a) - at8(c)) < 0.05


def test_target_from_hourly_sensor():
    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]
    cold = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, None, 0) for i in range(6)]
    assert _refine(base + cold, target=33.0)["capacity_hours"] == 6


def test_cold_pendel_hours_are_not_evidence():
    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]
    cold_pendel = [((20 + i) * 3600, 8.4, 19.0, 30.0, 3, 1.0, 0, None, 0) for i in range(6)]
    r = _refine(base + cold_pendel)
    assert r["capacity_hours"] == 0
    assert all(p["aanvoer"] is None or p["aanvoer"] < 30.5 or p["bron"] != "gemeten"
               for p in r["curve"] if 8 <= p["buiten"] < 10)
