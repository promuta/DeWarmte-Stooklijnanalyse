#!/usr/bin/env python3
"""DeWarmte Stooklijnanalyse 0.8.3 -> 0.8.4: rekenfouten gevonden met Pomp MP-data.

1. Stroom zonder warmteafgifte (bijv. 23-12 00:00-07:00: ~200 W, warmte 0, aanvoer = retour):
   telde als 'ontdooien' en als rustig draaien. Nu: kort (<= 15 min, binnen een run) = ontdooien;
   langer = 'geen warmteafgifte': telt als aan én als pendelgedrag (de pomp kan zijn warmte niet
   kwijt). De aanvoer van zo'n uur (afkoelend water, 18-21 °C) telt niet meer als
   'aanvoer tijdens draaien' en niet als bewijs voor de benodigde aanvoer.
2. Capaciteitsfilter (0.8.3) vergeleek oude uren met de NU ingestelde DeWarmte-lijn. Na een
   stooklijnwijziging gooide dat juist het bewijs weg dat de oude lijn te laag was (29-12: 11 uur,
   kamer 18-19 °C bij aanvoer 30 °C). Nu per uur de stooklijn die toen gold: uit de sensor
   Doel-aanvoertemperatuur als die is ingesteld, anders vastgelegd bij het opslaan van het uur.
   Onbekend -> het uur wordt niet weggefilterd.
3. 'Te weinig aanvoer'-bewijs telt alleen in uren zonder pendelen (zoals 'genoeg'-bewijs al deed).
4. Leerdata gemengd na wisselen van bronsensor (buiten: sensor.buitentemperatuur -> 
   sensor.thuis_buitentemperatuur, ~1,7 K verschil op 21-12). Bij een andere bronsensor worden de
   waarnemingen gewist en opnieuw opgebouwd uit de 5-minutendata van de laatste 10 dagen.
5. Melding als de buitentemperatuur niet van de warmtepomp komt: DeWarmte rekent de stooklijn op
   zijn eigen buitenvoeler.

Gebruik vanuit de hoofdmap van de repo:   python3 patch_v084.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
COMP = ROOT / "custom_components" / "dewarmte_stooklijn"
F = {"manifest": COMP / "manifest.json", "learn": COMP / "learn.py", "coordinator": COMP / "coordinator.py"}
for p in F.values():
    if not p.is_file():
        sys.exit(f"AFGEBROKEN: {p} niet gevonden. Draai dit vanuit de hoofdmap van de repo. Niets gewijzigd.")
src = {k: p.read_text(encoding="utf-8") for k, p in F.items()}
version = json.loads(src["manifest"]).get("version", "")
if version != "0.8.3":
    sys.exit(f"AFGEBROKEN: verwacht versie 0.8.3 (eerst patch_v083.py), gevonden {version!r}. Niets gewijzigd.")
if "NOHEAT_PENDEL" in src["learn"]:
    sys.exit("AFGEBROKEN: patch is al toegepast. Niets gewijzigd.")
new = dict(src)


def rep(key, old, repl):
    if new[key].count(old) != 1:
        sys.exit(f"AFGEBROKEN: anker niet (uniek) gevonden in {F[key].name}:\n{old[:90]!r}\nNiets gewijzigd.")
    new[key] = new[key].replace(old, repl)


# ======================= learn.py =======================
rep("learn", "BAND = 2                 # breedte buitentemperatuurbanden (K)\n",
    "BAND = 2                 # breedte buitentemperatuurbanden (K)\n"
    "DEFROST_MAX = 3          # stroom zonder warmte tot 15 min binnen een run = ontdooien\n"
    "NOHEAT_PENDEL = 4        # >= 20 min stroom zonder warmte in een uur = pendelgedrag\n")
m = re.search(r"def hourly_obs\(.*?\n\n\ndef recommend_curve\(", new["learn"], re.S)
if not m or "defrost += 1" not in m.group(0):
    sys.exit("AFGEBROKEN: hourly_obs in learn.py wijkt af van 0.8.3. Niets gewijzigd.")
new["learn"] = new["learn"][:m.start()] + 'def hourly_obs(rows_5min: list[tuple], min_elec_w: float = 80.0) -> list[tuple]:\n    """5-minutenrijen (ts, t_buiten, t_kamer, aanvoer, elec_w[, retour, warmte_w[, doel]]) -> per uur\n    (ts, t_buiten, t_kamer, aanvoer_bij_warmteafgifte, starts, aan_fractie, ontdooi_intervallen,\n     doel_aanvoer, geen_afgifte_intervallen).\n\n    Elk 5-minuteninterval met stroom >= min_elec_w telt als \'aan\' (ook zonder warmte).\n    Stroom zonder warmte (warmte <= 0, of aanvoer > 0,3 K onder retour):\n    - kort (<= DEFROST_MAX intervallen) en daarna weer warmte: ontdooien;\n    - langer: geen warmteafgifte. De pomp kan zijn warmte niet kwijt (aanvoer ~ retour) en\n      wacht/pendelt. Telt als aan én als pendelgedrag, niet als ontdooien.\n    \'aanvoer\' is het gemiddelde over intervallen mét warmteafgifte (zonder warmtesensor: alle\n    aan-intervallen), zodat afkoelend water tijdens stilstand het niet omlaag trekt.\n    """\n    rows = sorted(r for r in rows_5min if None not in (r[0], r[1], r[4]))\n\n    def no_heat(r):\n        heat = r[6] if len(r) > 6 else None\n        ret = r[5] if len(r) > 5 else None\n        return ((heat is not None and heat <= 0)\n                or (ret is not None and r[3] is not None and r[3] < ret - 0.3))\n\n    state, i, run = [], 0, 0\n    while i < len(rows):\n        if rows[i][4] < min_elec_w:\n            state.append("off"); run = 0; i += 1\n            continue\n        if not no_heat(rows[i]):\n            state.append("heat"); run += 1; i += 1\n            continue\n        j = i\n        while j < len(rows) and rows[j][4] >= min_elec_w and no_heat(rows[j]):\n            j += 1\n        resumes = j < len(rows) and rows[j][4] >= min_elec_w and not no_heat(rows[j])\n        kind = "defrost" if (run >= 2 and resumes and j - i <= DEFROST_MAX) else "noheat"\n        state.extend([kind] * (j - i))\n        if kind == "noheat":\n            run = 0\n        i = j\n\n    hours: dict[int, list] = {}\n    for r, s in zip(rows, state):\n        hours.setdefault(int(r[0] // 3600 * 3600), []).append((r, s))\n    has_heat_sensor = any(len(r) > 6 and r[6] is not None for r in rows)\n    out, prev = [], "off"\n    for h in sorted(hours):\n        lst = hours[h]\n        starts = ons = defrost = noheat = 0\n        sup_on, tgt, rooms = [], [], []\n        for r, s in lst:\n            if s != "off" and prev == "off":\n                starts += 1\n            prev = s\n            if s != "off":\n                ons += 1\n                if r[3] is not None and (s == "heat" or not has_heat_sensor):\n                    sup_on.append(r[3])\n            defrost += s == "defrost"\n            noheat += s == "noheat"\n            if len(r) > 7 and r[7] is not None:\n                tgt.append(r[7])\n            if r[2] is not None:\n                rooms.append(r[2])\n        if len(lst) < 9:          # minder dan 3/4 van het uur aan data: overslaan\n            continue\n        out.append((h, round(sum(r[1] for r, _ in lst) / len(lst), 2),\n                    round(sum(rooms) / len(rooms), 2) if rooms else None,\n                    round(sum(sup_on) / len(sup_on), 2) if sup_on else None,\n                    starts, round(ons / len(lst), 3), defrost,\n                    round(sum(tgt) / len(tgt), 2) if tgt else None, noheat))\n    return out' + "\n\n\ndef recommend_curve(" + new["learn"][m.end():]

