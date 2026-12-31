"""Eén eenduidige adviestekst voor dashboard, sensor en logboek (pure Python)."""
from __future__ import annotations


def _num(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def _out(v: float) -> str:
    return f"{v:.0f}".replace("-0", "0") if abs(v) < 0.5 else f"{v:.0f}"


def setting_text(res: dict | None) -> str | None:
    """'Stel in de DeWarmte-app in: S1 -10 °C → 39,5 °C · S2 13 °C → 29,0 °C', of None."""
    rec = (res or {}).get("recommended_curve") or {}
    try:
        (o1, a1), (o2, a2) = rec["s1"], rec["s2"]
        o1, a1, o2, a2 = float(o1), float(a1), float(o2), float(a2)
    except (KeyError, TypeError, ValueError):
        return None
    return (f"Stel in de DeWarmte-app in: S1 {_out(o1)} °C → {_num(a1)} °C"
            f" · S2 {_out(o2)} °C → {_num(a2)} °C")


def log_text(res: dict | None) -> str:
    return setting_text(res) or "nog geen advies"
