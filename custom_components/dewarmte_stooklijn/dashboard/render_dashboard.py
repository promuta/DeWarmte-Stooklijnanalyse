#!/usr/bin/env python3
"""Maakt het read-only dashboard met de juiste entity_id's van deze integratie.

Zoekt de entiteiten op in het entiteitenregister (op unique_id), zodat het ook werkt als
Home Assistant andere entity_id's heeft gekozen of je ze hebt hernoemd.

Gebruik (op de Home Assistant-host, bijv. via de SSH-add-on):
  python3 /homeassistant/custom_components/dewarmte_stooklijn/dashboard/render_dashboard.py
Opties:
  --config  pad naar de HA-configmap (standaard: /homeassistant of /config)
  --output  doelbestand (standaard: <config>/dashboards/dewarmte_stooklijn.yaml)
  --prefix  entity-prefix zonder register (standaard: dewarmte_stooklijnanalyse)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

PLATFORM = "dewarmte_stooklijn"
HERE = Path(__file__).resolve().parent

# key -> (domein, entiteitsnaam) ; moet overeenkomen met sensor.py / binary_sensor.py / image.py / button.py
ENTITIES = {
    "advice_design": ("sensor", "Advieslijn bij ontwerptemp"),
    "advice_foot": ("sensor", "Advieslijn bij voetpunt"),
    "setting": ("sensor", "Stooklijnadvies"),
    "export": ("button", "Exporteer data"),
    "current_design": ("sensor", "Huidige aanvoer bij ontwerptemp"),
    "current_foot": ("sensor", "Huidige aanvoer bij voetpunt"),
    "measured_design": ("sensor", "Gemeten aanvoer bij ontwerptemp"),
    "measured_foot": ("sensor", "Gemeten aanvoer bij voetpunt"),
    "room_target": ("sensor", "Gewenste kamertemperatuur (berekening)"),
    "room_measured": ("sensor", "Gemeten kamertemperatuur (mediaan)"),
    "balance_point": ("sensor", "Stookgrens"),
    "supply_floor": ("sensor", "Ondergrens aanvoer anti-pendel"),
    "cycling_above": ("sensor", "Pendelen onvermijdelijk boven"),
    "delta_design": ("sensor", "Verschil advies-huidig ontwerptemp"),
    "delta_foot": ("sensor", "Verschil advies-huidig voetpunt"),
    "heat_loss": ("sensor", "Warmteverlies"),
    "design_demand": ("sensor", "Warmtevraag bij ontwerptemp"),
    "min_modulation": ("sensor", "Minimale modulatie"),
    "min_modulation_measured": ("sensor", "Minimale modulatie gemeten"),
    "pendel_ratio": ("sensor", "Pendelaandeel"),
    "emitter_power": ("sensor", "Afgiftevermogen bij dT30"),
    "cop": ("sensor", "Gemeten COP"),
    "r2": ("sensor", "Fitkwaliteit warmteverlies (R²)"),
    "status": ("sensor", "Analysestatus"),
    "outdoor_now": ("sensor", "Buitentemperatuur"),
    "room_now": ("sensor", "Binnentemperatuur"),
    "supply_now": ("sensor", "Aanvoertemperatuur"),
    "return_now": ("sensor", "Retourtemperatuur"),
    "delta_t_now": ("sensor", "Delta-T aanvoer-retour"),
    "heat_power_now": ("sensor", "Geleverd warmtevermogen"),
    "elec_power_now": ("sensor", "Opgenomen elektrisch vermogen"),
    "cop_now": ("sensor", "COP actueel"),
    "curve_target_now": ("sensor", "Stooklijn-aanvoer nu"),
    "advice_target_now": ("sensor", "Advies-aanvoer nu"),
    "supply_vs_curve_now": ("sensor", "Aanvoer t.o.v. stooklijn"),
    "room_vs_target_now": ("sensor", "Binnen t.o.v. gewenst"),
    "heat_demand_now": ("sensor", "Geschatte warmtevraag nu"),
    "need_target_now": ("sensor", "Benodigde aanvoer nu"),
    "runs_per_day": ("sensor", "Aan-perioden per dag"),
    "run_length": ("sensor", "Gemiddelde lengte aan-periode"),
    "heat_power_24h": ("sensor", "Gemiddeld geleverd vermogen 24 uur"),
    "heat_demand_24h": ("sensor", "Warmtevraag huis 24 uur"),
    "running": ("binary_sensor", "Warmtepomp draait"),
    "chart": ("image", "Stooklijngrafiek"),
    "recalc": ("button", "Herbereken"),
    "reset_learning": ("button", "Reset leerdata"),
}
# Historiegrafieken gebruiken de bronsensoren (DeWarmte/Tado): die hebben historie van vóór
# de installatie van deze integratie. placeholder -> (optiesleutel, live-sensor als terugval)
SOURCE_KEYS = {
    "src_outdoor": ("outdoor_sensor", "outdoor_now"),
    "src_room": ("room_sensor", "room_now"),
    "src_supply": ("supply_sensor", "supply_now"),
    "src_return": ("return_sensor", "return_now"),
    "src_heat_power": ("heat_power_sensor", "heat_power_now"),
    "src_elec_power": ("elec_power_sensor", "elec_power_now"),
}
READ_ONLY_FORBIDDEN = ("climate.", "number.", "select.", "switch.", "input_number.",
                       "input_select.", "input_boolean.", "water_heater.", "time.", "light.")


def slugify(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def from_registry(config_dir: Path) -> dict[str, str]:
    reg = config_dir / ".storage" / "core.entity_registry"
    if not reg.is_file():
        return {}
    data = json.loads(reg.read_text(encoding="utf-8"))
    found = {}
    for e in data.get("data", {}).get("entities", []):
        if e.get("platform") != PLATFORM:
            continue
        uid = str(e.get("unique_id", ""))
        if "_" in uid:
            found[uid.split("_", 1)[1]] = e["entity_id"]
    return found


def render(template: str, mapping: dict[str, str]) -> str:
    def sub(m):
        key = m.group(1)
        if key not in mapping:
            raise KeyError(f"Onbekende placeholder: {key}")
        return mapping[key]
    out = re.sub(r"@@([a-z0-9_]+)@@", sub, template)
    for bad in READ_ONLY_FORBIDDEN:
        if re.search(rf"(?<![\w.]){re.escape(bad)}[a-z0-9_]", out):
            raise ValueError(f"Dashboard bevat een bedienbare entiteit ({bad}); afgebroken")
    return out


def build_mapping(registry: dict[str, str], prefix: str) -> tuple[dict[str, str], list[str]]:
    mapping, fallback = {}, []
    for key, (domain, name) in ENTITIES.items():
        if key in registry:
            mapping[key] = registry[key]
        else:
            mapping[key] = f"{domain}.{prefix}_{slugify(name)}"
            fallback.append(key)
    for src_key, (_opt, live_key) in SOURCE_KEYS.items():
        mapping[src_key] = mapping[live_key]
    return mapping, fallback


def add_sources(mapping: dict[str, str], opts: dict) -> list[str]:
    """Vervang de grafiek-placeholders door de ingestelde bronsensoren (alleen sensor.*)."""
    used = []
    for src_key, (opt_key, _live) in SOURCE_KEYS.items():
        eid = opts.get(opt_key)
        if isinstance(eid, str) and re.fullmatch(r"sensor\.[a-z0-9_]+", eid):
            mapping[src_key] = eid
            used.append(src_key)
    return used


def options_from_config_entries(config_dir: Path) -> dict:
    """Sensoren en opties van deze integratie uit .storage/core.config_entries (voor de CLI)."""
    path = config_dir / ".storage" / "core.config_entries"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    for e in data.get("data", {}).get("entries", []):
        if e.get("domain") == PLATFORM:
            return {**(e.get("data") or {}), **(e.get("options") or {})}
    return {}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--prefix", default="dewarmte_stooklijnanalyse")
    a = p.parse_args(argv)
    cfg = a.config or next((d for d in (Path("/homeassistant"), Path("/config"))
                            if (d / "configuration.yaml").exists()), Path("."))
    out = a.output or cfg / "dashboards" / "dewarmte_stooklijn.yaml"
    registry = from_registry(cfg)
    mapping, fallback = build_mapping(registry, a.prefix)
    sources = add_sources(mapping, options_from_config_entries(cfg))
    text = render((HERE / "template.yaml").read_text(encoding="utf-8"), mapping)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Dashboard geschreven: {out}")
    print(f"Entiteiten uit register: {len(ENTITIES) - len(fallback)}/{len(ENTITIES)}")
    print(f"Grafieken met bronsensoren: {len(sources)}/{len(SOURCE_KEYS)}")
    if fallback:
        print("Niet in register gevonden (standaardnaam gebruikt): " + ", ".join(fallback))
        print("Is de integratie al ingesteld en Home Assistant herstart?")
    return 0


if __name__ == "__main__":
    sys.exit(main())
