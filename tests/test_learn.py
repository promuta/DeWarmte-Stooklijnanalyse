"""v0.7.0: lerende verfijning (gemeten ondergrens, gefitte exponent, betrouwbaarheid)."""
import learn
from analysis import Config, analyse
from simulation import season

S = season()
ANA = S[-60 * 24:]


def _obs(sup_pendel, sup_stable, n_pendel=8, n_stable=40, t_out=8.0):
    o, ts = [], 0
    for _ in range(n_pendel):
        o.append((ts, t_out, 20.0, sup_pendel, 4, 0.4)); ts += 3600
    for _ in range(n_stable):
        o.append((ts, t_out, 20.1, sup_stable, 0, 1.0)); ts += 3600
    return o


def test_hourly_obs_counts_starts():
    rows = []
    for i in range(24):                       # 2 uur, aan/uit om de 10 min
        rows.append((i * 300, 8.0, 20.0, 28.0, 600.0 if (i // 2) % 2 == 0 else 10.0))
    obs = learn.hourly_obs(rows)
    assert len(obs) == 2 and all(o[4] >= 2 for o in obs) and obs[0][3] == 28.0


def test_measured_floor_from_pendel_hours():
    r = analyse(ANA, Config(min_modulation=2350, advice_mode="weinig_starts"), S)
    r = learn.refine(r, Config(advice_mode="weinig_starts"), ANA, _obs(27.0, 31.0))
    assert abs(r["supply_floor"] - 27.5) < 0.05 and r["floor_source"].startswith("gemeten")


def test_no_pendel_caps_model_floor():
    r = analyse(ANA, Config(min_modulation=9000, advice_mode="weinig_starts"), S)  # absurd model
    r = learn.refine(r, Config(advice_mode="weinig_starts"), ANA, _obs(0, 26.0, n_pendel=0))
    assert r["supply_floor"] <= 26.0 + 0.05


def test_without_observations_model_is_used():
    r = analyse(ANA, Config(min_modulation=2350), S)
    r = learn.refine(r, Config(), ANA, [])
    assert r["floor_source"].startswith("model") and r["s1_extrapolated"]
    assert any("doorgetrokken" in m for m in r["messages"])


def test_exponent_fit_recovers_simulation():
    n, k, src = learn.fit_exponent(S, 300, 1.3)          # heel seizoen: genoeg spreiding in ΔT
    assert src.startswith("gefit") and abs(n - 1.3) < 0.05 and abs(k - 170) < 5


def test_exponent_fallback_with_little_spread():
    n, k, src = learn.fit_exponent(ANA, 300, 1.1)        # voorjaar: ΔT varieert te weinig
    assert src == "afgiftesysteem" and n == 1.1


def test_line_never_below_curve():
    r = analyse(ANA, Config(min_modulation=2350, advice_mode="weinig_starts"), S)
    r = learn.refine(r, Config(advice_mode="weinig_starts"), ANA, _obs(27.0, 31.0))
    d, f = r["advice_supply_design"], r["advice_supply_foot"]
    for p in r["curve"]:
        if p["aanvoer"] is not None:
            assert d + (f - d) * (p["buiten"] + 10) / 25 >= p["aanvoer"] - 0.1


def test_exponent_bounded_by_emitter_type():
    n, _, src = learn.fit_exponent(S, 300, 1.1)          # vloer gekozen, data zegt 1,3
    assert n == 1.25 and "begrensd" in src
    n, _, src = learn.fit_exponent(S, 300, 1.2)          # gemengd: 1,3 valt binnen 1,05..1,35
    assert abs(n - 1.3) < 0.05 and "begrensd" not in src