rep("learn", "    obs = [o for o in (obs or []) if o[3] is not None or o[5] == 0]\n",
    "    noheat = lambda o: o[8] if len(o) > 8 and o[8] else 0\n"
    "    obs = [o for o in (obs or []) if o[3] is not None or o[5] == 0 or noheat(o)]\n")
rep("learn", "    heating = [o for o in obs if o[5] > 0 and o[3] is not None]\n"
             "    pendel = [o for o in heating if o[4] >= PENDEL_STARTS]\n"
             "    stable = [o for o in heating if o[4] <= 1 and o[5] >= 0.5]\n",
    "    heating = [o for o in obs if o[5] > 0]\n"
    "    pendel = [o for o in heating if o[4] >= PENDEL_STARTS or noheat(o) >= NOHEAT_PENDEL]\n"
    "    stable = [o for o in heating if o[4] <= 1 and o[5] >= 0.5 and not noheat(o)\n"
    "              and o[3] is not None]\n"
    "    res[\"noheat_hours\"] = sum(1 for o in heating if noheat(o) >= NOHEAT_PENDEL)\n")
rep("learn", "        floor = _pct([o[3] for o in pendel], 0.9) + 0.5\n"
    "        f_src = f\"gemeten ({len(pendel)} pendeluren)\"\n",
    "        sup_p = [o[3] for o in pendel if o[3] is not None]\n"
    "        if sup_p:  # pendeluren met aanvoer; alleen stroom zonder warmte -> model blijft\n"
    "            floor = _pct(sup_p, 0.9) + 0.5\n"
    "            f_src = f\"gemeten ({len(pendel)} pendeluren)\"\n")
