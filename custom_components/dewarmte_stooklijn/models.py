"""Pompmodellen van DeWarmte en hun minimale modulatie (pure Python, testbaar zonder HA).

Pomp MP: 2350 W (praktijkwaarde; de brochure noemt een bereik vanaf 1,9 kW).
Pomp AO: 1400 W (datasheet: moduleerbereik 1,4 - 8,3 kW).
"""
from __future__ import annotations

from collections.abc import Iterable

MIN_MODULATION = {"MP": 2350.0, "AO": 1400.0}
MODEL_OPTIONS = ("auto", "MP", "AO", "anders")


def detect(entity_ids: Iterable[str]) -> str | None:
    """Herken het model uit entity_id's van de DeWarmte-integratie, bijv.
    number.verwarming_dewarmte_mp_m_1104_heat_curve_s1_outside_temperature -> 'MP'."""
    for eid in entity_ids or ():
        tokens = str(eid).split(".", 1)[-1].split("_")
        if "dewarmte" in tokens:
            i = tokens.index("dewarmte")
            if i + 1 < len(tokens) and tokens[i + 1].upper() in MIN_MODULATION:
                return tokens[i + 1].upper()
        for tok in tokens:
            if tok.upper() in MIN_MODULATION:
                return tok.upper()
    return None


def resolve(option: str | None, entity_ids: Iterable[str]) -> str | None:
    """Ingesteld model, of automatisch herkend bij 'auto'. 'anders' -> geen model."""
    if option in MIN_MODULATION:
        return option
    if option == "anders":
        return None
    return detect(entity_ids)
