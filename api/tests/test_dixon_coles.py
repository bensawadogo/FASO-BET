"""Bloc 4 — correction de Dixon-Coles."""
import math
import random

import pytest

from api.lib.dixon_coles import (
    DEFAULT_XI,
    clamp_rho,
    configured_rho,
    estimate_rho,
    rho_bounds,
    tau,
    time_decay_weight,
)
from api.lib.poisson import (
    compute_over_under,
    compute_top_scores,
    poisson_pmf,
    prob_1x2,
    prob_btts,
    prob_over_25,
    score_prob,
)

LH, LA = 1.45, 1.10


def test_tau_only_touches_low_scores():
    assert tau(0, 0, LH, LA, -0.1) == pytest.approx(1 + LH * LA * 0.1)
    assert tau(1, 1, LH, LA, -0.1) == pytest.approx(1.1)
    assert tau(1, 0, LH, LA, -0.1) == pytest.approx(1 - LA * 0.1)
    assert tau(0, 1, LH, LA, -0.1) == pytest.approx(1 - LH * 0.1)
    assert tau(2, 1, LH, LA, -0.1) == 1.0


@pytest.mark.parametrize("rho", [-0.2, -0.1, 0.0, 0.05])
def test_total_mass_stays_one(rho):
    total = sum(score_prob(i, j, LH, LA, rho) for i in range(25) for j in range(25))
    assert total == pytest.approx(1.0, abs=1e-12)


def test_negative_rho_raises_draws_and_lowers_one_nil():
    base, dc = prob_1x2(LH, LA, rho=0.0), prob_1x2(LH, LA, rho=-0.13)
    assert dc["draw"] > base["draw"]
    assert score_prob(1, 0, LH, LA, -0.13) < score_prob(1, 0, LH, LA, 0.0)
    assert sum(dc.values()) == pytest.approx(1.0)


def test_rho_zero_is_exactly_the_old_poisson(monkeypatch):
    monkeypatch.delenv("FASOBET_DC_RHO", raising=False)
    expected = sum(poisson_pmf(i, LH) * poisson_pmf(j, LA)
                   for i in range(10) for j in range(10) if i + j > 2)
    assert prob_over_25(LH, LA) == pytest.approx(expected, abs=1e-15)
    assert prob_1x2(LH, LA) == prob_1x2(LH, LA, rho=0.0)


def test_rho_from_environment(monkeypatch):
    monkeypatch.setenv("FASOBET_DC_RHO", "-0.1")
    assert configured_rho() == -0.1
    assert prob_btts(LH, LA) == prob_btts(LH, LA, rho=-0.1)
    assert compute_over_under(LH, LA, 2.5) == compute_over_under(LH, LA, 2.5, rho=-0.1)
    for bad in ("abc", "nan", "0.9"):
        monkeypatch.setenv("FASOBET_DC_RHO", bad)
        assert configured_rho() == 0.0


def test_top_scores_with_dc_rank_1_1_higher():
    poisson = {s["score"]: s["probability"] for s in compute_top_scores(1.2, 1.1, 6, rho=0.0)}
    dc = {s["score"]: s["probability"] for s in compute_top_scores(1.2, 1.1, 6, rho=-0.15)}
    assert dc["1-1"] > poisson["1-1"]


def test_rho_bounds_keep_probabilities_positive():
    lo, hi = rho_bounds(3.0, 2.5)
    assert clamp_rho(-5, 3.0, 2.5) == lo
    assert clamp_rho(5, 3.0, 2.5) == hi
    for i in range(2):
        for j in range(2):
            assert tau(i, j, 3.0, 2.5, lo) >= 0
            assert tau(i, j, 3.0, 2.5, hi) >= 0


def test_time_decay():
    assert time_decay_weight(0) == 1.0
    half_life = math.log(2) / DEFAULT_XI  # ~385 jours
    assert time_decay_weight(half_life) == pytest.approx(0.5)
    assert time_decay_weight(-10) == 1.0


def _simulate(rho, n, seed):
    """Matchs simulés selon Dixon-Coles avec un rho connu."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        lh, la = rng.uniform(0.8, 2.2), rng.uniform(0.6, 1.8)
        cells = [(i, j, score_prob(i, j, lh, la, rho)) for i in range(11) for j in range(11)]
        r, acc = rng.random() * sum(c[2] for c in cells), 0.0
        for i, j, p in cells:
            acc += p
            if acc >= r:
                out.append((i, j, lh, la))
                break
    return out


def test_estimate_rho_recovers_known_value():
    samples = _simulate(-0.12, 20_000, seed=7)
    assert estimate_rho(samples) == pytest.approx(-0.12, abs=0.03)


def test_estimate_rho_zero_on_pure_poisson():
    samples = _simulate(0.0, 20_000, seed=11)
    assert estimate_rho(samples) == pytest.approx(0.0, abs=0.03)


def test_estimate_rho_validates_input():
    with pytest.raises(ValueError):
        estimate_rho([])
    with pytest.raises(ValueError):
        estimate_rho([(0, 0, 1.0, 1.0)], weights=[1.0, 2.0])


def test_estimate_script_on_csv(tmp_path):
    """Le script lit un CSV football-data.co.uk et ne regarde que le passé."""
    import importlib.util
    from datetime import date, timedelta
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "estimate_dc_rho", Path(__file__).resolve().parents[2] / "scripts" / "estimate_dc_rho.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    rng = random.Random(3)
    teams = [f"T{i}" for i in range(10)]
    rows = ["Date,HomeTeam,AwayTeam,FTHG,FTAG"]
    day = date(2024, 8, 1)
    for k in range(400):
        h, a = rng.sample(teams, 2)
        rows.append(f"{(day + timedelta(days=k)).strftime('%d/%m/%Y')},{h},{a},{rng.randint(0, 3)},{rng.randint(0, 2)}")
    csv_path = tmp_path / "X_2425.csv"
    csv_path.write_text("\n".join(rows))

    matches = mod.read_matches([str(csv_path)])
    assert len(matches) == 400
    samples = mod.prematch_samples(matches)
    assert 0 < len(samples) < 400  # les premiers matchs de chaque équipe sont ignorés
    assert all(0.2 <= s[2] <= 5 and 0.2 <= s[3] <= 5 for s in samples)
    assert mod.main([str(csv_path)]) == 0
