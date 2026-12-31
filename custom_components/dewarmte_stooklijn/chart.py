"""Stooklijngrafiek als SVG (pure Python, geen afhankelijkheden).

Alle dagpunten van de grafiekperiode, gekleurd per maand; gevuld = in de berekening,
open = niet in de berekening (buiten analyseperiode of warmer dan max. daggemiddelde).
Alle continue uren als grijze puntjes.
"""
from __future__ import annotations

import math
from xml.sax.saxutils import escape

W, H = 900, 540
ML, MR, MB = 56, 24, 48
C_CUR, C_ADV, C_NEED, C_RUN, C_FLOOR = "#f59e0b", "#16a34a", "#3b82f6", "#9ca3af", "#dc2626"
MONTHS = {
    9: ("sep", "#84cc16"), 10: ("okt", "#14b8a6"), 11: ("nov", "#0ea5e9"),
    12: ("dec", "#2563eb"), 1: ("jan", "#4f46e5"), 2: ("feb", "#7c3aed"),
    3: ("mrt", "#c026d3"), 4: ("apr", "#e11d48"), 5: ("mei", "#ea580c"),
    6: ("jun", "#ca8a04"), 7: ("jul", "#a16207"), 8: ("aug", "#65a30d"),
}
SEASON_ORDER = [9, 10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8]


