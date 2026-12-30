"""Rekenkern DeWarmte Stooklijnanalyse (pure Python, geen Home Assistant-afhankelijkheden).

1. Warmteverlies: daggemiddelden, P = H*(T_kamer - T_buiten) - G -> H (W/K), stookgrens.
2. Afgifte: uren met continu draaiende pomp, P = K*(T_water_gem - T_kamer)^n, c = dT/P.
3. Minimale modulatie: ingesteld > waarde van het pompmodel (MP/AO) > percentiel van continue
   uren -> anti-pendel-ondergrens.
4. Benodigde aanvoer(t) = vraag + marge (modus 'weinig_starts': ook >= ondergrens).
5. Advieslijn: rechte lijn die nergens onder de benodigde aanvoer komt en daarboven zo weinig
   mogelijk overschiet, gewogen naar hoe vaak elke buitentemperatuur voorkomt. Bepaald over
   het bereik ontwerptemperatuur (S1) .. stookgrens; het voetpunt (S2) is alleen een uitdrukpunt.
6. Huidige lijn: DeWarmte-stooklijn > regressie doeltemp-sensor > gemeten aanvoer.
7. Pendelanalyse per 2 K buitentemperatuur. Aan-perioden (aaneengesloten uren met pomp aan)
   met minstens één volledig uur zijn normale thermostaatcycli: hun start- en stopuur tellen
   niet als pendelen. Alleen aan-perioden zonder één volledig uur (kort aan/uit) en volle uren
   met aanvoer ≈ retour tellen als pendeluur.
8. Grafiekdata over de grafiekperiode: alle dagpunten en alle continue uren.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import statistics

MAX_RUN_POINTS = 12000  # veiligheidsgrens SVG-grootte; daarboven gelijkmatig uitdunnen


@dataclass
class HourSample:
    day: str
    t_out: float | None = None
    t_room: float | None = None
    supply: float | None = None
    ret: float | None = None
    target: float | None = None
    p_heat: float | None = None
    p_heat_min: float | None = None
    p_elec: float | None = None
    p_elec_min: float | None = None
    p_elec_max: float | None = None


@dataclass
class Config:
    target_room_temp: float | None = None
    emitter_exponent: float = 1.3
    margin: float = 1.0
    min_running_power: float = 300.0
    min_running_elec: float = 80.0
    design_temp: float = -10.0
    foot_temp: float = 15.0
    min_days: int = 7
    min_day_hours: int = 20
    max_day_temp: float = 16.0
    min_emitter_hours: int = 12
    min_supply: float = 20.0
    max_supply: float = 55.0
    exclude_supply_above: float | None = None
    min_modulation: float | None = None
    model_min_modulation: float | None = None  # minimum van het pompmodel (MP/AO), indien bekend
    model_name: str | None = None
    modulation_percentile: float = 10.0
    current_design_set: float | None = None
    current_foot_set: float | None = None
    current_set_source: str = "DeWarmte-stooklijn"
    pendel_dt: float = 0.5
    advice_mode: str = "efficient"  # efficient | weinig_starts
    floor_quantile: float = 0.95  # ondergrens geldt tot dit kwantiel van buitentemp. in stookuren


def linreg(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        raise ValueError("geen spreiding in x")
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx
    icpt = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (icpt + slope * x)) ** 2 for x, y in zip(xs, ys))
    return slope, icpt, (1 - ss_res / ss_tot if ss_tot > 0 else 0.0)


def percentile(vals, q):
    v = sorted(vals)
    k = (len(v) - 1) * q
    f = math.floor(k)
    return v[f] if f == len(v) - 1 else v[f] + (v[f + 1] - v[f]) * (k - f)


def line_at(p1, p2, t):
    """Waarde van de rechte lijn door (buiten, aanvoer)-punten p1 en p2 bij buitentemp t."""
    (x1, y1), (x2, y2) = p1, p2
    return y1 + (y2 - y1) * (t - x1) / (x2 - x1)


def _r(v, d=1):
    return None if v is None else round(v, d)


def daily(samples, cfg):
    """-> (lijst (dag, t_buiten, t_kamer|None, P_gem), aantal dagen met data)"""
    days: dict[str, list[HourSample]] = {}
    for s in samples:
        if s.t_out is not None and s.p_heat is not None:
            days.setdefault(s.day, []).append(s)
    out = []
    for day, hours in sorted(days.items()):
        if len(hours) < cfg.min_day_hours:
            continue
        tout = sum(h.t_out for h in hours) / len(hours)
        rr = [h.t_room for h in hours if h.t_room is not None]
        troom = sum(rr) / len(rr) if len(rr) >= cfg.min_day_hours else None
        out.append((day, tout, troom, sum(max(h.p_heat, 0.0) for h in hours) / len(hours)))
    return out, len(days)


def is_run(s, cfg) -> bool:
    """Uur waarin de pomp het hele uur draaide (bruikbaar voor afgiftefit)."""
    if None in (s.supply, s.ret, s.t_room, s.p_heat, s.t_out):
        return False
    if s.p_heat_min is None or s.p_heat_min < cfg.min_running_power:
        return False
    return not (cfg.exclude_supply_above is not None and s.supply > cfg.exclude_supply_above)


def analyse(samples: list[HourSample], cfg: Config,
            chart_samples: list[HourSample] | None = None) -> dict:
    res: dict = {"status": "ok", "messages": []}
    msgs = res["messages"]
    excl = cfg.exclude_supply_above

    rooms = [s.t_room for s in samples if s.t_room is not None]
    measured_room = statistics.median(rooms) if rooms else None
    res["room_temp_measured"] = _r(measured_room)
    t_room = cfg.target_room_temp if cfg.target_room_temp is not None else measured_room
    res["room_temp_used"] = _r(t_room)
    res["design_temp"], res["foot_temp"] = cfg.design_temp, cfg.foot_temp
    res["room_temp_source"] = ("ingesteld" if cfg.target_room_temp is not None
                               else "gemeten mediaan")

    # ---------- 1. Warmteverlies ----------
    all_days, res["days_total"] = daily(samples, cfg)
    fit_days = [d for d in all_days if d[1] <= cfg.max_day_temp]
    rows = [(t, tr, p) for _, t, tr, p in fit_days]
    res["days_used"] = len(rows)

    H = t_bal = None
    use_room = t_room is not None and bool(rows) and all(r[1] is not None for r in rows)
    res["heat_loss_method"] = "kamer-buiten" if use_room else "buiten"
    xs = [(r[1] - r[0]) if use_room else r[0] for r in rows]
    if len(rows) < cfg.min_days:
        msgs.append(f"Te weinig bruikbare dagen ({len(rows)}/{cfg.min_days}).")
    elif max(xs) - min(xs) < 3:
        msgs.append("Temperatuur varieerde te weinig (<3 K) voor een betrouwbare regressie.")
    else:
        slope, icpt, r2 = linreg(xs, [r[2] for r in rows])
        res["r2_heat_loss"] = round(r2, 3)
        if use_room:
            if slope <= 0:
                msgs.append("Warmtevraag stijgt niet met temperatuurverschil; data onbruikbaar.")
            else:
                H = slope
                gains = -icpt
                t_bal = t_room - gains / H
                res["internal_gains_w"] = round(gains)
        else:
            if slope >= 0:
                msgs.append("Warmtevraag stijgt niet bij kouder weer; data onbruikbaar.")
            else:
                H = -slope
                t_bal = icpt / H
        if H is not None:
            res["heat_loss_w_per_k"] = round(H, 1)
            res["balance_point"] = round(t_bal, 1)
            res["heat_demand_design_w"] = round(H * (t_bal - cfg.design_temp))
            if r2 < 0.6:
                msgs.append(f"Lage fitkwaliteit warmteverlies (R²={r2:.2f}).")

    # ---------- 1b. Laatste 24 uur: gemiddeld geleverd tegenover berekende vraag ----------
    last = [s for s in samples[-24:] if s.p_heat is not None]
    if last:
        res["heat_power_24h_w"] = round(sum(max(s.p_heat, 0.0) for s in last) / len(last))
        outs = [s.t_out for s in last if s.t_out is not None]
        if outs:
            t24 = sum(outs) / len(outs)
            res["t_out_24h"] = round(t24, 1)
            if H is not None:
                res["heat_demand_24h_w"] = round(max(0.0, H * (t_bal - t24)))

    # ---------- 2. Afgifte ----------
    n = cfg.emitter_exponent
    ks, cs = [], []
    run = [s for s in samples if is_run(s, cfg)]
    for s in run:
        dtm = (s.supply + s.ret) / 2 - s.t_room
        if dtm >= 2:
            ks.append(s.p_heat / dtm ** n)
        dsr = s.supply - s.ret
        if dsr > 0.3:
            cs.append(dsr / s.p_heat)
    res["emitter_hours"] = len(ks)
    K = statistics.median(ks) if len(ks) >= cfg.min_emitter_hours else None
    c = statistics.median(cs) if len(cs) >= cfg.min_emitter_hours else None
    if K is None:
        msgs.append(f"Te weinig uren met continu draaiende pomp ({len(ks)}/{cfg.min_emitter_hours}).")
    else:
        res["emitter_k"] = round(K, 2)
        res["emitter_exponent"] = n
        res["emitter_power_at_dt30_w"] = round(K * 30 ** n)
    if c is not None:
        res["delta_t_per_kw"] = round(c * 1000, 2)

    # ---------- 8. Grafiekdata (hele grafiekperiode, alle punten) ----------
    src = chart_samples if chart_samples is not None else samples
    in_fit = {d[0] for d in fit_days}
    day_points = []
    for day, tout, troom, p in daily(src, cfg)[0]:
        tr = troom if troom is not None else t_room
        need = None
        if K is not None and tr is not None and p > 0:
            need = tr + (p / K) ** (1 / n) + (c * p / 2 if c else 0)
        day_points.append({"datum": day, "buiten": round(tout, 1), "vermogen_w": round(p),
                           "benodigd": _r(need), "in_berekening": day in in_fit})
    res["day_points"] = day_points
    chart_run = [s for s in src if is_run(s, cfg)]
    step = max(1, math.ceil(len(chart_run) / MAX_RUN_POINTS))
    res["run_points"] = [{"buiten": round(s.t_out, 1), "aanvoer": round(s.supply, 1)}
                         for s in chart_run[::step]]
    res["chart_run_hours"] = len(chart_run)
    res["chart_days"] = len(day_points)
    res["chart_from"] = day_points[0]["datum"] if day_points else None
    res["analysis_from"] = all_days[0][0] if all_days else None

    # ---------- 3. Minimale modulatie ----------
    # Volgorde: ingesteld > modelwaarde (MP/AO) > gemeten. De meting (percentiel van het vermogen
    # in continue uren) is alleen juist als de pomp ook echt naar zijn minimum terugregelt. Met een
    # hoge minimale aanvoertemperatuur gebeurt dat niet en valt de meting veel te hoog uit.
    p_min = cfg.min_modulation
    p_meas = None
    res["hp_model"] = cfg.model_name
    if len(run) >= cfg.min_emitter_hours:
        p_meas = percentile([s.p_heat for s in run], cfg.modulation_percentile / 100)
        res["min_modulation_measured_w"] = round(p_meas)
    if p_min:
        res["min_modulation_source"] = "ingesteld"
    elif cfg.model_min_modulation:
        p_min = cfg.model_min_modulation
        res["min_modulation_source"] = f"pompmodel {(cfg.model_name or '').upper()}".strip()
    elif p_meas is not None:
        p_min = p_meas
        res["min_modulation_source"] = f"gemeten (P{cfg.modulation_percentile:g} continue uren)"
        msgs.append("Minimale modulatie is uit je eigen data afgeleid en kan te hoog zijn als de pomp "
                    "niet naar zijn minimum terugregelt. Vul de waarde van je pomp in onder "
                    "Configureren → Analyse (Pomp MP 2350 W, Pomp AO 1400 W).")
    else:
        p_min = None
    if (p_meas is not None and cfg.model_min_modulation
            and p_meas > 1.5 * cfg.model_min_modulation):
        msgs.append(f"Gemeten minimale modulatie ({p_meas:.0f} W) is veel hoger dan het minimum van de "
                    f"{(cfg.model_name or 'pomp').upper()} ({cfg.model_min_modulation:.0f} W): de pomp regelt "
                    f"waarschijnlijk niet terug, bijv. door een minimale aanvoertemperatuur. "
                    f"De modelwaarde wordt gebruikt.")
    res["min_modulation_w"] = None if p_min is None else round(p_min)

    # ---------- 7. Pendelanalyse ----------
    # Per uur: aan (pomp draaide in dit uur) en volledig (pomp draaide het hele uur).
    hours = []
    for s in samples:
        if s.t_out is None or (excl is not None and s.supply is not None and s.supply > excl):
            continue
        if s.p_elec_max is not None and s.p_elec_min is not None:
            on = s.p_elec_max >= cfg.min_running_elec
            cont = s.p_elec_min >= cfg.min_running_elec
        elif s.p_heat is not None and s.p_heat_min is not None:
            on = s.p_heat > cfg.min_running_power * 0.25
            cont = s.p_heat_min >= cfg.min_running_power
        else:
            continue
        hours.append((s, on, cont))
    # Aan-perioden: aaneengesloten uren met pomp aan.
    runs, cur_run = [], []
    for item in hours:
        if item[1]:
            cur_run.append(item)
        elif cur_run:
            runs.append(cur_run)
            cur_run = []
    if cur_run:
        runs.append(cur_run)
    bands: dict[int, dict] = {}
    on_total = pendel_total = 0
    for rn in runs:
        run_has_full_hour = any(cont for _, _, cont in rn)
        for s, _on, cont in rn:
            low_dt = (cont and s.supply is not None and s.ret is not None
                      and (s.supply - s.ret) < cfg.pendel_dt)
            # Start-/stopuur van een normale thermostaatcyclus is geen pendelen.
            pendel = low_dt or (not cont and not run_has_full_hour)
            b = bands.setdefault(int(math.floor(s.t_out / 2) * 2),
                                 {"on": 0, "pendel": 0, "sup_ok": [], "sup_p": []})
            b["on"] += 1
            on_total += 1
            if pendel:
                b["pendel"] += 1
                pendel_total += 1
            if s.supply is not None and (cont or pendel):
                (b["sup_p"] if pendel else b["sup_ok"]).append(s.supply)
    res["pendel_hours"] = pendel_total
    res["on_hours"] = on_total
    res["pendel_ratio"] = round(100 * pendel_total / on_total, 1) if on_total else None
    res["pendel_per_band"] = [
        {"buiten": f"{k}..{k + 2}", "uren_aan": b["on"],
         "pendel_pct": round(100 * b["pendel"] / b["on"]),
         "aanvoer_stabiel": _r(statistics.median(b["sup_ok"])) if b["sup_ok"] else None,
         "aanvoer_pendel": _r(statistics.median(b["sup_p"])) if b["sup_p"] else None}
        for k, b in sorted(bands.items())
    ]
    # Aantal aan-perioden en lengte. Uurstatistieken tonen geen starts binnen één uur: het aantal
    # is een ondergrens, en een reeks pendeluren telt als één aan-periode.
    n_days = len({s.day for s, _, _ in hours})
    res["runs"] = len(runs)
    res["runs_per_day"] = round(len(runs) / n_days, 1) if n_days else None
    res["avg_run_hours"] = round(on_total / len(runs), 1) if runs else None

    # ---------- 6. Huidige lijn ----------
    def fit_line(pairs, min_n):
        if len(pairs) < min_n:
            return None
        xx = [p[0] for p in pairs]
        if max(xx) - min(xx) < 3:
            return None
        sl, ic, r2 = linreg(xx, [p[1] for p in pairs])
        return ic + sl * cfg.design_temp, ic + sl * cfg.foot_temp, r2

    m = fit_line([(s.t_out, s.supply) for s in run], cfg.min_emitter_hours)
    if m:
        res["measured_supply_design"], res["measured_supply_foot"] = _r(m[0]), _r(m[1])
        res["r2_current_curve"] = round(m[2], 3)
    tg = fit_line([(s.t_out, s.target) for s in samples
                   if s.target is not None and s.t_out is not None
                   and (excl is None or s.target <= excl)], 24)
    if tg:
        res["target_supply_design"], res["target_supply_foot"] = _r(tg[0]), _r(tg[1])
        res["r2_target_curve"] = round(tg[2], 3)
    if cfg.current_design_set is not None and cfg.current_foot_set is not None:
        cur, src_cur = (cfg.current_design_set, cfg.current_foot_set), cfg.current_set_source
    elif tg:
        cur, src_cur = (tg[0], tg[1]), "doeltemperatuur-sensor (regressie)"
    elif m:
        cur, src_cur = (m[0], m[1]), "gemeten aanvoer (indicatief)"
    else:
        cur, src_cur = None, None
    res["current_curve_source"] = src_cur
    if cur:
        res["current_supply_design"], res["current_supply_foot"] = _r(cur[0]), _r(cur[1])

    # ---------- COP ----------
    pe = [(s.p_heat, s.p_elec) for s in samples if s.p_heat is not None and s.p_elec]
    se = sum(e for _, e in pe)
    if se > 0:
        res["cop_measured"] = round(sum(max(h, 0) for h, _ in pe) / se, 2)

    # ---------- 4+5. Advies ----------
    if H is None or K is None or t_room is None:
        res["status"] = "onvoldoende data"
        return res

    floor = None
    if p_min:
        floor = t_room + (p_min / K) ** (1 / n) + (c * p_min / 2 if c else 0) + cfg.margin
        res["supply_floor"] = round(floor, 1)
        res["cycling_unavoidable_above"] = round(t_bal - p_min / H, 1)
    else:
        msgs.append("Minimale modulatie onbekend: geen anti-pendel-ondergrens toegepast.")

    res["need_params"] = {"room": t_room, "H": H, "tb": t_bal, "K": K, "n": n,
                          "c": c or 0.0, "margin": cfg.margin}

    def demand_supply(t):
        p = H * (t_bal - t)
        if p <= 0:
            return None
        return t_room + (p / K) ** (1 / n) + (c * p / 2 if c else 0) + cfg.margin

    # Bereik waarover de lijn moet voldoen: van de ontwerptemperatuur (S1, koudste buiten-
    # temperatuur waarvoor het advies moet volstaan) tot de stookgrens. Het voetpunt (S2) is
    # alleen een uitdrukpunt. Boven de stookgrens is geen warmte nodig, dus daar geen eis.
    t_lo, t_hi = float(cfg.design_temp), min(t_bal, 25.0)
    # Anti-pendel-ondergrens alleen waar de pomp in de praktijk stookt: tot het kwantiel
    # floor_quantile van de buitentemperatuur in uren met draaiende pomp. Daarboven zijn weinig
    # stookuren; de ondergrens daar zou de hele rechte lijn omhoog trekken.
    on_t = [s.t_out for s in samples if s.t_out is not None and (
        (s.p_elec_max is not None and s.p_elec_max >= cfg.min_running_elec)
        or (s.p_elec_max is None and s.p_heat is not None
            and s.p_heat > cfg.min_running_power * 0.25))]
    floor_upto = min(t_hi, percentile(on_t, cfg.floor_quantile)) if on_t else t_hi
    res["floor_upto"] = _r(floor_upto)
    res["advice_range"] = [_r(t_lo), _r(t_hi)]
    curve, pts = [], []  # pts: onafgeronde waarden voor de berekening
    k = 0
    while t_lo + k <= t_hi + 1e-9:
        t = t_lo + k
        d = demand_supply(t)
        if (floor is not None and cfg.advice_mode == "weinig_starts" and t <= floor_upto + 1e-9
                and (d is None or floor > d)):
            v, src_pt = floor, "ondergrens"
        elif d is not None:
            v, src_pt = d, "vraag"
        else:
            v, src_pt = None, "geen vraag"
        curve.append({"buiten": t, "aanvoer": _r(v), "bron": src_pt})
        if v is not None:
            pts.append((t, v))
        k += 1
    res["curve"] = curve
    if floor is not None and cfg.advice_mode == "weinig_starts" and floor_upto < t_hi - 0.5:
        msgs.append(f"Anti-pendel-ondergrens ({floor:.1f} °C) geldt tot {floor_upto:.0f} °C buiten: "
                    f"daaronder valt {cfg.floor_quantile:.0%} van de uren waarin de pomp draaide. "
                    f"Bij warmer weer stookt de pomp zelden; daar trekt de ondergrens de lijn niet omhoog.")
    res["advice_mode"] = cfg.advice_mode

    if len(pts) < 3:
        res["status"] = "onvoldoende data"
        msgs.append(f"Stookgrens ({t_bal:.1f} °C) ligt te dicht bij de ontwerptemperatuur "
                    f"({t_lo:.0f} °C) om een lijn te bepalen.")
        return res
    hist: dict[int, int] = {}
    for s in samples:
        if s.t_out is not None:
            hist[round(s.t_out)] = hist.get(round(s.t_out), 0) + 1
    tot = sum(hist.values()) or 1
    w = {t: 1.0 + 100.0 * hist.get(round(t), 0) / tot for t, _ in pts}

    # Exact: minimaliseer sum w*(L(t)-y) onder L(t) >= y. Het optimum is een lijn door twee punten
    # van de bovenste omhullende, dus alle puntparen proberen is voldoende.
    best = None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[j]
            b = (y2 - y1) / (x2 - x1)
            a = y1 - b * x1
            if any(y > a + b * x + 1e-9 for x, y in pts):
                continue
            cost = sum(w[x] * (a + b * x - y) for x, y in pts)
            if best is None or cost < best[0] - 1e-12:
                best = (cost, a, b)
    _, a_line, b_line = best
    at = lambda t: a_line + b_line * t
    yd, yf = at(cfg.design_temp), at(cfg.foot_temp)
    span = cfg.foot_temp - cfg.design_temp
    # S1/S2 beschrijven de lijn zelf en worden niet begrensd: anders verschuift de lijn. Minimale en
    # maximale aanvoer begrenzen alleen de aanvoer op een bepaald moment (zie 'Advies-aanvoer nu').
    res["advice_supply_design"] = round(yd, 1)
    res["advice_supply_foot"] = round(yf, 1)
    res["advice_slope"] = round((res["advice_supply_design"] - res["advice_supply_foot"]) / span, 3)
    if b_line < 0 and at(t_hi) < cfg.min_supply:
        t_cross = (cfg.min_supply - a_line) / b_line
        msgs.append(f"Boven ca. {t_cross:.0f} °C buiten ligt de advieslijn onder de minimale aanvoer "
                    f"({cfg.min_supply:.0f} °C). Daar geldt de minimale aanvoer; S1/S2 blijven de "
                    f"rechte lijn, zodat die bij koud weer klopt.")
    if cur:
        res["delta_design"] = round(res["advice_supply_design"] - cur[0], 1)
        res["delta_foot"] = round(res["advice_supply_foot"] - cur[1], 1)
    if floor is not None and cfg.advice_mode == "efficient" and at(t_hi) < floor:
        msgs.append(f"Adviesmodus 'efficient': bij zacht weer ligt de lijn onder de anti-pendel-"
                    f"ondergrens ({floor:.1f} °C); de pomp maakt daar kortere cycli. Kies "
                    f"'weinig starts' als minder starts belangrijker is dan rendement.")
    if floor is not None and res["cycling_unavoidable_above"] < cfg.foot_temp:
        msgs.append(f"Boven ca. {res['cycling_unavoidable_above']} °C buiten is de warmtevraag "
                    f"kleiner dan de minimale modulatie ({round(p_min)} W): pendelen is daar "
                    f"onvermijdelijk; de ondergrens van {floor:.1f} °C houdt de cycli zo lang mogelijk.")
    if res["advice_supply_design"] > cfg.max_supply:
        msgs.append("Advies raakt max. aanvoertemperatuur: afgifte mogelijk te klein bij ontwerptemperatuur.")
    return res
