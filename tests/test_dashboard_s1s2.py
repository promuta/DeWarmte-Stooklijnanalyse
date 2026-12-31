"""S1/S2-adviesblok (v0.8.0): geadviseerde buiten- en aanvoertemperatuur per punt."""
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
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _render(content, states, attrs):
    env = jinja2.Environment()
    env.globals.update(states=lambda e: states.get(e, "unknown"),
                       state_attr=lambda e, a: attrs.get(e, {}).get(a), is_number=_is_number)
    return env.from_string(content).render()


def test_block_is_first_card_and_read_only():
    _, content = _block()
    assert not re.search(r"\b(number|climate|select|switch)\.", content)


def test_block_renders_points():
    m, content = _block()
    rec = {"s1": [-10.0, 39.5], "s2": [13.0, 29.0], "s1_reden": "ontwerptemperatuur",
           "s2_reden": "ondergrens"}
    out = _render(content, {m["status"]: "ok", m["setting"]: "Stel in de DeWarmte-app in: S1 -10 °C → 39,5 °C · S2 13 °C → 29,0 °C"},
                  {m["status"]: {"recommended_curve": rec,
                                 "dewarmte_curve": {"s1": [-10.0, 43.0], "s2": [15.0, 28.0]}}})
    lines = [l.strip() for l in out.splitlines() if l.strip().startswith("|")]
    assert lines[2] == "| **S1** | **-10 °C** | **39,5 °C** | -10 °C · 43,0 °C |"
    assert lines[3] == "| **S2** | **13 °C** | **29,0 °C** | 15 °C · 28,0 °C |"
    assert len(lines) == 4 and "daarbuiten houdt hij de aanvoer vast" in out
    assert "### Stel in" in out


def test_block_without_current_and_without_advice():
    m, content = _block()
    rec = {"s1": [-10.0, 39.5], "s2": [13.0, 29.0], "s1_reden": "x", "s2_reden": "y"}
    out = _render(content, {}, {m["status"]: {"recommended_curve": rec}})
    assert "| **S2** | **13 °C** | **29,0 °C** | – |" in out
    out = _render(content, {m["status"]: "onvoldoende data"}, {})
    assert "Nog geen advies beschikbaar (status: onvoldoende data)" in out
