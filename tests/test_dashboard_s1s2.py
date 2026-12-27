"""S1/S2-adviesblok op het dashboard (v0.5.8)."""
import math
import re

import pytest
import yaml

import render_dashboard as rd
from conftest import COMP

jinja2 = pytest.importorskip("jinja2")


def _block():
    mapping, _ = rd.build_mapping({}, "p")
    doc = yaml.safe_load(rd.render((COMP / "dashboard" / "template.yaml").read_text(), mapping))
    view = next(v for v in doc["views"] if v.get("path") == "stooklijn")
    card = view["cards"][0]
    assert card["type"] == "markdown" and "DeWarmte" in card["title"]
    return mapping, card["content"]


def _is_number(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def _render(content, states, attrs):
    env = jinja2.Environment()
    env.globals.update(states=lambda e: states.get(e, "unknown"),
                       state_attr=lambda e, a: attrs.get(e, {}).get(a),
                       is_number=_is_number)
    return env.from_string(content).render()


def test_block_is_first_card_and_read_only():
    mapping, content = _block()
    for key in ("status", "advice_design", "advice_foot", "current_design", "current_foot"):
        assert mapping[key] in content
    assert not re.search(r"\b(number|climate|select|switch)\.", content)


def test_block_renders_table():
    m, content = _block()
    out = _render(content,
                  {m["advice_design"]: "35.46", m["advice_foot"]: "22.9",
                   m["current_design"]: "45.0", m["current_foot"]: "30.0", m["status"]: "ok"},
                  {m["status"]: {"design_temp": -10.0, "foot_temp": 15.0}})
    lines = [l.strip() for l in out.splitlines() if l.strip().startswith("|")]
    assert lines[0].startswith("| Stooklijn")
    assert lines[2] == "| **S1** | -10 °C | **35,5 °C** | 45,0 °C | -9,5 °C |"
    assert lines[3] == "| **S2** | 15 °C | **22,9 °C** | 30,0 °C | -7,1 °C |"
    assert len(lines) == 4  # geen lege regels in de tabel


def test_block_without_current_line_and_without_advice():
    m, content = _block()
    out = _render(content, {m["advice_design"]: "35.5", m["advice_foot"]: "22.9"},
                  {m["status"]: {"design_temp": -10.0, "foot_temp": 15.0}})
    assert "| **S1** | -10 °C | **35,5 °C** | – | – |" in out
    out = _render(content, {m["status"]: "onvoldoende data"}, {})
    assert "Nog geen advies beschikbaar (status: onvoldoende data)" in out
