"""Simulatie Pomp AO-situatie: radiatoren + vloerverwarming, stooklijn 40/30 met minimaal 30 °C,
thermostaat schakelt de pomp uit (hysterese), runs van uren. Geen echt pendelen."""
import datetime as dt
import math
import random

from analysis import HourSample

H, G = 150.0, 500.0
K, N, C = 200.0, 1.25, 1.0 / 1000
CAP = 12000.0
SET, BAND = 20.0, 0.5
S1, S2 = (-10, 40.0), (15, 30.0)
PMAX, COP = 8300.0, 4.5


def curve(t):
    return max(30.0, S1[1] + (S2[1] - S1[1]) * (t - S1[0]) / (S2[0] - S1[0]))


def _deliver(supply, room):
    p = 2000.0
    for _ in range(40):
        p = K * max(supply - C * p / 2 - room, 0.0) ** N
    return min(max(p, 0.0), PMAX)


def ao_season(days=75, seed=5):
    random.seed(seed)
    out, room, on = [], SET, False
    d0 = dt.date(2026, 10, 15)
    for i in range(days):
        day = d0 + dt.timedelta(days=i)
        base = 10 - 9 * i / days + random.gauss(0, 2.5)
        for h in range(24):
            to = base + 3 * math.sin((h - 9) / 24 * 2 * math.pi)
            ps, rooms, sups, rets = [], [], [], []
            for _ in range(6):
                if room < SET:
                    on = True
                elif room > SET + BAND:
                    on = False
                p = _deliver(curve(to), room) if on else 0.0
                room += (p - (H * (room - to) - G)) / CAP / 6
                sup = curve(to) if on else room + 2
                ps.append(p); rooms.append(room); sups.append(sup); rets.append(sup - C * p)
            pm = sum(ps) / 6
            out.append(HourSample(day=day.isoformat(), t_out=to, t_room=sum(rooms) / 6,
                                  supply=sum(sups) / 6, ret=sum(rets) / 6, p_heat=pm,
                                  p_heat_min=min(ps), p_elec=pm / COP, p_elec_min=min(ps) / COP,
                                  p_elec_max=max(ps) / COP))
    return out
