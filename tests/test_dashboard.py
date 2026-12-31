import json
import re
from pathlib import Path

import pytest
import yaml

import render_dashboard as rd
from conftest import COMP


def _keys_from_source():
    keys = set()
    for f in ("sensor.py",):
        keys |= set(re.findall(r'_[tkw]\("([a-z0-9_]+)"', (COMP / f).read_text()))
        keys |= set(re.findall(r'Desc\(key="([a-z0-9_]+)"', (COMP / f).read_text()))
    for f, suf in (("binary_sensor.py", "running"), ("image.py", "chart"), ("button.py", "recalc"), ("button.py", "reset_learning"), ("button.py", "export"), ("sensor.py", "setting")):
        assert f'_{suf}"' in (COMP / f).read_text()
        keys.add(suf)
    return keys


def test_entity_table_matches_code():
    assert set(rd.ENTITIES) == _keys_from_source()


def test_render_with_registry(tmp_path):
    ents = [{"platform": "dewarmte_stooklijn", "unique_id": f"01ABC_{k}",
             "entity_id": f"{d}.verwarming_x_{k}"} for k, (d, _) in rd.ENTITIES.items()]
    ents.append({"platform": "dewarmte", "unique_id": "x_y", "entity_id": "number.foo"})
    (tmp_path / ".storage").mkdir()
    (tmp_path / ".storage" / "core.entity_registry").write_text(json.dumps({"data": {"entities": ents}}))
    (tmp_path / "configuration.yaml").write_text("")
    out = tmp_path / "dash.yaml"
    assert rd.main(["--config", str(tmp_path), "--output", str(out)]) == 0
    text = out.read_text()
    assert "@@" not in text and "verwarming_x_cop_now" in text
    yaml.safe_load(text)


def test_dashboard_is_read_only():
    text = rd.render((COMP / "dashboard" / "template.yaml").read_text(),
                     rd.build_mapping({}, "p")[0])
    doc = yaml.safe_load(text)
    ids = re.findall(r"\b([a-z_]+)\.p_[a-z0-9_]+", text)
    assert set(ids) <= {"sensor", "binary_sensor", "image", "button"}
    assert ids.count("button") == 6          # alleen Herbereken (2 plekken)
    assert len(doc["views"]) == 5


def test_forbidden_domain_rejected():
    with pytest.raises(ValueError):
        rd.render("entity: @@x@@", {"x": "climate.woonkamer"})
