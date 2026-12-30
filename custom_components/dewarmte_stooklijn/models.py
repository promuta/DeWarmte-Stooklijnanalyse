"""Pompmodellen van DeWarmte en hun minimale modulatie (pure Python, testbaar zonder HA).

Pomp MP: 2350 W (praktijkwaarde; de brochure noemt een bereik vanaf 1,9 kW).
Pomp AO: 1400 W (datasheet: moduleerbereik 1,4 - 8,3 kW).
"""
from __future__ import annotations

from collections.abc import Iterable

MIN_MODULATION = {"mp": 2350.0, "ao": 1400.0}  # sleutels klein: ook optiewaarden in de UI
MODEL_OPTIONS = ("auto", "mp", "ao", "anders")
MODEL_LABEL = {"mp": "MP", "ao": "AO"}


def detect(entity_ids: Iterable[str]) -> str | None:
    """Herken het model uit entity_id's van de DeWarmte-integratie, bijv.
    number.verwarming_dewarmte_mp_m_1104_heat_curve_s1_outside_temperature -> 'mp'."""
    for eid in entity_ids or ():
        tokens = str(eid).split(".", 1)[-1].split("_")
        if "dewarmte" in tokens:
            i = tokens.index("dewarmte")
            if i + 1 < len(tokens) and tokens[i + 1].lower() in MIN_MODULATION:
                return tokens[i + 1].lower()
        for tok in tokens:
            if tok.lower() in MIN_MODULATION:
                return tok.lower()
    return None


def resolve(option: str | None, entity_ids: Iterable[str]) -> str | None:
    """Ingesteld model, of automatisch herkend bij 'auto'. 'anders' -> geen model.
    Oude opgeslagen waarden 'MP'/'AO' (0.6.x-0.7.1) worden kleine letters."""
    option = option.lower() if isinstance(option, str) else option
    if option in MIN_MODULATION:
        return option
    if option == "anders":
        return None
    return detect(entity_ids)
