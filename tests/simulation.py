"""Gesimuleerd stookseizoen (1 sep - 31 mei) voor tests en voorbeeldgrafieken."""
import datetime as dt
import math
import random

from analysis import HourSample

H, G, TIN, K, N, C, PMIN = 160.0, 650.0, 20.0, 170.0, 1.3, 1.0 / 1000, 2350.0


def season(seed: int = 3) -> list[HourSample]:
    random.seed(seed)
    out = []
    d0 = dt.date(2026, 9, 1)
    for i in range(273):
        day = d0 + dt.timedelta(days=i)
        doy = (day - dt.date(2027, 1, 20)).days
        base = 3 + 11 * (1 - math.cos(2 * math.pi * doy / 365)) / 2 + random.gauss(0, 3.5) - 1
        for h in range(24):
            to = base + 3 * math.sin((h - 9) / 24 * 2 * math.pi) + random.gauss(0, .5)
            room = TIN + random.gauss(0, .3)
            p = max(H * (room - to) - G, 0) * random.uniform(.85, 1.15)
            if p >= PMIN:
                sup = room + (p / K) ** (1 / N) + C * p / 2
                ret = sup - C * p
                pm, em, eM = p * .9, p / 4.5 * .9, p / 4.5 * 1.1
            else:
                sup = room + 3 + random.random()
                ret = sup - 0.2
                pm, em, eM = 0, 0, (PMIN / 4 if p > 0 else 0)
            out.append(HourSample(day=day.isoformat(), t_out=to, t_room=room, supply=sup, ret=ret,
                                  p_heat=p, p_heat_min=pm, p_elec=max(p / 4.5, 1),
                                  p_elec_min=em, p_elec_max=eM))
    return out