rep("learn", "    dw = _dw_line(res)\n    not_reached = 0\n",
    "    by_ts = {getattr(s, \"ts\", None): s for s in samples if getattr(s, \"ts\", None) is not None}\n\n"
    "    def target_at(o):\n"
    "        \"\"\"Stooklijn-aanvoer die in dat uur gold: opgeslagen bij het uur, of doelsensor.\"\"\"\n"
    "        if len(o) > 7 and o[7] is not None:\n"
    "            return o[7]\n"
    "        s = by_ts.get(o[0])\n"
    "        return getattr(s, \"target\", None) if s is not None else None\n\n"
    "    not_reached = 0\n")
rep("learn", "        full = [o for o in lst if o[5] >= 0.9 and o[2] is not None and o[0] not in disturbed]\n",
    "        full = [o for o in lst if o[5] >= 0.9 and o[2] is not None and o[0] not in disturbed\n"
    "                and o[3] is not None and not noheat(o)]\n")
rep("learn", "        cold = [o[3] for o in full if o[2] < room - 0.5\n"
             "                and (dw is None or o[3] >= dw(o[1]) - 1.0)]\n"
             "        not_reached += sum(1 for o in full if o[2] < room - 0.5\n"
             "                           and dw is not None and o[3] < dw(o[1]) - 1.0)\n",
    "        # koud, maar de pomp haalde de stooklijn van dat moment niet: capaciteit, geen bewijs.\n"
    "        # Onbekende stooklijn: niet wegfilteren. Pendeluren tellen niet (net als bij 'ok').\n"
    "        cold_h = [o for o in full if o[2] < room - 0.5 and o[4] <= 1]\n"
    "        cold = [o[3] for o in cold_h if target_at(o) is None or o[3] >= target_at(o) - 1.0]\n"
    "        not_reached += len(cold_h) - len(cold)\n")
rep("learn", "    if defrost_ts:\n",
    "    if res[\"noheat_hours\"]:\n"
    "        msgs.append(f\"{res['noheat_hours']} uur met stroomverbruik zonder warmteafgifte (aanvoer ≈ retour): \"\n"
    "                    f\"geteld als pendelgedrag, niet als benodigde aanvoer.\")\n"
    "    if defrost_ts:\n")
rep("learn", "terwijl de pomp de ingestelde \"\n"
             "                    f\"stooklijn niet haalde",
    "terwijl de pomp de toen ingestelde \"\n"
    "                    f\"stooklijn niet haalde")

# ======================= coordinator.py =======================
co = new["coordinator"]
if co.count("CONF_RETURN, CONF_HEAT_POWER)}") != 1:
    sys.exit("AFGEBROKEN: ids-regel van _update_observations niet gevonden in coordinator.py. Niets gewijzigd.")
co = co.replace("CONF_RETURN, CONF_HEAT_POWER)}", "CONF_RETURN, CONF_HEAT_POWER, CONF_TARGET)}")
pat = re.compile(r"(\n\s*None if c\.get\(CONF_HEAT_POWER\) is None else c\[CONF_HEAT_POWER\] \* fh)\)")
if len(pat.findall(co)) != 1:
    sys.exit("AFGEBROKEN: rows-opbouw in coordinator.py niet gevonden. Niets gewijzigd.")
co = pat.sub(lambda mm: mm.group(1) + ",\n                     c.get(CONF_TARGET))", co)
pat = re.compile(r"async def _update_observations\(self, end\)")
if len(pat.findall(co)) != 1:
    sys.exit("AFGEBROKEN: _update_observations(self, end) niet gevonden. Niets gewijzigd.")
co = pat.sub("async def _update_observations(self, end, curve_info=None)", co)
pat = re.compile(r"await self\._update_observations\(end\)")
if len(pat.findall(co)) != 1:
    sys.exit("AFGEBROKEN: aanroep _update_observations(end) niet gevonden. Niets gewijzigd.")
