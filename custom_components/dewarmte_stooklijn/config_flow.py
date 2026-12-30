"""Configuratie: sensoren, stooklijn-koppeling (automatisch voorgevuld, altijd wijzigbaar),
analyse- en geavanceerde parameters. Opties zijn gegroepeerd in secties."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector as sel

from .const import *  # noqa: F403
from .discovery import discover_curve

SEC_SENSORS, SEC_CURVE, SEC_ANALYSIS, SEC_ADVANCED = "sensors", "curve", "analysis", "advanced"


def _sensor(dc=None):
    cfg = (sel.EntitySelectorConfig(domain="sensor", device_class=dc) if dc
           else sel.EntitySelectorConfig(domain="sensor"))
    return sel.EntitySelector(cfg)


def _curve_number():
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=["number", "input_number", "sensor"]))


def _curve_mode():
    return sel.EntitySelector(sel.EntitySelectorConfig(domain=["select", "input_select", "sensor"]))


def _num(lo, hi, step, unit=None):
    # unit_of_measurement alleen meegeven als die er is: None wordt door HA geweigerd (HTTP 400)
    return sel.NumberSelector(sel.NumberSelectorConfig(
        min=lo, max=hi, step=step, mode=sel.NumberSelectorMode.BOX,
        **({"unit_of_measurement": unit} if unit else {})))


def _select(options, key):
    return sel.SelectSelector(sel.SelectSelectorConfig(options=list(options), translation_key=key))


def _key(key: str, cur: dict, required: bool):
    v = cur.get(key)
    desc = {"suggested_value": v} if v not in (None, "") else None
    return (vol.Required if required else vol.Optional)(key, description=desc)


SENSOR_FIELDS = {
    CONF_OUTDOOR: (True, lambda: _sensor("temperature")),
    CONF_ROOM: (True, lambda: _sensor("temperature")),
    CONF_SUPPLY: (True, lambda: _sensor("temperature")),
    CONF_RETURN: (True, lambda: _sensor("temperature")),
    CONF_TARGET: (False, lambda: _sensor("temperature")),
    CONF_HEAT_POWER: (False, lambda: _sensor("power")),
    CONF_HEAT_ENERGY: (False, lambda: _sensor("energy")),
    CONF_ELEC_POWER: (False, lambda: _sensor("power")),
    CONF_ELEC_ENERGY: (False, lambda: _sensor("energy")),
}
CURVE_FIELDS = {
    CONF_CURVE_S1_OUT: _curve_number,
    CONF_CURVE_S1_SUP: _curve_number,
    CONF_CURVE_S2_OUT: _curve_number,
    CONF_CURVE_S2_SUP: _curve_number,
    CONF_CURVE_FIXED: _curve_number,
    CONF_CURVE_MODE: _curve_mode,
}
ANALYSIS_FIELDS = {
    CONF_ADVICE_MODE: lambda: _select(ADVICE_MODES, "advice_mode"),
    CONF_HP_MODEL: lambda: _select(HP_MODELS, "heat_pump_model"),
    CONF_EMITTER: lambda: _select(EMITTERS, "emitter"),
    CONF_TARGET_ROOM: lambda: _num(0, 25, 0.1, "°C"),
    CONF_DESIGN_TEMP: lambda: _num(-25, 0, 1, "°C"),
    CONF_FOOT_TEMP: lambda: _num(5, 20, 1, "°C"),
}
ADVANCED_FIELDS = {
    CONF_MIN_MODULATION: lambda: _num(0, 20000, 50, "W"),
    CONF_MARGIN: lambda: _num(0, 5, 0.5, "K"),
    CONF_MIN_SUPPLY: lambda: _num(15, 40, 0.5, "°C"),
    CONF_MAX_SUPPLY: lambda: _num(30, 75, 1, "°C"),
    CONF_DAYS: lambda: _num(7, 365, 1, "dagen"),
    CONF_CHART_DAYS: lambda: _num(0, 1095, 1, "dagen"),
    CONF_MOD_PERCENTILE: lambda: _num(1, 50, 1, "%"),
    CONF_EMITTER_N: lambda: _num(0, 2, 0.05),
    CONF_PENDEL_DT: lambda: _num(0, 5, 0.1, "K"),
    CONF_MIN_RUN_HEAT: lambda: _num(0, 5000, 50, "W"),
    CONF_MIN_RUN_ELEC: lambda: _num(0, 2000, 10, "W"),
    CONF_EXCLUDE_ABOVE: lambda: _num(0, 75, 1, "°C"),
    CONF_MIN_DAYS: lambda: _num(3, 60, 1, "dagen"),
    CONF_MIN_DAY_HOURS: lambda: _num(12, 24, 1, "uur"),
    CONF_MAX_DAY_TEMP: lambda: _num(5, 25, 0.5, "°C"),
    CONF_MIN_EMITTER_HOURS: lambda: _num(3, 200, 1, "uur"),
    CONF_INTERVAL: lambda: _num(1, 24, 1, "uur"),
}


def sensor_schema(cur: dict) -> vol.Schema:
    return vol.Schema({_key(k, cur, req): f() for k, (req, f) in SENSOR_FIELDS.items()})


def curve_schema(cur: dict, with_redetect: bool) -> vol.Schema:
    s = {_key(k, cur, False): f() for k, f in CURVE_FIELDS.items()}
    if with_redetect:
        s[vol.Optional(CONF_CURVE_REDETECT, default=False)] = sel.BooleanSelector()
    return vol.Schema(s)


def options_schema(cur: dict) -> vol.Schema:
    return vol.Schema({
        vol.Required(SEC_SENSORS): section(sensor_schema(cur), {"collapsed": True}),
        vol.Required(SEC_CURVE): section(curve_schema(cur, True), {"collapsed": False}),
        vol.Required(SEC_ANALYSIS): section(
            vol.Schema({_key(k, cur, True): f() for k, f in ANALYSIS_FIELDS.items()}),
            {"collapsed": False}),
        vol.Required(SEC_ADVANCED): section(
            vol.Schema({_key(k, cur, True): f() for k, f in ADVANCED_FIELDS.items()}),
            {"collapsed": True}),
    })


def flatten(user_input: dict) -> dict:
    flat: dict[str, Any] = {}
    for k, v in user_input.items():
        if isinstance(v, dict):
            flat.update(v)
        else:
            flat[k] = v
    return flat


def validate(inp: dict) -> dict[str, str]:
    if not (inp.get(CONF_HEAT_POWER) or inp.get(CONF_HEAT_ENERGY)):
        return {"base": "need_heat"}
    filled = [bool(inp.get(k)) for k in CURVE_REQUIRED]
    if any(filled) and not all(filled) and not inp.get(CONF_CURVE_REDETECT):
        return {"base": "curve_partial"}
    if inp.get(CONF_CURVE_S1_OUT) and inp.get(CONF_CURVE_S1_OUT) == inp.get(CONF_CURVE_S2_OUT):
        return {"base": "curve_same_point"}
    if CONF_DESIGN_TEMP in inp and float(inp[CONF_DESIGN_TEMP]) >= float(inp[CONF_FOOT_TEMP]):
        return {"base": "design_ge_foot"}
    if CONF_MIN_SUPPLY in inp and float(inp[CONF_MIN_SUPPLY]) >= float(inp[CONF_MAX_SUPPLY]):
        return {"base": "min_ge_max_supply"}
    return {}


def normalise(inp: dict) -> dict:
    """Lege optionele velden expliciet leeg opslaan; 'opnieuw zoeken' wist de stooklijn-koppeling.
    Alleen bekende sleutels (ruimt opties van oude versies op)."""
    out = dict(inp)
    for k in SENSOR_KEYS + CURVE_KEYS:
        out.setdefault(k, "")
    if out.pop(CONF_CURVE_REDETECT, False):
        for k in CURVE_KEYS:
            out[k] = ""
    known = set(DEFAULTS) | set(SENSOR_KEYS) | set(CURVE_KEYS)
    return {k: v for k, v in out.items() if k in known}


class StooklijnConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._sensors: dict = {}

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = validate(user_input)
            if not errors:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                self._sensors = user_input
                return await self.async_step_curve()
        return self.async_show_form(
            step_id="user", data_schema=sensor_schema(user_input or {}), errors=errors)

    async def async_step_curve(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = validate({**self._sensors, **user_input})
            if not errors:
                opts = normalise({**DEFAULTS, **user_input})
                for k in SENSOR_KEYS:
                    opts.pop(k, None)
                return self.async_create_entry(
                    title=DEVICE_NAME, data=self._sensors, options=opts)
        found = discover_curve(self.hass)
        return self.async_show_form(
            step_id="curve", data_schema=curve_schema(user_input or found, False), errors=errors,
            description_placeholders={"found": "ja" if found else "nee"})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return StooklijnOptionsFlow()


class StooklijnOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            flat = flatten(user_input)
            errors = validate(flat)
            if not errors:
                return self.async_create_entry(data=normalise(flat))
            cur = flat
        else:
            cur = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
            found = discover_curve(self.hass)
            for k in CURVE_KEYS:
                if not cur.get(k) and found.get(k):
                    cur[k] = found[k]
        return self.async_show_form(
            step_id="init", data_schema=options_schema(cur), errors=errors)
