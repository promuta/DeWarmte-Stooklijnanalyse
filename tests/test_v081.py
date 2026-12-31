"""v0.8.1: eenduidige adviestekst en export."""
import advice_text as at

REC = {"recommended_curve": {"s1": [-10.0, 39.5], "s2": [13.0, 29.0]}}


def test_setting_text():
    assert at.setting_text(REC) == "Stel in de DeWarmte-app in: S1 -10 °C → 39,5 °C · S2 13 °C → 29,0 °C"
    assert at.setting_text({"recommended_curve": {"s1": [-0.2, 40], "s2": [8, 30]}}).startswith(
        "Stel in de DeWarmte-app in: S1 0 °C → 40,0 °C")
    assert at.setting_text({}) is None and at.log_text(None) == "nog geen advies"


def test_export_cleans_secrets():
    import importlib.util, sys, types
    from conftest import COMP
    for name in ("homeassistant", "homeassistant.components", "homeassistant.components.recorder",
                 "homeassistant.components.recorder.statistics", "homeassistant.util"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules["homeassistant.components.recorder"].get_instance = None
    sys.modules["homeassistant.components.recorder.statistics"].statistics_during_period = None
    sys.modules["homeassistant.util"].dt = None
    spec = importlib.util.spec_from_file_location("export_mod", COMP / "export.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod._clean({"outdoor_sensor": "sensor.x", "password": "geheim", "nested": {"api_key": 1, "a": 2}})
    assert out == {"outdoor_sensor": "sensor.x", "nested": {"a": 2}}
    assert mod.NAME_RE.fullmatch("export_20261231_1712.json")
    for bad in ("../secrets.yaml", "export_x.json", "export_20261231_1712.json/../a"):
        assert not mod.NAME_RE.fullmatch(bad)
    assert "www" not in mod.SUBDIR


def test_export_markdown_link():
    import math, yaml, jinja2
    import render_dashboard as rd
    from conftest import COMP
    mapping, _ = rd.build_mapping({}, "p")
    doc = yaml.safe_load(rd.render((COMP / "dashboard" / "template.yaml").read_text(), mapping))
    card = next(c for v in doc["views"] for c in v["cards"] if c.get("title") == "Export voor analyse")
    env = jinja2.Environment()
    e = {"bestand": "export_20261231_1712.json", "pad": "/config/x", "url": "/api/x?authSig=abc",
         "geldig_tot": "18:12"}
    env.globals.update(state_attr=lambda ent, a: e if a == "last_export" else None)
    out = env.from_string(card["content"]).render()
    assert "[export_20261231_1712.json downloaden](/api/x?authSig=abc)" in out and "18:12" in out
    env.globals.update(state_attr=lambda ent, a: {**e, "url": None} if a == "last_export" else None)
    assert "`/config/x`" in env.from_string(card["content"]).render()
