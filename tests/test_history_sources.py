"""Historiegrafieken gebruiken de bronsensoren (v0.5.6)."""
import re

import yaml

import render_dashboard as rd
from conftest import COMP

OPTS = {"outdoor_sensor": "sensor.verwarming_dewarmte_outdoor_temperature",
        "room_sensor": "sensor.tado_woonkamer_temperatuur",
        "supply_sensor": "sensor.verwarming_dewarmte_supply_temperature",
        "return_sensor": "sensor.verwarming_dewarmte_actual_temperature",
        "heat_power_sensor": "sensor.verwarming_dewarmte_heat_output",
        "elec_power_sensor": "sensor.verwarming_dewarmte_electricity_consumption"}


def _render(opts):
    mapping, _ = rd.build_mapping({}, "p")
    rd.add_sources(mapping, opts)
    return yaml.safe_load(rd.render((COMP / "dashboard" / "template.yaml").read_text(), mapping))


def _cards(doc, card_type):
    for view in doc["views"]:
        for card in view["cards"]:
            for c in card.get("cards", [card]):
                if c.get("type") == card_type:
                    yield c


def _ids(card):
    return [e.get("entity") if isinstance(e, dict) else e
            for e in card.get("entities", []) if not isinstance(e, dict) or "entity" in e]


def test_history_graphs_use_source_sensors():
    doc = _render(OPTS)
    graph_ids = [i for c in _cards(doc, "history-graph") for i in _ids(c)]
    for eid in OPTS.values():
        assert eid in graph_ids
    assert "sensor.p_buitentemperatuur" not in graph_ids
    assert "sensor.p_geleverd_warmtevermogen" not in graph_ids


def test_tiles_and_gauges_keep_live_sensors():
    doc = _render(OPTS)
    entity_ids = [i for c in _cards(doc, "entities") for i in _ids(c)]
    assert "sensor.p_buitentemperatuur" in entity_ids
    assert not set(OPTS.values()) & set(entity_ids)
    gauges = [c["entity"] for c in _cards(doc, "gauge")]
    assert "sensor.p_geleverd_warmtevermogen" in gauges


def test_fallback_without_options_equals_live_sensors():
    doc = _render({})
    graph_ids = [i for c in _cards(doc, "history-graph") for i in _ids(c)]
    assert "sensor.p_buitentemperatuur" in graph_ids


def test_only_sensor_domain_accepted_as_source():
    mapping, _ = rd.build_mapping({}, "p")
    used = rd.add_sources(mapping, {"outdoor_sensor": "climate.woonkamer",
                                    "room_sensor": "sensor.ok_1"})
    assert used == ["src_room"]
    assert mapping["src_outdoor"] == mapping["outdoor_now"]


def test_options_from_config_entries(tmp_path):
    import json
    (tmp_path / ".storage").mkdir()
    (tmp_path / ".storage" / "core.config_entries").write_text(json.dumps({"data": {"entries": [
        {"domain": "dewarmte", "data": {"outdoor_sensor": "sensor.nope"}, "options": {}},
        {"domain": "dewarmte_stooklijn", "data": {"outdoor_sensor": "sensor.a"},
         "options": {"room_sensor": "sensor.b"}}]}}))
    opts = rd.options_from_config_entries(tmp_path)
    assert opts["outdoor_sensor"] == "sensor.a" and opts["room_sensor"] == "sensor.b"