co = pat.sub("await self._update_observations(end, curve_info)", co)
old_store = "            for ob in new_obs[:-1]:  # laatste uur kan onvolledig zijn\n                store[str(int(ob[0]))] = list(ob)\n"
if co.count(old_store) != 1:
    sys.exit("AFGEBROKEN: opslaan van waarnemingen niet gevonden in coordinator.py. Niets gewijzigd.")
co = co.replace(old_store, '''            # Andere bronsensor (bijv. andere buitenvoeler): oude waarnemingen passen niet meer.
            # Wissen en opnieuw opbouwen uit de 5-minutendata van de laatste 10 dagen.
            fp = "|".join(f"{k}={ids[k] or ''}" for k in sorted(ids))
            if learn_data.get("sources") != fp:
                if store and learn_data.get("sources"):
                    _LOGGER.warning("Stooklijnanalyse: bronsensoren gewijzigd; leerdata opnieuw opgebouwd")
                store.clear()
                learn_data["sources"] = fp
            from .live import _piecewise
            cur_pts = {k: (curve_info or {}).get(k) for k in ("s1", "s2")}
            for ob in new_obs[:-1]:  # laatste uur kan onvolledig zijn
                ob = list(ob)
                key = str(int(ob[0]))
                old = store.get(key)
                if ob[7] is None:
                    # stooklijn die bij dit uur hoort: eerder vastgelegd, anders de huidige, maar
                    # alleen voor recente uren (< 7 uur; de analyse draait elke 6 uur en direct na een
                    # stooklijnwijziging). Ouder en onbekend: leeg laten, dan wordt niets weggefilterd.
                    prev = old[7] if old and len(old) > 7 else None
                    recent = ob[0] >= end.timestamp() - 7 * 3600
                    now = _piecewise(cur_pts, ob[1]) if all(cur_pts.values()) and recent else None
                    ob[7] = prev if prev is not None else (None if old else now)
                store[key] = ob
''')
old_lr = '        result["last_run"] = dt_util.now().isoformat(timespec="seconds")\n'
if co.count(old_lr) == 1:
    co = co.replace(old_lr, old_lr + '''        try:
            from homeassistant.helpers import entity_registry as er
            ent = er.async_get(self.hass).async_get(o.get(CONF_OUTDOOR) or "")
            if ent is not None and ent.platform != "dewarmte":
                result["messages"].append(
                    "De buitentemperatuur komt niet van de warmtepomp. DeWarmte rekent de stooklijn op "
                    "zijn eigen buitenvoeler; wijkt jouw sensor af, dan verschuift het S1/S2-advies. "
                    "Kies bij voorkeur de buitentemperatuur van DeWarmte.")
        except Exception:  # noqa: BLE001
            pass
''')
else:
    print("Let op: melding over afwijkende buitenvoeler niet toegevoegd (anker last_run niet gevonden)")
new["coordinator"] = co

m = json.loads(src["manifest"]); m["version"] = "0.8.4"
new["manifest"] = json.dumps(m, indent=2, ensure_ascii=False) + "\n"
for k in ("learn", "coordinator"):
    compile(new[k], str(F[k]), "exec")
for k, p in F.items():
    p.write_text(new[k], encoding="utf-8")
print("Integratie bijgewerkt van 0.8.3 naar 0.8.4")

