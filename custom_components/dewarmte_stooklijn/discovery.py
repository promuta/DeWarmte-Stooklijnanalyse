"""Automatisch zoeken van de stooklijn-entiteiten van de DeWarmte-integratie."""
from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import CURVE_SUFFIXES, CURVE_KEYS, CURVE_REQUIRED, CONF_CURVE_MODE, DEWARMTE_PLATFORM

_LOGGER = logging.getLogger(__name__)


def discover_curve(hass: HomeAssistant) -> dict[str, str]:
    """-> {curve_key: entity_id}; leeg als geen volledige stooklijn gevonden."""
    reg = er.async_get(hass)
    groups: dict[str, dict[str, str]] = {}
    modes: dict[str, str] = {}
    for ent in reg.entities.values():
        if ent.platform != DEWARMTE_PLATFORM or ent.disabled_by:
            continue
        eid = ent.entity_id
        if eid.startswith("number."):
            for key, suf in CURVE_SUFFIXES.items():
                if eid.endswith(suf):
                    groups.setdefault(eid[len("number."):-len(suf)], {})[key] = eid
        elif eid.startswith("select.") and "_heat_curve" in eid:
            modes.setdefault(eid[len("select."):].split("_heat_curve")[0], eid)
    complete = {p: g for p, g in groups.items() if all(k in g for k in CURVE_REQUIRED)}
    if not complete:
        return {}
    prefix = sorted(complete)[0]
    if len(complete) > 1:
        _LOGGER.warning("Meerdere DeWarmte-stooklijnen gevonden %s, gebruikt: %s",
                        sorted(complete), prefix)
    found = dict(complete[prefix])
    if prefix in modes:
        found[CONF_CURVE_MODE] = modes[prefix]
    return {k: v for k, v in found.items() if k in CURVE_KEYS}


def resolve_curve(hass: HomeAssistant, opts: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Ingestelde waarde wint; lege velden worden automatisch aangevuld."""
    auto = discover_curve(hass)
    mapping, source = {}, {}
    for k in CURVE_KEYS:
        if opts.get(k):
            mapping[k], source[k] = opts[k], "ingesteld"
        elif auto.get(k):
            mapping[k], source[k] = auto[k], "automatisch"
    return mapping, source
