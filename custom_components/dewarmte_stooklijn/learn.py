"""Datagedreven verfijning van het stooklijnadvies (pure Python, testbaar zonder Home Assistant).

Het fysische model uit analysis.py (warmteverlies, afgifte) blijft de basis. Waar meetdata
beschikbaar zijn, gaat de meting voor:

1. Afgifte-exponent n wordt gefit op uren met continu draaiende pomp (ln P tegen ln ΔT),
   in plaats van een vaste waarde per afgiftesysteem.
2. Anti-pendel-ondergrens volgt uit waargenomen starts per uur (5-minutendata):
   - zijn er pendeluren (>= 2 starts in een uur), dan ligt de ondergrens net boven de aanvoer
     waarbij de pomp pendelde;
   - pendelt de pomp nooit, dan kan de ondergrens niet hoger zijn dan de laagste aanvoer
     waarbij hij aantoonbaar rustig draaide.
3. Benodigde aanvoer per buitentemperatuurband wordt begrensd door waarnemingen:
   - pomp draaide (vrijwel) het hele uur en de kamer bleef op temperatuur -> die aanvoer was
     genoeg (bovengrens);
   - pomp draaide het hele uur en de kamer zakte weg -> die aanvoer was te laag (ondergrens).
4. Per punt van de lijn staat of het 'gemeten' of 'model' (doorgetrokken) is.

Waarneming per uur (obs): (start_ts, t_buiten, t_kamer, aanvoer_tijdens_draaien,
                           starts_in_uur, aan_fractie)
"""
from __future__ import annotations

import math
import statistics

MIN_PENDEL_HOURS = 4     # zoveel pendeluren nodig voor een gemeten ondergrens
MIN_STABLE_HOURS = 12    # zoveel rustige uren nodig om de modelondergrens te begrenzen
MIN_BAND_HOURS = 6       # zoveel uren in een band om die als 'gemeten' te tellen
PENDEL_STARTS = 2        # starts in één uur vanaf welke het een pendeluur is
BAND = 2                 # breedte buitentemperatuurbanden (K)
DEFROST_MAX = 3          # stroom zonder warmte tot 15 min binnen een run = ontdooien
NOHEAT_PENDEL = 4        # >= 20 min stroom zonder warmte in een uur = pendelgedrag


def _pct(v, q):
    v = sorted(v)
    k = (len(v) - 1) * q
    f = math.floor(k)
    return v[f] if f == len(v) - 1 else v[f] + (v[f + 1] - v[f]) * (k - f)


def _band(t: float) -> int:
    return int(math.floor(t / BAND) * BAND)