(ROOT / "tests" / "test_v084.py").write_text('"""v0.8.4: stroom zonder warmte = pendelgedrag; capaciteit per uur; koud-bewijs zonder pendel."""\nimport types\n\nimport learn\n\n\ndef _rows(spec, start=0):\n    """spec: lijst (elec_w, warmte_w, aanvoer, retour) per 5 min."""\n    return [(start + i * 300, 7.2, 19.8, s, e, r, h) for i, (e, h, s, r) in enumerate(spec)]\n\n\ndef test_long_no_heat_is_pendel_not_defrost():\n    # 23-12 MP: 1 uur ~200 W, warmte 0, aanvoer = retour\n    obs = learn.hourly_obs(_rows([(200, 0, 19.0, 19.0)] * 12))\n    h = obs[0]\n    assert h[5] == 1.0 and h[6] == 0 and h[8] == 12      # aan, geen ontdooien, 12x geen afgifte\n    assert h[3] is None                                    # afkoelend water telt niet als aanvoer\n\n\ndef test_short_no_heat_in_run_is_defrost():\n    spec = [(900, 3000, 33, 30)] * 4 + [(900, -300, 29, 31)] * 2 + [(900, 3000, 33, 30)] * 6\n    h = learn.hourly_obs(_rows(spec))[0]\n    assert h[6] == 2 and h[8] == 0 and h[4] == 1 and h[3] == 33.0\n\n\ndef _refine(obs, target=None):\n    res = {"status": "ok", "messages": [], "min_modulation_w": 2000,\n           "need_params": {"room": 20.0, "H": 160.0, "tb": 16.0, "K": 170.0, "n": 1.3, "c": 0.001,\n                           "margin": 1.0}}\n    cfg = types.SimpleNamespace(min_running_power=300, design_temp=-10.0, foot_temp=15.0,\n                                advice_mode="weinig_starts", min_supply=20.0, max_supply=55.0)\n    samples = [types.SimpleNamespace(ts=o[0], t_out=o[1], p_heat_min=None, target=target, supply=None,\n                                     ret=None, t_room=None, p_heat=None) for o in obs]\n    return learn.refine(res, cfg, samples, obs)\n\n\ndef test_no_heat_hours_count_as_pendel_and_not_as_stable():\n    base = [(i * 3600, 7.0, 20.1, 30.0, 0, 1.0, 0, None, 0) for i in range(20)]\n    idle = [((30 + i) * 3600, 7.2, 19.8, None, 0, 1.0, 0, None, 12) for i in range(6)]\n    r = _refine(base + idle)\n    assert r["noheat_hours"] == 6\n    assert r["floor_source"].startswith("model")      # geen aanvoer in die uren -> model blijft\n    assert any("zonder warmteafgifte" in m for m in r["messages"])\n\n\ndef test_capacity_uses_target_of_that_hour():\n    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]\n    cold_old_curve = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, 30.5, 0) for i in range(6)]\n    cold_capacity = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, 33.0, 0) for i in range(6)]\n    cold_unknown = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, None, 0) for i in range(6)]\n    a, b, c = _refine(base + cold_old_curve), _refine(base + cold_capacity), _refine(base + cold_unknown)\n    assert a["capacity_hours"] == 0 and c["capacity_hours"] == 0 and b["capacity_hours"] == 6\n\n    def at8(r):\n        return r["advice_supply_design"] + (r["advice_supply_foot"] - r["advice_supply_design"]) * 18 / 25\n\n    assert at8(a) > at8(b) and abs(at8(a) - at8(c)) < 0.05\n\n\ndef test_target_from_hourly_sensor():\n    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]\n    cold = [((20 + i) * 3600, 8.4, 19.0, 30.0, 0, 1.0, 0, None, 0) for i in range(6)]\n    assert _refine(base + cold, target=33.0)["capacity_hours"] == 6\n\n\ndef test_cold_pendel_hours_are_not_evidence():\n    base = [(i * 3600, 8.4, 20.1, 27.0, 0, 1.0, 0, None, 0) for i in range(10)]\n    cold_pendel = [((20 + i) * 3600, 8.4, 19.0, 30.0, 3, 1.0, 0, None, 0) for i in range(6)]\n    r = _refine(base + cold_pendel)\n    assert r["capacity_hours"] == 0\n    assert all(p["aanvoer"] is None or p["aanvoer"] < 30.5 or p["bron"] != "gemeten"\n               for p in r["curve"] if 8 <= p["buiten"] < 10)\n', encoding="utf-8")
print("Test geschreven: tests/test_v084.py")
cl = ROOT / "CHANGELOG.md"
if cl.is_file():
    s = cl.read_text(encoding="utf-8")
    if "## 0.8.4" not in s and s.startswith("# Changelog\n\n"):
        cl.write_text(s.replace("# Changelog\n\n", "# Changelog\n\n## 0.8.4\n"
                                "- Stroom zonder warmteafgifte (> 15 min) telt als aan én als pendelgedrag, niet als ontdooien;\n"
                                "  de afkoelende aanvoer telt niet meer als benodigde aanvoer.\n"
                                "- Capaciteitsfilter vergelijkt met de stooklijn die in dat uur gold (doelsensor of\n"
                                "  vastgelegd per uur), niet met de huidige. Onbekend: niet wegfilteren.\n"
                                "- 'Te weinig aanvoer'-bewijs alleen uit uren zonder pendelen.\n"
                                "- Leerdata opnieuw opgebouwd bij een andere bronsensor; melding als de buitentemperatuur\n"
                                "  niet van de warmtepomp komt.\n\n", 1), encoding="utf-8")
        print("CHANGELOG.md bijgewerkt")
print("\nKlaar. Controleer met:  python3 -m pytest -q tests && git diff --stat")
