"""Actuele (live) afgeleide waarden voor het dashboard. Pure Python, testbaar zonder HA.

Invoer:
  lv   - actuele bronwaarden: outdoor, room, supply, return (°C), heat_w, elec_w (W)
  data - laatste analyseresultaat (coordinator.data)
  opts - opties van de integratie

'Advies-aanvoer nu' is de advieslijn bij de huidige buitentemperatuur, begrensd op de minimale en
maximale aanvoer. 'Benodigde aanvoer nu' is wat het huis volgens de analyse nu echt nodig heeft
(gemiddelde warmtevraag bij deze buitentemperatuur + marge). De advieslijn ligt daar altijd op of
boven: het is een rechte lijn die ook bij de ontwerptemperatuur genoeg moet leveren, en in modus
'weinig starts' ook boven de anti-pendel-ondergrens blijft.
"""
from __future__ import annotations


def _line(data: dict, kd: str, kf: str, design: float, foot: float, t: float | None):
    vd, vf = data.get(kd), data.get(kf)
    if None in (vd, vf, t) or foot == design:
        return None
    return vd + (vf - vd) * (t - design) / (foot - design)


def _piecewise(points: dict, t: float | None):
    """DeWarmte-stooklijn: lijn tussen S1 en S2, daarbuiten vast."""
    try:
        (x1, y1), (x2, y2) = points["s1"], points["s2"]
    except (KeyError, TypeError, ValueError):
        return None
    if t is None or None in (x1, y1, x2, y2) or x1 == x2:
        return None
    if x1 > x2:
        (x1, y1), (x2, y2) = (x2, y2), (x1, y1)
    t = min(x2, max(x1, t))
    return y1 + (y2 - y1) * (t - x1) / (x2 - x1)


def compute(lv: dict, data: dict | None, opts: dict) -> dict:
    data = data or {}
    design, foot = float(opts.get("design_temp", -10)), float(opts.get("foot_temp", 15))
    min_elec = float(opts.get("min_running_elec_w", 80))
    lo, hi = float(opts.get("min_supply", 20)), float(opts.get("max_supply", 55))
    out, room, sup, ret = lv.get("outdoor"), lv.get("room"), lv.get("supply"), lv.get("return")
    heat, elec = lv.get("heat_w"), lv.get("elec_w")

    r = {k: None for k in KEYS}
    r["outdoor_now"], r["room_now"], r["supply_now"], r["return_now"] = out, room, sup, ret
    r["heat_power_now"], r["elec_power_now"] = heat, elec
    if sup is not None and ret is not None:
        r["delta_t_now"] = round(sup - ret, 2)
    if heat is not None and elec is not None and elec >= min_elec and heat >= 0:
        r["cop_now"] = round(heat / elec, 2)
    cur = None
    if str(data.get("current_curve_source") or "").startswith("DeWarmte-stooklijn"):
        cur = _piecewise(data.get("dewarmte_curve") or {}, out)
    if cur is None:
        cur = _line(data, "current_supply_design", "current_supply_foot", design, foot, out)
    adv = _piecewise(data.get("recommended_curve") or {}, out)
    if adv is None:
        adv = _line(data, "advice_supply_design", "advice_supply_foot", design, foot, out)
    r["curve_target_now"] = None if cur is None else round(cur, 1)
    r["advice_target_now"] = None if adv is None else round(max(lo, min(hi, adv)), 1)
    r["need_target_now"] = need_supply(data.get("need_params"), out)
    if sup is not None and cur is not None:
        r["supply_vs_curve_now"] = round(sup - cur, 1)
    if room is not None and data.get("room_temp_used") is not None:
        r["room_vs_target_now"] = round(room - data["room_temp_used"], 1)
    hl, tb = data.get("heat_loss_w_per_k"), data.get("balance_point")
    if None not in (hl, tb, out):
        r["heat_demand_now"] = round(max(0.0, hl * (tb - out)))
    return r


def need_supply(np: dict | None, t: float | None) -> float | None:
    """Benodigde aanvoer bij buitentemperatuur t; None boven de stookgrens of zonder analyse."""
    if not np or t is None or None in (np.get("H"), np.get("tb"), np.get("K"), np.get("room")):
        return None
    p = np["H"] * (np["tb"] - t)
    if p <= 0:
        return None
    v = (np["room"] + (p / np["K"]) ** (1 / np["n"]) + np.get("c", 0.0) * p / 2
         + np.get("margin", 0.0))
    return round(v, 1)


KEYS = ("outdoor_now", "room_now", "supply_now", "return_now", "delta_t_now",
        "heat_power_now", "elec_power_now", "cop_now", "curve_target_now",
        "advice_target_now", "need_target_now", "supply_vs_curve_now", "room_vs_target_now", "heat_demand_now")