def hourly_obs(rows_5min: list[tuple], min_elec_w: float = 80.0) -> list[tuple]:
    """5-minutenrijen (ts, t_buiten, t_kamer, aanvoer, elec_w[, retour, warmte_w[, doel]]) -> per uur
    (ts, t_buiten, t_kamer, aanvoer_bij_warmteafgifte, starts, aan_fractie, ontdooi_intervallen,
     doel_aanvoer, geen_afgifte_intervallen).

    Elk 5-minuteninterval met stroom >= min_elec_w telt als 'aan' (ook zonder warmte).
    Stroom zonder warmte (warmte <= 0, of aanvoer > 0,3 K onder retour):
    - kort (<= DEFROST_MAX intervallen) en daarna weer warmte: ontdooien;
    - langer: geen warmteafgifte. De pomp kan zijn warmte niet kwijt (aanvoer ~ retour) en
      wacht/pendelt. Telt als aan én als pendelgedrag, niet als ontdooien.
    'aanvoer' is het gemiddelde over intervallen mét warmteafgifte (zonder warmtesensor: alle
    aan-intervallen), zodat afkoelend water tijdens stilstand het niet omlaag trekt.
    """
    rows = sorted(r for r in rows_5min if None not in (r[0], r[1], r[4]))

    def no_heat(r):
        heat = r[6] if len(r) > 6 else None
        ret = r[5] if len(r) > 5 else None
        return ((heat is not None and heat <= 0)
                or (ret is not None and r[3] is not None and r[3] < ret - 0.3))

    state, i, run = [], 0, 0
    while i < len(rows):
        if rows[i][4] < min_elec_w:
            state.append("off"); run = 0; i += 1
            continue
        if not no_heat(rows[i]):
            state.append("heat"); run += 1; i += 1
            continue
        j = i
        while j < len(rows) and rows[j][4] >= min_elec_w and no_heat(rows[j]):
            j += 1
        resumes = j < len(rows) and rows[j][4] >= min_elec_w and not no_heat(rows[j])
        kind = "defrost" if (run >= 2 and resumes and j - i <= DEFROST_MAX) else "noheat"
        state.extend([kind] * (j - i))
        if kind == "noheat":
            run = 0
        i = j

    hours: dict[int, list] = {}
    for r, s in zip(rows, state):
        hours.setdefault(int(r[0] // 3600 * 3600), []).append((r, s))
    has_heat_sensor = any(len(r) > 6 and r[6] is not None for r in rows)
    out, prev = [], "off"
    for h in sorted(hours):
        lst = hours[h]
        starts = ons = defrost = noheat = 0
        sup_on, tgt, rooms = [], [], []
        for r, s in lst:
            if s != "off" and prev == "off":
                starts += 1
            prev = s
            if s != "off":
                ons += 1
                if r[3] is not None and (s == "heat" or not has_heat_sensor):
                    sup_on.append(r[3])
            defrost += s == "defrost"
            noheat += s == "noheat"
            if len(r) > 7 and r[7] is not None:
                tgt.append(r[7])
            if r[2] is not None:
                rooms.append(r[2])
        if len(lst) < 9:          # minder dan 3/4 van het uur aan data: overslaan
            continue
        out.append((h, round(sum(r[1] for r, _ in lst) / len(lst), 2),
                    round(sum(rooms) / len(rooms), 2) if rooms else None,
                    round(sum(sup_on) / len(sup_on), 2) if sup_on else None,
                    starts, round(ons / len(lst), 3), defrost,
                    round(sum(tgt) / len(tgt), 2) if tgt else None, noheat))
    return out


def recommend_curve(a: float, b: float, design: float, tb: float, floor: float | None,
                    min_supply: float, max_supply: float, limits: dict | None = None) -> dict:
    """S1/S2 voor DeWarmte bij advieslijn L(t) = a + b*t.

    DeWarmte volgt de lijn tussen S1 en S2 en houdt daarbuiten de aanvoer vast.
    - S1 = ontwerptemperatuur (onder S1 blijft de aanvoer gelijk). Raakt de lijn daar de
      maximale aanvoer, dan schuift S1 warmer.
    - S2 = waar de lijn de ondergrens tegen pendelen bereikt: daarboven blijft de aanvoer op de
      ondergrens in plaats van eronder te zakken. Zonder ondergrens, of als de lijn de ondergrens
      pas boven de stookgrens bereikt: de stookgrens.
    Buitentemperaturen worden naar de koude kant afgerond, aanvoer naar boven, zodat de
    DeWarmte-lijn nergens onder de advieslijn komt.
    """
    lim = limits or {}
    so = float(lim.get("out_step") or 1.0)
    ss = float(lim.get("sup_step") or 0.5)
    s1_min = lim.get("s1_out_min")
    s2_max = lim.get("s2_out_max")
    s2_max = 20.0 if s2_max is None else float(s2_max)
    line = lambda t: a + b * t
    down = lambda x: math.floor(x / so + 1e-6) * so
    up_t = lambda x: math.ceil(x / so - 1e-6) * so
    up_s = lambda x: math.ceil((x - 0.05) / ss) * ss

    s1, r1 = down(design), "ontwerptemperatuur: koudste temperatuur waarvoor de lijn moet volstaan"
    if s1_min is not None:
        s1 = max(s1, up_t(float(s1_min)))
    if b < 0 and line(s1) > max_supply:
        s1 = up_t((max_supply - a) / b)
        r1 = f"hier bereikt de lijn de maximale aanvoer ({max_supply:.0f} °C)"

    target = max(floor, min_supply) if floor is not None else None
    if target is not None and b < 0 and (target - a) / b < min(tb, s2_max):
        t2 = (target - a) / b
        r2 = (f"hier bereikt de lijn de ondergrens tegen pendelen ({target:.1f} °C); "
              f"daarboven blijft de aanvoer op die waarde")
    elif tb < s2_max:
        t2, r2 = tb, "stookgrens: daarboven is geen verwarming nodig"
    else:
        t2, r2 = s2_max, "hoogst instelbare buitentemperatuur voor S2"
    s2 = down(t2)
    if s2 <= s1:
        s2 = s1 + so
        r2 = "de lijn ligt overal rond de ondergrens: praktisch een vaste aanvoer"
    sup2 = up_s(line(s2))
    if target is not None and sup2 < target:
        sup2 = up_s(target)
    sup1 = max(sup2, min(up_s(line(s1)), max_supply))
    return {"s1": [s1, round(sup1, 2)], "s2": [s2, round(sup2, 2)], "s1_reden": r1, "s2_reden": r2}


def _dw_line(res: dict):
    """Ingestelde DeWarmte-lijn (vlak buiten S1/S2) als functie, of None."""
    pts = (res.get("dewarmte_curve") or {}) if str(res.get("current_curve_source") or "").startswith(
        "DeWarmte-stooklijn") else {}
    try:
        (p1, v1), (p2, v2) = pts["s1"], pts["s2"]
        p1, v1, p2, v2 = float(p1), float(v1), float(p2), float(v2)
    except (KeyError, TypeError, ValueError):
        return None
    if p1 == p2:
        return None
    if p1 > p2:
        p1, v1, p2, v2 = p2, v2, p1, v1
    return lambda t: v1 if t <= p1 else v2 if t >= p2 else v1 + (v2 - v1) * (t - p1) / (p2 - p1)


def fit_exponent(samples, min_running_power: float, default_n: float):
    """-> (n, K, bron). Fit ln P = ln K + n ln ΔT op continue uren."""
    pts = []
    for s in samples:
        if None in (s.supply, s.ret, s.t_room, s.p_heat) or s.p_heat_min is None:
            continue
        if s.p_heat_min < min_running_power:
            continue
        dtm = (s.supply + s.ret) / 2 - s.t_room
        if dtm >= 2 and s.p_heat > 0:
            pts.append((math.log(dtm), math.log(s.p_heat)))
    if len(pts) >= 30:
        xs = [p[0] for p in pts]
        if math.exp(max(xs) - min(xs)) >= 1.5:
            mx = sum(xs) / len(xs)
            my = sum(p[1] for p in pts) / len(pts)
            sxx = sum((x - mx) ** 2 for x in xs)
            n = sum((x - mx) * (y - my) for x, y in pts) / sxx
            if 0.9 <= n <= 1.7:
                # binnen ±0,15 van het gekozen afgiftesysteem, en binnen 1,0..1,6
                lo, hi = max(1.0, default_n - 0.15), min(1.6, default_n + 0.15)
                clamped = not lo <= n <= hi
                n = min(hi, max(lo, n))
                k = statistics.median(math.exp(y - n * x) for x, y in pts)
                return n, k, (f"gefit ({len(pts)} uren)"
                              + (", begrensd door afgiftesysteem" if clamped else ""))
    k = statistics.median(math.exp(y - default_n * x) for x, y in pts) if pts else None
    return default_n, k, "afgiftesysteem"


def refine(res: dict, cfg, samples, obs: list[tuple] | None) -> dict:
    """Verfijn een analyse-uitkomst met waarnemingen. Laat res ongewijzigd bij te weinig data."""
    noheat = lambda o: o[8] if len(o) > 8 and o[8] else 0
    obs = [o for o in (obs or []) if o[3] is not None or o[5] == 0 or noheat(o)]
    res["learn_hours"] = len(obs)
    np_ = res.get("need_params")
    if res.get("status") != "ok" or not np_:
        return res
    room, H, tb, c, margin = np_["room"], np_["H"], np_["tb"], np_.get("c", 0.0), np_.get("margin", 1.0)

    # 1. afgifte-exponent
    n, K, n_src = fit_exponent(samples, cfg.min_running_power, np_["n"])
    K = K or np_["K"]
    res["emitter_exponent"], res["emitter_k"], res["n_source"] = round(n, 2), round(K, 2), n_src
    res["need_params"] = {**np_, "n": n, "K": K}

    def model_need(t):
        p = H * (tb - t)
        return None if p <= 0 else room + (p / K) ** (1 / n) + c * p / 2 + margin

    # 2. ondergrens
    p_min = res.get("min_modulation_w")
    model_floor = (room + (p_min / K) ** (1 / n) + c * p_min / 2 + margin) if p_min else None
    heating = [o for o in obs if o[5] > 0]
    pendel = [o for o in heating if o[4] >= PENDEL_STARTS or noheat(o) >= NOHEAT_PENDEL]
    stable = [o for o in heating if o[4] <= 1 and o[5] >= 0.5 and not noheat(o)
              and o[3] is not None]
    res["noheat_hours"] = sum(1 for o in heating if noheat(o) >= NOHEAT_PENDEL)
    # Ontdooien en de 2 uur erna: kamer kan koud zijn zonder dat de stooklijn te laag is.
    defrost_ts = [o[0] for o in heating if len(o) > 6 and o[6]]
    disturbed = {t + d for t in defrost_ts for d in (0, 3600, 7200)}
    res["defrost_hours"] = len(defrost_ts)
    floor, f_src = model_floor, "model (minimale modulatie)"
    if len(pendel) >= MIN_PENDEL_HOURS:
        sup_p = [o[3] for o in pendel if o[3] is not None]
        if sup_p:  # pendeluren met aanvoer; alleen stroom zonder warmte -> model blijft
            floor = _pct(sup_p, 0.9) + 0.5
            f_src = f"gemeten ({len(pendel)} pendeluren)"
    elif len(stable) >= MIN_STABLE_HOURS:
        low_ok = _pct([o[3] for o in stable], 0.1)
        if floor is None or low_ok < floor:
            floor, f_src = low_ok, f"gemeten (rustig draaien vanaf {low_ok:.1f} °C)"
    res["supply_floor"] = None if floor is None else round(floor, 1)
    res["floor_source"] = f_src

    # 3. benodigde aanvoer per band, begrensd door waarnemingen
    by_band: dict[int, list] = {}
    for o in heating:
        by_band.setdefault(_band(o[1]), []).append(o)
    band_info = {}
    by_ts = {getattr(s, "ts", None): s for s in samples if getattr(s, "ts", None) is not None}

    def target_at(o):
        """Stooklijn-aanvoer die in dat uur gold: opgeslagen bij het uur, of doelsensor."""
        if len(o) > 7 and o[7] is not None:
            return o[7]
        s = by_ts.get(o[0])
        return getattr(s, "target", None) if s is not None else None

    not_reached = 0
    for b, lst in by_band.items():
        full = [o for o in lst if o[5] >= 0.9 and o[2] is not None and o[0] not in disturbed
                and o[3] is not None and not noheat(o)]
        ok = [o[3] for o in full if o[2] >= room - 0.3 and o[4] <= 1]
        # koud, maar de pomp haalde de ingestelde lijn niet: capaciteit/ontdooien, geen bewijs
        # koud, maar de pomp haalde de stooklijn van dat moment niet: capaciteit, geen bewijs.
        # Onbekende stooklijn: niet wegfilteren. Pendeluren tellen niet (net als bij 'ok').
        cold_h = [o for o in full if o[2] < room - 0.5 and o[4] <= 1]
        cold = [o[3] for o in cold_h if target_at(o) is None or o[3] >= target_at(o) - 1.0]
        not_reached += len(cold_h) - len(cold)
        band_info[b] = {"uren": len(lst),
                        "max": _pct(ok, 0.25) if len(ok) >= MIN_BAND_HOURS else None,
                        "min": _pct(cold, 0.75) + 0.5 if len(cold) >= 4 else None}

    t_lo, t_hi = float(cfg.design_temp), min(tb, 25.0)
    on_t = [o[1] for o in heating] or [s.t_out for s in samples if s.t_out is not None]
    floor_upto = min(t_hi, _pct(on_t, 0.95)) if on_t else t_hi
    res["floor_upto"] = round(floor_upto, 1)
    weinig = getattr(cfg, "advice_mode", "efficient") == "weinig_starts"
    curve, pts = [], []
    k = 0
    while t_lo + k <= t_hi + 1e-9:
        t = t_lo + k
        k += 1
        d = model_need(t)
        info = band_info.get(_band(t), {})
        src = "gemeten" if info.get("uren", 0) >= MIN_BAND_HOURS else "model"
        if d is not None:
            if info.get("max") is not None:
                d = min(d, info["max"])
            if info.get("min") is not None:
                d = max(d, info["min"])
        if weinig and floor is not None and t <= floor_upto + 1e-9 and (d is None or floor > d):
            d, src = floor, "ondergrens"
        curve.append({"buiten": t, "aanvoer": None if d is None else round(d, 1), "bron": src})
        if d is not None:
            pts.append((t, d))
    res["curve"] = curve
    if len(pts) < 3:
        return res

    hist: dict[int, int] = {}
    for s in samples:
        if s.t_out is not None:
            hist[round(s.t_out)] = hist.get(round(s.t_out), 0) + 1
    tot = sum(hist.values()) or 1
    w = {t: 1.0 + 100.0 * hist.get(round(t), 0) / tot for t, _ in pts}
    best = None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[j]
            bb = (y2 - y1) / (x2 - x1)
            aa = y1 - bb * x1
            if any(y > aa + bb * x + 1e-9 for x, y in pts):
                continue
            cost = sum(w[x] * (aa + bb * x - y) for x, y in pts)
            if best is None or cost < best[0] - 1e-12:
                best = (cost, aa, bb)
    _, aa, bb = best
    td, tf = cfg.design_temp, cfg.foot_temp
    res["advice_supply_design"] = round(aa + bb * td, 1)
    res["advice_supply_foot"] = round(aa + bb * tf, 1)
    res["advice_slope"] = round(-bb, 3)
    if res.get("current_supply_design") is not None:
        res["delta_design"] = round(res["advice_supply_design"] - res["current_supply_design"], 1)
        res["delta_foot"] = round(res["advice_supply_foot"] - res["current_supply_foot"], 1)

    res["recommended_curve"] = recommend_curve(
        aa, bb, td, tb, floor, float(getattr(cfg, "min_supply", 20.0)),
        float(getattr(cfg, "max_supply", 55.0)), getattr(cfg, "curve_limits", None))

    # 4. betrouwbaarheid en meldingen
    # gemeten bereik: leerdata (5 min) én uurdata met continu draaiende pomp
    run_cnt: dict[int, int] = {}
    for s in samples:
        if (s.t_out is not None and s.p_heat_min is not None
                and s.p_heat_min >= cfg.min_running_power):
            run_cnt[_band(s.t_out)] = run_cnt.get(_band(s.t_out), 0) + 1
    measured = sorted({b for b, i in band_info.items() if i["uren"] >= MIN_BAND_HOURS}
                      | {b for b, n_ in run_cnt.items() if n_ >= MIN_BAND_HOURS})
    res["capacity_hours"] = not_reached
    res["measured_range"] = [measured[0], measured[-1] + BAND] if measured else None
    res["s1_extrapolated"] = not measured or td < measured[0]
    msgs = [m for m in res.get("messages", []) if "ondergrens" not in m and "minimale modulatie" not in m]
    if res["s1_extrapolated"]:
        msgs.append(f"S1 ({td:.0f} °C) is doorgetrokken: er zijn nog geen metingen bij die "
                    f"buitentemperatuur" + (f" (koudste gemeten band {measured[0]} °C)" if measured else "")
                    + ". Neem S1 voorzichtig over.")
    if res["noheat_hours"]:
        msgs.append(f"{res['noheat_hours']} uur met stroomverbruik zonder warmteafgifte (aanvoer ≈ retour): "
                    f"geteld als pendelgedrag, niet als benodigde aanvoer.")
    if defrost_ts:
        msgs.append(f"{len(defrost_ts)} uur met ontdooien (en de 2 uur erna) niet gebruikt om de "
                    f"benodigde aanvoer te bepalen.")
    if not_reached:
        msgs.append(f"{not_reached} uur waarin de kamer te koud werd terwijl de pomp de toen ingestelde "
                    f"stooklijn niet haalde (capaciteit of ontdooien): niet gebruikt om de stooklijn "
                    f"te verhogen.")
    if floor is not None:
        msgs.append(f"Anti-pendel-ondergrens {floor:.1f} °C ({f_src}), geldt tot {floor_upto:.0f} °C buiten.")
    res["messages"] = msgs
    return res
