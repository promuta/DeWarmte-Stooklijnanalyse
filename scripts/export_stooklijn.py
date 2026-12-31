#!/usr/bin/env python3
"""Exporteer meetdata voor DeWarmte Stooklijnanalyse naar één JSON-bestand (alleen lezen).

Wat erin komt:
- de ingestelde bronsensoren en opties van de integratie (geen wachtwoorden of tokens);
- uurstatistieken (gemiddelde/min/max/som) van die bronsensoren uit de recorder;
- 5-minutenstatistieken van de laatste ~10 dagen (voor aan/uit-gedrag en modulatie);
- de laatste stand van de DeWarmte-stooklijn (S1/S2) en van de analysesensoren.

Gebruik op de Home Assistant-host (SSH-add-on):
    python3 export_stooklijn.py                 # alle beschikbare uren, max. 365 dagen
    python3 export_stooklijn.py --days 120      # alleen de laatste 120 dagen
Uitvoer: /homeassistant/stooklijn_export.json (of /config/...)

Werkt met de standaard SQLite-database (home-assistant_v2.db). De database wordt alleen-lezen
geopend; Home Assistant hoeft niet gestopt te worden.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DOMAIN = "dewarmte_stooklijn"
ROLES = {
    "outdoor_sensor": "outdoor", "room_sensor": "room", "supply_sensor": "supply",
    "return_sensor": "return", "target_sensor": "target",
    "heat_power_sensor": "heat_power", "heat_energy_sensor": "heat_energy",
    "elec_power_sensor": "elec_power", "elec_energy_sensor": "elec_energy",
}
CURVE_KEYS = ("curve_s1_outside", "curve_s1_supply", "curve_s2_outside", "curve_s2_supply",
              "curve_fixed", "curve_mode")
CURVE_SUFFIXES = ("_heat_curve_s1_outside_temperature", "_heat_curve_s1_target_temperature",
                  "_heat_curve_s2_outside_temperature", "_heat_curve_s2_target_temperature",
                  "_heat_curve_fixed_temperature")


def config_dir() -> Path:
    for d in (Path("/homeassistant"), Path("/config")):
        if (d / "configuration.yaml").exists():
            return d
    sys.exit("Configmap niet gevonden (/homeassistant of /config).")


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def r3(v):
    return None if v is None else round(float(v), 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    cfg = config_dir()
    out = a.output or cfg / "stooklijn_export.json"

    # ---- opties en sensoren van de integratie ----
    entries = load_json(cfg / ".storage" / "core.config_entries").get("data", {}).get("entries", [])
    entry = next((e for e in entries if e.get("domain") == DOMAIN), None)
    if entry is None:
        sys.exit("Integratie DeWarmte Stooklijnanalyse niet gevonden in de config entries.")
    opts = {**(entry.get("data") or {}), **(entry.get("options") or {})}
    sources = {role: opts[k] for k, role in ROLES.items() if isinstance(opts.get(k), str) and opts[k]}
    print("Bronsensoren:", ", ".join(f"{r}={e}" for r, e in sources.items()) or "geen")

    # ---- entiteiten: analyse-integratie en DeWarmte-stooklijn ----
    reg = load_json(cfg / ".storage" / "core.entity_registry").get("data", {}).get("entities", [])
    own = sorted(e["entity_id"] for e in reg if e.get("platform") == DOMAIN)
    curve = sorted(e["entity_id"] for e in reg if e.get("platform") == "dewarmte"
                   and (e["entity_id"].endswith(CURVE_SUFFIXES) or "_heat_curve" in e["entity_id"]))
    curve += [opts[k] for k in CURVE_KEYS if isinstance(opts.get(k), str) and opts[k]]
    curve = sorted(set(curve))

    # ---- database ----
    db = cfg / "home-assistant_v2.db"
    if not db.is_file():
        sys.exit(f"{db} niet gevonden.")
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    since = time.time() - a.days * 86400

    meta = {row["statistic_id"]: (row["id"], row["unit_of_measurement"])
            for row in con.execute("SELECT id, statistic_id, unit_of_measurement FROM statistics_meta")}

    def stats(table: str, since_ts: float) -> dict:
        res = {}
        for role, eid in sources.items():
            if eid not in meta:
                print(f"  let op: geen statistieken voor {eid} ({role})")
                continue
            mid, unit = meta[eid]
            rows = con.execute(
                f"SELECT start_ts, mean, min, max, sum FROM {table} "
                "WHERE metadata_id = ? AND start_ts >= ? ORDER BY start_ts", (mid, since_ts)).fetchall()
            res[role] = {"entity_id": eid, "unit": unit,
                         "rows": [[int(r["start_ts"]), r3(r["mean"]), r3(r["min"]), r3(r["max"]),
                                   r3(r["sum"])] for r in rows]}
            print(f"  {table:22s} {role:12s} {len(rows):6d} rijen")
        return res

    hourly = stats("statistics", since)
    short = stats("statistics_short_term", time.time() - 11 * 86400)

    def latest(entity_ids: list[str]) -> dict:
        res = {}
        for eid in entity_ids:
            row = con.execute(
                "SELECT s.state, s.last_updated_ts, a.shared_attrs FROM states s "
                "JOIN states_meta m ON s.metadata_id = m.metadata_id "
                "LEFT JOIN state_attributes a ON s.attributes_id = a.attributes_id "
                "WHERE m.entity_id = ? ORDER BY s.last_updated_ts DESC LIMIT 1", (eid,)).fetchone()
            if row:
                try:
                    attrs = json.loads(row["shared_attrs"]) if row["shared_attrs"] else {}
                except ValueError:
                    attrs = {}
                res[eid] = {"state": row["state"], "updated": row["last_updated_ts"], "attributes": attrs}
        return res

    export = {
        "format": "stooklijn_export/1",
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timezone_note": "start_ts is Unix-tijd (UTC); rijen: [start_ts, mean, min, max, sum]",
        "integration_version": load_json(cfg / "custom_components" / DOMAIN / "manifest.json").get("version"),
        "options": opts,
        "sources": sources,
        "hourly": hourly,
        "short_term_5min": short,
        "curve_states": latest(curve),
        "analysis_states": latest(own),
    }
    con.close()
    out.write_text(json.dumps(export, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\nGeschreven: {out} ({out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