def _fmt(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def _month(datum: str) -> int:
    try:
        return int(datum[5:7])
    except (TypeError, ValueError):
        return 12


def render_svg(res: dict, design: float, foot: float) -> str:
    days = [d for d in res.get("day_points") or [] if d.get("benodigd") is not None]
    runs = res.get("run_points") or []
    curve = [p for p in res.get("curve") or [] if p.get("aanvoer") is not None]
    cur = (res.get("current_supply_design"), res.get("current_supply_foot"))
    adv = (res.get("advice_supply_design"), res.get("advice_supply_foot"))
    floor = res.get("supply_floor")

    items = [("line", C_CUR, "Huidige stooklijn (DeWarmte)"), ("line", C_ADV, "Advies S1/S2"),
             ("dash", C_NEED, "Benodigd + marge"), ("dash", C_FLOOR, "Ondergrens anti-pendel"),
             ("dot", C_RUN, "Aanvoer continue uren"),
             ("fill", "#6b7280", "Dag in berekening"), ("ring", "#6b7280", "Dag niet in berekening")]
    present = {_month(d.get("datum")) for d in days}
    items += [("fill", MONTHS[m][1], MONTHS[m][0]) for m in SEASON_ORDER if m in present]
    rows, lx, row = [], ML, 0
    for it in items:
        w = 22 + 7 * len(it[2]) + 16
        if lx + w > W - MR:
            lx, row = ML, row + 1
        rows.append((lx, row, it))
        lx += w
    MT = 30 + 18 * (row + 1)

    xs = [design, foot] + [d["buiten"] for d in days] + [r["buiten"] for r in runs]
    ys = ([d["benodigd"] for d in days] + [r["aanvoer"] for r in runs]
          + [p["aanvoer"] for p in curve] + [v for v in cur + adv if v is not None]
          + ([floor] if floor else []))
    x0 = max(-25.0, math.floor(min(xs) - 1))
    x1 = min(30.0, math.ceil(max(xs) + 1))
    y0 = 5 * math.floor((min(ys) - 2) / 5) if ys else 15
    y1 = 5 * math.ceil((max(ys) + 2) / 5) if ys else 55
    if y1 - y0 < 15:
        y1 = y0 + 15

    pw, ph = W - ML - MR, H - MT - MB
    X = lambda v: ML + (v - x0) / (x1 - x0) * pw
    Y = lambda v: MT + (y1 - v) / (y1 - y0) * ph
    o: list[str] = []
    a = o.append

    a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
      f'font-family="Roboto,Segoe UI,Arial,sans-serif" font-size="12">')
    a("<style>.t{fill:#374151}.g{stroke:#e5e7eb}.ax{stroke:#9ca3af}"
      "@media (prefers-color-scheme:dark){.t{fill:#d1d5db}.g{stroke:#374151}"
      ".ax{stroke:#6b7280}}</style>")

    for gx in range(int(math.ceil(x0 / 5) * 5), int(x1) + 1, 5):
        a(f'<line class="g" x1="{X(gx):.1f}" y1="{MT}" x2="{X(gx):.1f}" y2="{MT + ph}"/>')
        a(f'<text class="t" x="{X(gx):.1f}" y="{MT + ph + 16}" text-anchor="middle">{gx}</text>')
    for gy in range(int(y0), int(y1) + 1, 5):
        a(f'<line class="g" x1="{ML}" y1="{Y(gy):.1f}" x2="{ML + pw}" y2="{Y(gy):.1f}"/>')
        a(f'<text class="t" x="{ML - 6}" y="{Y(gy) + 4:.1f}" text-anchor="end">{gy}</text>')
    a(f'<rect class="ax" x="{ML}" y="{MT}" width="{pw}" height="{ph}" fill="none"/>')
    a(f'<text class="t" x="{ML + pw / 2}" y="{H - 10}" text-anchor="middle">'
      f'Buitentemperatuur (°C)</text>')
    a(f'<text class="t" transform="translate(14 {MT + ph / 2}) rotate(-90)" '
      f'text-anchor="middle">Aanvoertemperatuur (°C)</text>')
    period = (f'{res.get("chart_from") or "-"} t/m nu: {len(days)} dagen, '
              f'{res.get("chart_run_hours", len(runs))} continue uren')
    a(f'<text class="t" x="{W - MR}" y="{MT - 8}" text-anchor="end" font-size="11">'
      f'{escape(period)}</text>')
    a(f'<clipPath id="pa"><rect x="{ML}" y="{MT}" width="{pw}" height="{ph}"/></clipPath>')
    a('<g clip-path="url(#pa)">')

    if runs:
        d = "".join(f'M{X(r["buiten"]):.1f} {Y(r["aanvoer"]):.1f}h0' for r in runs)
        a(f'<path d="{d}" stroke="{C_RUN}" stroke-opacity="0.35" stroke-width="3.2" '
          f'stroke-linecap="round" fill="none"/>')
    if floor:
        a(f'<line x1="{ML}" y1="{Y(floor):.1f}" x2="{ML + pw}" y2="{Y(floor):.1f}" '
          f'stroke="{C_FLOOR}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    if len(curve) > 1:
        pts = " ".join(f"{X(p['buiten']):.1f},{Y(p['aanvoer']):.1f}" for p in curve)
        a(f'<polyline points="{pts}" fill="none" stroke="{C_NEED}" stroke-width="2" '
          f'stroke-dasharray="3 3"/>')

    def line(vals, color, width):
        if None in vals:
            return
        (vd, vf), slope = vals, (vals[1] - vals[0]) / (foot - design)
        at = lambda t: vd + slope * (t - design)
        a(f'<line x1="{X(x0):.1f}" y1="{Y(at(x0)):.1f}" x2="{X(x1):.1f}" y2="{Y(at(x1)):.1f}" '
          f'stroke="{color}" stroke-width="1" stroke-opacity="0.35"/>')
        a(f'<line x1="{X(design):.1f}" y1="{Y(vd):.1f}" x2="{X(foot):.1f}" y2="{Y(vf):.1f}" '
          f'stroke="{color}" stroke-width="{width}"/>')
        for t, v in ((design, vd), (foot, vf)):
            a(f'<circle cx="{X(t):.1f}" cy="{Y(v):.1f}" r="4.5" fill="{color}" stroke="#fff"/>')

    def piece(points, color, width, dy):
        """DeWarmte-lijn: schuin tussen S1 en S2, vlak daarbuiten. -> True als getekend."""
        try:
            (p1, v1), (p2, v2) = (points or {})["s1"], (points or {})["s2"]
            p1, v1, p2, v2 = float(p1), float(v1), float(p2), float(v2)
        except (KeyError, TypeError, ValueError):
            return False
        if p1 == p2:
            return False
        if p1 > p2:
            p1, v1, p2, v2 = p2, v2, p1, v1
        xs_ = [x0, max(x0, min(x1, p1)), max(x0, min(x1, p2)), x1]
        at = lambda t: v1 if t <= p1 else v2 if t >= p2 else v1 + (v2 - v1) * (t - p1) / (p2 - p1)
        pts_ = " ".join(f"{X(t):.1f},{Y(at(t)):.1f}" for t in xs_)
        a(f'<polyline points="{pts_}" fill="none" stroke="{color}" stroke-width="{width}"/>')
        for n_, t, v in (("S1", p1, v1), ("S2", p2, v2)):
            if x0 <= t <= x1:
                a(f'<circle cx="{X(t):.1f}" cy="{Y(v):.1f}" r="4.5" fill="{color}" stroke="#fff"/>')
                a(f'<text x="{X(t) + (8 if n_ == "S1" else -8):.1f}" y="{Y(v) + dy:.1f}" '
                  f'text-anchor="{"start" if n_ == "S1" else "end"}" fill="{color}" font-weight="bold">'
                  f'{n_} {_fmt(v)}</text>')
        return True

    cur_piece = piece(res.get("dewarmte_curve"), C_CUR, 3, -10)
    adv_piece = piece(res.get("recommended_curve"), C_ADV, 3, 18)
    if not cur_piece:
        line(cur, C_CUR, 3)
    if not adv_piece:
        line(adv, C_ADV, 3)
    for dp in sorted(days, key=lambda d: d.get("in_berekening", True)):
        col = MONTHS.get(_month(dp.get("datum")), ("", "#2563eb"))[1]
        inb = dp.get("in_berekening", True)
        fill, sw, stroke = (col, "1.2", "#fff") if inb else ("none", "2", col)
        a(f'<circle cx="{X(dp["buiten"]):.1f}" cy="{Y(dp["benodigd"]):.1f}" r="4.5" '
          f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"><title>{escape(str(dp.get("datum")))}: '
          f'{_fmt(dp["buiten"])} °C buiten, {dp["vermogen_w"]} W → {_fmt(dp["benodigd"])} °C nodig'
          f'</title></circle>')
    a("</g>")

    for vals, color, dy in [x for x, done in (((cur, C_CUR, -10), cur_piece),
                                               ((adv, C_ADV, 18), adv_piece)) if not done]:
        if None in vals:
            continue
        for t, v, anchor, dx in ((design, vals[0], "start", 8), (foot, vals[1], "end", -8)):
            a(f'<text x="{X(t) + dx:.1f}" y="{Y(v) + dy:.1f}" text-anchor="{anchor}" '
              f'fill="{color}" font-weight="bold">{_fmt(v)}</text>')

    for lx, row, (kind, color, label) in rows:
        ly = 18 + 18 * row
        if kind == "dot":
            a(f'<circle cx="{lx + 8}" cy="{ly - 4}" r="3" fill="{color}"/>')
        elif kind == "fill":
            a(f'<circle cx="{lx + 8}" cy="{ly - 4}" r="4.5" fill="{color}"/>')
        elif kind == "ring":
            a(f'<circle cx="{lx + 8}" cy="{ly - 4}" r="4" fill="none" stroke="{color}" stroke-width="2"/>')
        else:
            dash = ' stroke-dasharray="5 3"' if kind == "dash" else ""
            a(f'<line x1="{lx}" y1="{ly - 4}" x2="{lx + 16}" y2="{ly - 4}" stroke="{color}" '
              f'stroke-width="3"{dash}/>')
        a(f'<text class="t" x="{lx + 22}" y="{ly}">{escape(label)}</text>')

    if not days and not curve:
        a(f'<text class="t" x="{ML + pw / 2}" y="{MT + ph / 2}" text-anchor="middle" '
          f'font-size="16">Nog onvoldoende data voor een advies</text>')
    a("</svg>")
    return "".join(o)
