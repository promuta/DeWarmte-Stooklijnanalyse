"""Gewenste kamertemperatuur zichtbaar maken (v0.5.5)."""
import re

import render_dashboard as rd
from analysis import Config, analyse
from conftest import COMP
from simulation import season

S = season()
BASE = dict(current_design_set=45.0, current_foot_set=30.0, current_set_source="t")


def test_room_temp_source():
    unset = analyse(S[-60 * 24:], Config(**BASE), S)
    setv = analyse(S[-60 * 24:], Config(**BASE, target_room_temp=20.0), S)
    assert unset["room_temp_source"] == "gemeten mediaan"
    assert unset["room_temp_used"] == unset["room_temp_measured"]
    assert setv["room_temp_source"] == "ingesteld"
    assert setv["room_temp_used"] == 20.0


def test_sensors_exist_and_are_in_entity_table():
    src = (COMP / "sensor.py").read_text()
    assert '_t("room_target", "Gewenste kamertemperatuur (berekening)", "room_temp_used")' in src
    assert '"room_temp_measured"' in src and '"room_temp_source"' in src
    assert rd.ENTITIES["room_target"] == ("sensor", "Gewenste kamertemperatuur (berekening)")
    assert rd.ENTITIES["room_measured"][0] == "sensor"


def test_dashboard_shows_target_on_now_analysis_and_status():
    tpl = (COMP / "dashboard" / "template.yaml").read_text()
    views = re.split(r"^  - title: ", tpl, flags=re.M)
    by_title = {v.split("\n", 1)[0].strip(): v for v in views[1:]}
    assert "@@room_target@@" in by_title["Nu"]
    assert "@@room_target@@" in by_title["Analyse"]
    assert "room_temp_used" in by_title["Status"] and "room_temp_source" in by_title["Status"]
