"""v0.6.0: pompmodel, minimale modulatie, pendelen, benodigde aanvoer, 24-uurswaarden, uitleg."""
import re

import pytest
import yaml

import live
import models
import render_dashboard as rd
from analysis import Config, analyse
from conftest import COMP
from simulation import season
from simulation_ao import ao_season

MP = season()
AO = ao_season()


# ---------------- pompmodel ----------------
def test_detect_model_from_entity_ids():
    assert models.detect(["number.verwarming_dewarmte_mp_m_1104_heat_curve_s1_outside_temperature"]) == "mp"
    assert models.detect(["number.dewarmte_ao_a_2203_heat_curve_s1_outside_temperature"]) == "ao"
    assert models.detect(["number.foo_heat_curve_s1"]) is None
    assert models.resolve("ao", []) == "ao"
    assert models.resolve("anders", ["number.dewarmte_mp_x"]) is None
    assert models.resolve("auto", ["number.dewarmte_mp_x"]) == "mp"


# ---------------- minimale modulatie ----------------
def test_measured_min_modulation_too_high_on_ao():
    """Met minimaal 30 °C aanvoer regelt de AO niet terug: de meting valt veel te hoog uit."""
    r = analyse(AO[-60 * 24:], Config(emitter_exponent=1.25), AO)
    assert r["min_modulation_measured_w"] > 2 * models.MIN_MODULATION["ao"]


def test_model_value_used_and_warned():
    r = analyse(AO[-60 * 24:], Config(emitter_exponent=1.25, model_name="AO",
                                      model_min_modulation=1400), AO)
    assert r["min_modulation_w"] == 1400 and r["min_modulation_source"] == "pompmodel AO"
    assert any("veel hoger dan het minimum" in m for m in r["messages"])


def test_setting_beats_model():
    r = analyse(AO[-60 * 24:], Config(min_modulation=1800, model_min_modulation=1400), AO)
    assert r["min_modulation_w"] == 1800 and r["min_modulation_source"] == "ingesteld"


def test_ao_advice_no_longer_raised_in_mild_weather():
    """Feedback AO-gebruiker: advies 'verhogen' bij zacht weer kwam door de te hoge meting."""
    ana = AO[-60 * 24:]
    old = analyse(ana, Config(emitter_exponent=1.25, advice_mode="weinig_starts"), AO)
    new = analyse(ana, Config(emitter_exponent=1.25, advice_mode="weinig_starts",
                              model_name="AO", model_min_modulation=1400), AO)
    at9 = lambda r: r["advice_supply_design"] + (r["advice_supply_foot"] - r["advice_supply_design"]) * 19 / 25
    assert at9(new) < at9(old) - 2
    assert new["supply_floor"] < old["supply_floor"]


# ---------------- pendelen ----------------
def test_thermostat_cycles_are_not_pendelen():
    r = analyse(AO[-60 * 24:], Config(emitter_exponent=1.25, model_min_modulation=1400), AO)
    assert r["pendel_ratio"] < 5
    assert r["avg_run_hours"] >= 2
    assert r["runs_per_day"] is not None


def test_real_short_cycling_still_detected():
    r = analyse(MP[-60 * 24:], Config(min_modulation=2350), MP)
    assert r["pendel_ratio"] > 20
    assert r["pendel_hours"] <= r["on_hours"]


# ---------------- 24 uur en benodigde aanvoer ----------------
def test_24h_delivered_vs_demand_comparable():
    r = analyse(AO[-60 * 24:], Config(emitter_exponent=1.25, model_min_modulation=1400), AO)
    assert r["heat_power_24h_w"] == pytest.approx(r["heat_demand_24h_w"], rel=0.35)
    assert "t_out_24h" in r


def test_live_need_and_clamp():
    r = analyse(MP[-60 * 24:], Config(min_modulation=2350), MP)
    out = live.compute({"outdoor": 5.0}, r, {"design_temp": -10, "foot_temp": 15,
                                             "min_supply": 20, "max_supply": 55})
    need = out["need_target_now"]
    assert need is not None and out["advice_target_now"] >= need - 0.1
    assert live.compute({"outdoor": 30.0}, r, {})["need_target_now"] is None
    capped = live.compute({"outdoor": 15.0}, r, {"min_supply": 40})
    assert capped["advice_target_now"] == 40.0
    assert set(out) == set(live.KEYS)


# ---------------- dashboard ----------------
def _doc():
    mapping, _ = rd.build_mapping({}, "p")
    return mapping, yaml.safe_load(rd.render((COMP / "dashboard" / "template.yaml").read_text(), mapping))


def test_dashboard_has_explanations():
    m, doc = _doc()
    paths = [v["path"] for v in doc["views"]]
    assert paths[-1] == "uitleg"
    uitleg = doc["views"][-1]
    text = " ".join(c.get("content", "") for c in uitleg["cards"])
    for word in ("Stookgrens", "Minimale modulatie", "Pendelen", "Momentaan", "S1 / S2"):
        assert word in text
    nu = next(v for v in doc["views"] if v["path"] == "nu")
    titles = [c.get("title") for c in nu["cards"]]
    assert "Waarom verschillen deze waarden?" in titles
    flat = yaml.safe_dump(nu)
    for k in ("need_target_now", "heat_power_24h", "heat_demand_24h"):
        assert m[k] in flat
    analyse_view = next(v for v in doc["views"] if v["path"] == "analyse")
    assert m["runs_per_day"] in yaml.safe_dump(analyse_view)
    assert not re.search(r"\b(number|climate|select|switch)\.", yaml.safe_dump(doc))


def test_old_uppercase_option_still_works():
    assert models.resolve("MP", []) == "mp" and models.resolve("AO", []) == "ao"


def test_option_values_are_valid_translation_keys():
    import re
    from conftest import COMP
    import json
    for f in ("nl.json", "en.json"):
        opts = json.loads((COMP / "translations" / f).read_text())["selector"]["heat_pump_model"]["options"]
        assert all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*[a-z0-9]|[a-z0-9]", k) for k in opts)
