"""Managed Lovelace dashboard installer for DeWarmte Stooklijnanalyse.

Uses Lovelace's dashboard collection and LovelaceStorage, not direct .storage writes.
Only creates a dashboard when the path is free; only updates a dashboard tagged
as managed by this integration. Leaves user dashboards untouched.
"""
from __future__ import annotations

import logging
from pathlib import Path

from homeassistant import setup
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

_LOGGER = logging.getLogger(__name__)
URL_PATH = "dewarmte-stooklijn"
TITLE = "Stooklijnanalyse"
STORE_KEY = "dewarmte_stooklijn_dashboard_owner"


def _entity_map(hass, entry):
    """Resolve by config-entry unique_id, not localized display name."""
    from .dashboard.render_dashboard import ENTITIES, build_mapping

    reg = er.async_get(hass)
    found = {}
    for key, (domain, _) in ENTITIES.items():
        uid = f"{entry.entry_id}_{key}"
        eid = reg.async_get_entity_id(domain, "dewarmte_stooklijn", uid)
        if eid:
            found[key] = eid
    mapping, missing = build_mapping(found, "dewarmte_stooklijnanalyse")
    return mapping, missing


def _render(hass, entry, template):
    from .dashboard.render_dashboard import render
    import yaml

    mapping, missing = _entity_map(hass, entry)
    if missing:
        _LOGGER.warning("Stooklijn-dashboard: ontbrekende entiteiten: %s; standaardnamen gebruikt", missing)
    text = render(template, mapping)
    config = yaml.safe_load(text)
    if not isinstance(config, dict) or not isinstance(config.get("views"), list):
        raise ValueError("Ongeldig dashboardtemplate")
    config["title"] = TITLE
    return config


async def async_install_dashboard(hass, entry):
    """Create once and refresh only our managed dashboard. Never block integration setup."""
    try:
        if not await setup.async_setup_component(hass, "lovelace", {}):
            _LOGGER.warning("Lovelace is niet beschikbaar; dashboard niet geïnstalleerd")
            return
        manager = hass.data.get("lovelace")
        dashboards = getattr(manager, "dashboards", None)
        if dashboards is None:
            _LOGGER.warning("Lovelace-dashboardcollectie ontbreekt")
            return
        if not dashboards.loaded:
            await dashboards.async_load()
        existing = next((d for d in dashboards.async_items() if d.get("url_path") == URL_PATH), None)
        template_path = Path(__file__).parent / "dashboard" / "template.yaml"
        template = await hass.async_add_executor_job(template_path.read_text, "utf-8")
        config = _render(hass, entry, template)
        owner_store = Store(hass, 1, STORE_KEY)
        owner = await owner_store.async_load() or {}
        created_now = existing is None
        if created_now:
            created = await dashboards.async_create_item({
                "url_path": URL_PATH, "mode": "storage", "title": TITLE,
                "icon": "mdi:heat-pump", "show_in_sidebar": True,
                "require_admin": False,
            })
            existing = created
            await owner_store.async_save({"dashboard_id": created["id"], "entry_id": entry.entry_id})
            _LOGGER.info("Stooklijn-dashboard aangemaakt op /%s", URL_PATH)
        elif existing.get("mode") != "storage":
            _LOGGER.warning("Dashboardpad /%s is al in gebruik (geen storage-dashboard); niets gewijzigd", URL_PATH)
            return
        dashboard_id = existing["id"]
        if not (owner.get("dashboard_id") == dashboard_id and owner.get("entry_id") == entry.entry_id) and owner:
            _LOGGER.warning("Dashboard /%s heeft andere eigenaar; niets gewijzigd", URL_PATH)
            return

        storage = LovelaceStorage(hass, {"id": dashboard_id, "url_path": URL_PATH})
        old = await storage.async_load(False)
        if not created_now and not owner:
            _LOGGER.warning("Bestaand dashboard /%s is niet geregistreerd als beheerd; niets overschreven", URL_PATH)
            return
        if old != config:
            await storage.async_save(config)
            _LOGGER.info("Stooklijn-dashboard bijgewerkt")
    except Exception:
        _LOGGER.exception("Dashboardinstallatie mislukt; stooklijnanalyse blijft werken")
