"""Logica-test config_flow/discovery met stubs (geen Home Assistant nodig)."""
import importlib
import sys
import types

from conftest import COMP


def _stub_ha():
    def mod(name, **kw):
        m = types.ModuleType(name)
        m.__dict__.update(kw)
        sys.modules[name] = m
        return m

    class Marker:
        def __init__(self, schema, default=None, description=None):
            self.schema, self.description = schema, description

    class Schema:
        def __init__(self, s):
            self.schema = s

    class NumberSelectorConfig(dict):
        def __init__(self, **kw):
            if "unit_of_measurement" in kw and not isinstance(kw["unit_of_measurement"], str):
                raise ValueError("unit_of_measurement moet tekst zijn")  # gedrag van HA (HTTP 400)
            super().__init__(**kw)

    class Any_:
        def __init__(self, *a, **k):
            self.a, self.k = a, k

    mod("voluptuous", Schema=Schema, Required=type("Required", (Marker,), {}),
        Optional=type("Optional", (Marker,), {}))
    mod("homeassistant")
    h = mod("homeassistant.helpers")
    mod("homeassistant.config_entries",
        ConfigFlow=type("CF", (), {"__init_subclass__": classmethod(lambda c, **k: None)}),
        OptionsFlow=object)
    mod("homeassistant.core", callback=lambda f: f, HomeAssistant=object)
    mod("homeassistant.data_entry_flow", section=Any_)
    sel = mod("homeassistant.helpers.selector", **{n: Any_ for n in [
        "EntitySelector", "EntitySelectorConfig", "NumberSelector", "SelectSelector",
        "SelectSelectorConfig", "BooleanSelector"]})
    sel.NumberSelectorConfig = NumberSelectorConfig
    sel.NumberSelectorMode = types.SimpleNamespace(BOX="box")
    h.selector = sel
    h.entity_registry = mod("homeassistant.helpers.entity_registry", async_get=None)
    pkg = mod("dws")
    pkg.__path__ = [str(COMP)]
    return (importlib.import_module("dws.config_flow"), importlib.import_module("dws.const"),
            importlib.import_module("dws.discovery"))


IDS = ["number.verwarming_dewarmte_mp_m_1104_heat_curve_fixed_temperature",
       "number.verwarming_dewarmte_mp_m_1104_heat_curve_s1_outside_temperature",
       "number.verwarming_dewarmte_mp_m_1104_heat_curve_s1_target_temperature",
       "number.verwarming_dewarmte_mp_m_1104_heat_curve_s2_outside_temperature",
       "number.verwarming_dewarmte_mp_m_1104_heat_curve_s2_target_temperature",
       "number.verwarming_dewarmte_mp_m_1104_heating_performance_backup_temperature"]


def test_config_flow_logic():
    cf, c, disc = _stub_ha()
    E = lambda e: types.SimpleNamespace(entity_id=e, platform="dewarmte", disabled_by=None)
    disc.er.async_get = lambda h: types.SimpleNamespace(entities={i: E(i) for i in IDS})
    found = disc.discover_curve(None)
    assert found[c.CONF_CURVE_S2_SUP].endswith("s2_target_temperature")
    m, src = disc.resolve_curve(None, {c.CONF_CURVE_S1_SUP: "input_number.eigen"})
    assert src[c.CONF_CURVE_S1_SUP] == "ingesteld" and src[c.CONF_CURVE_S2_SUP] == "automatisch"

    # schema bouwen mag niet falen (regressie HTTP 400 bij veld zonder eenheid)
    sch = cf.options_schema({**c.DEFAULTS, **found})
    assert [k.schema for k in sch.schema] == ["sensors", "curve", "analysis", "advanced"]

    ui = {"sensors": {c.CONF_OUTDOOR: "sensor.o", c.CONF_HEAT_ENERGY: "sensor.he"},
          "curve": {**found, c.CONF_CURVE_REDETECT: False},
          "analysis": {k: c.DEFAULTS[k] for k in cf.ANALYSIS_FIELDS},
          "advanced": {**{k: c.DEFAULTS[k] for k in cf.ADVANCED_FIELDS},
                       c.CONF_MIN_MODULATION: 2350}}
    flat = cf.flatten({"current_design_set": 45, **ui})
    assert cf.validate(flat) == {}
    n = cf.normalise(flat)
    assert "current_design_set" not in n and n[c.CONF_MIN_MODULATION] == 2350
    ui["curve"][c.CONF_CURVE_REDETECT] = True
    assert all(v == "" for k, v in cf.normalise(cf.flatten(ui)).items() if k in c.CURVE_KEYS)
    bad = cf.flatten(ui)
    bad[c.CONF_CURVE_REDETECT] = False
    bad[c.CONF_CURVE_S2_SUP] = ""
    assert cf.validate(bad) == {"base": "curve_partial"}
    assert set(cf.ANALYSIS_FIELDS) | set(cf.ADVANCED_FIELDS) == set(c.DEFAULTS)
