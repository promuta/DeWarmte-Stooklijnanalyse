"""Read-only dashboard 'Stooklijnanalyse', gegenereerd door de integratie (v0.5.3).

Bij elke start registreert de integratie een dashboard in YAML-modus op /dewarmte-stooklijn.
De inhoud wordt in het geheugen opgebouwd uit dashboard/template.yaml, met de echte entity_id's
uit het entiteitenregister. Gevolgen:
- niets wordt in .storage geschreven; bij een update van de integratie is het dashboard direct bijgewerkt;
- het dashboard is in de UI niet te bewerken (alleen-lezen);
- een bestaand dashboard op hetzelfde pad wordt nooit overschreven;
- bij het verwijderen/herladen van de integratie verdwijnt het dashboard netjes.
Een fout hier blokkeert de stooklijnanalyse nooit.
"""
from __future__ import annotations

import importlib.util
import logging
from pathlib import Path
from typing import Any

import yaml

from homeassistant.components import frontend
from homeassistant.components.lovelace.dashboard import LovelaceConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import json_bytes, json_fragment

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL_PATH = "dewarmte-stooklijn"
TITLE = "Stooklijnanalyse"
ICON = "mdi:heat-pump"
LOVELACE = "lovelace"
DASH_DIR = Path(__file__).parent / "dashboard"
READ_ONLY_MSG = ("Dit dashboard wordt beheerd door DeWarmte Stooklijnanalyse en is alleen-lezen. "
                 "Maak een kopie als je het wilt aanpassen.")


class GeneratedDashboard(LovelaceConfig):
    """Dashboard uit het geheugen, niet bewerkbaar."""

    dewarmte_stooklijn_managed = True

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        super().__init__(hass, URL_PATH, {"mode": "yaml", "title": TITLE})
        self._data = data
        self._json = json_fragment(json_bytes(data))

    @property
    def mode(self) -> str:
        return "yaml"

    async def async_get_info(self) -> dict[str, Any]:
        return {"mode": self.mode, "views": len(self._data.get("views", []))}

    async def async_load(self, force: bool) -> dict[str, Any]:
        return self._data

    async def async_json(self, force: bool):
        """Vereist door Home Assistant: dashboardconfiguratie als JSON-fragment."""
        return self._json

    async def async_save(self, config: dict[str, Any]) -> None:
        raise HomeAssistantError(READ_ONLY_MSG)

    async def async_delete(self) -> None:
        raise HomeAssistantError(READ_ONLY_MSG)


def _load_renderer_and_template():
    """Bestands-I/O: draait in een executor."""
    spec = importlib.util.spec_from_file_location(
        f"{DOMAIN}_render_dashboard", DASH_DIR / "render_dashboard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    template = (DASH_DIR / "template.yaml").read_text(encoding="utf-8")
    return module, template


def _dashboards(hass: HomeAssistant) -> dict | None:
    data = hass.data.get(LOVELACE)
    dashboards = getattr(data, "dashboards", None)
    if dashboards is None and isinstance(data, dict):
        dashboards = data.get("dashboards")
    return dashboards if isinstance(dashboards, dict) else None


@callback
def _remove(hass: HomeAssistant) -> None:
    dashboards = _dashboards(hass)
    if dashboards is not None and getattr(dashboards.get(URL_PATH), "dewarmte_stooklijn_managed", False):
        dashboards.pop(URL_PATH, None)
        frontend.async_remove_panel(hass, URL_PATH)
        _LOGGER.debug("Stooklijn-dashboard verwijderd")


async def async_install_dashboard(hass: HomeAssistant, entry: ConfigEntry) -> None:
    try:
        dashboards = _dashboards(hass)
        if dashboards is None:
            _LOGGER.warning("Lovelace is niet geladen; stooklijn-dashboard niet geregistreerd")
            return
        existing = dashboards.get(URL_PATH)
        ours = getattr(existing, "dewarmte_stooklijn_managed", False)
        if existing is not None and not ours:
            _LOGGER.warning("Er bestaat al een dashboard op /%s; niets gewijzigd", URL_PATH)
            return

        rd, template = await hass.async_add_executor_job(_load_renderer_and_template)
        reg = er.async_get(hass)
        found = {}
        for key, (domain, _name) in rd.ENTITIES.items():
            eid = reg.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
            if eid:
                found[key] = eid
        mapping, missing = rd.build_mapping(found, "dewarmte_stooklijnanalyse")
        sources = rd.add_sources(mapping, {**entry.data, **entry.options})
        if missing:
            _LOGGER.warning("Stooklijn-dashboard: niet in register gevonden: %s", ", ".join(missing))
        config = yaml.safe_load(rd.render(template, mapping))
        if not isinstance(config, dict) or not isinstance(config.get("views"), list):
            raise ValueError("Ongeldig dashboardtemplate")
        config["title"] = TITLE

        dashboards[URL_PATH] = GeneratedDashboard(hass, config)
        frontend.async_register_built_in_panel(
            hass, LOVELACE, frontend_url_path=URL_PATH, sidebar_title=TITLE,
            sidebar_icon=ICON, require_admin=False, config={"mode": "yaml"}, update=ours)
        entry.async_on_unload(lambda: _remove(hass))
        _LOGGER.info("Stooklijn-dashboard geregistreerd op /%s (%d entiteiten gekoppeld, "
                     "%d grafieken met bronhistorie)", URL_PATH, len(found), len(sources))
    except Exception:  # noqa: BLE001 - dashboard mag de analyse nooit blokkeren
        _LOGGER.exception("Dashboardinstallatie mislukt; stooklijnanalyse blijft werken")
