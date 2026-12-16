"""Bloc 2 — retrait de la marge. Valeurs de référence : vignette du paquet R `implied`
(CRAN), mêmes cotes. Multiplicative et additive sont exactes ; power et shin à 1e-4
car R résout avec uniroot (tolérance ~1.2e-4) alors qu'ici la somme vaut 1 à 1e-12."""
import math

import pytest

from api.lib.odds import (
    compare_methods,
    devig,
    devig_1x2,
    expected_value,
    find_value_bets,
    overround,
)
from ml.kelly import stake_recommendation

ROWS = [[4.20, 3.70, 1.95], [2.45, 3.70, 2.90], [2.05, 3.20, 3.80]]
R_REFERENCE = {
    "multiplicative": [
        [0.2331556, 0.2646631, 0.5021813],
        [0.3988848, 0.2641264, 0.3369888],
        [0.4586948, 0.2938514, 0.2474538],
    ],
    "additive": [
        [0.2310332, 0.2632083, 0.5057585],
        [0.4004096, 0.2625166, 0.3370739],
        [0.4666506, 0.2913457, 0.2420036],
    ],
    "power": [
        [0.2311414, 0.2630644, 0.5057941],
        [0.4003156, 0.2627189, 0.3369655],
        [0.4667137, 0.2908986, 0.2423877],
    ],
    "shin": [
        [0.2315811, 0.2635808, 0.5048382],
        [0.4000160, 0.2629336, 0.3370505],
        [0.4645977, 0.2919757, 0.2434266],
    ],
}
TOLERANCE = {"multiplicative": 1e-7, "additive": 1e-7, "power": 1e-4, "shin": 1e-4}


@pytest.mark.parametrize("method", sorted(R_REFERENCE))
def test_matches_r_implied_reference(method):
    for odds, expected in zip(ROWS, R_REFERENCE[method]):
        got = devig(odds, method).probabilities
        assert got == pytest.approx(expected, abs=TOLERANCE[method])


@pytest.mark.parametrize("method", ["multiplicative", "additive", "power", "shin"])
def test_probabilities_sum_to_one(method):
    for odds in ROWS + [[1.30, 5.50, 9.00], [1.90, 1.90]]:
        assert math.fsum(devig(odds, method).probabilities) == pytest.approx(1.0, abs=1e-9)


def test_shin_matches_its_own_model():
    """Identité de Shin : pi_i^2 / B = z p_i + (1 - z) p_i^2 pour chaque issue."""
    odds = [1.30, 5.50, 9.00]
    fair = devig(odds, "shin")
    inv = [1 / o for o in odds]
    booksum = sum(inv)
    z = fair.params["z"]
    for pi, p in zip(inv, fair.probabilities):
        assert pi * pi / booksum == pytest.approx(z * p + (1 - z) * p * p, rel=1e-9)


def test_shin_and_power_shrink_longshots_more_than_multiplicative():
    odds = [1.30, 5.50, 9.00]  # gros favori, outsider à 9.00
    mult = devig(odds, "multiplicative").probabilities
    for method in ("shin", "power"):
        probs = devig(odds, method).probabilities
        assert probs[2] < mult[2]  # outsider moins probable
        assert probs[0] > mult[0]  # favori plus probable


def test_overround_and_margin():
    assert overround([1.90, 1.90]) == pytest.approx(2 / 1.9 - 1)
    assert devig([2.0, 2.0], "shin").margin == pytest.approx(0.0)
    assert devig([2.0, 2.0], "shin").probabilities == pytest.approx([0.5, 0.5])


def test_fair_odds_are_inverse_probabilities():
    fair = devig([1.90, 1.90], "shin")
    assert fair.fair_odds == pytest.approx([2.0, 2.0])


@pytest.mark.parametrize("bad", [[2.0], [1.0, 2.0], [0.0, 3.0], [float("nan"), 2.0]])
def test_invalid_odds_raise(bad):
    with pytest.raises(ValueError):
        devig(bad)


def test_unknown_method_raises():
    with pytest.raises(ValueError, match="Méthode inconnue"):
        devig([2.0, 2.0], "magic")


def test_devig_1x2_keys():
    probs = devig_1x2(2.45, 3.70, 2.90)
    assert set(probs) == {"HOME", "DRAW", "AWAY"}
    assert sum(probs.values()) == pytest.approx(1.0)


def test_expected_value():
    assert expected_value(0.55, 2.0) == pytest.approx(0.10)
    assert expected_value(0.40, 2.0) == pytest.approx(-0.20)
    with pytest.raises(ValueError):
        expected_value(1.2, 2.0)


def test_find_value_bets_sorted_and_flags_suspect_gaps():
    odds = {"HOME": 2.45, "DRAW": 3.70, "AWAY": 2.90}
    model = {"HOME": 0.62, "DRAW": 0.20, "AWAY": 0.18}
    bets = find_value_bets(odds=odds, model_probs=model, min_ev=0.05)
    assert [b["outcome"] for b in bets] == ["HOME"]
    assert bets[0]["ev"] == pytest.approx(0.62 * 2.45 - 1, abs=1e-4)
    assert bets[0]["suspect"] is True  # 62 % contre ~40 % pour le marché

    calm = find_value_bets(odds=odds, model_probs={"HOME": 0.45, "DRAW": 0.26, "AWAY": 0.29})
    assert calm[0]["outcome"] == "HOME" and calm[0]["suspect"] is False


def test_find_value_bets_requires_full_market():
    with pytest.raises(ValueError):
        find_value_bets(odds={"HOME": 2.0, "AWAY": 2.0}, model_probs={"HOME": 0.6})


def test_compare_methods_lists_all():
    assert set(compare_methods([2.45, 3.70, 2.90])) == {"multiplicative", "additive", "power", "shin"}


def test_kelly_keeps_old_fields_and_adds_market_context():
    old = stake_recommendation(0.55, 2.10, 10_000)
    new = stake_recommendation(0.55, 2.10, 10_000, market_odds=[2.10, 3.40, 3.60], outcome_index=0)
    for key in ("recommended_stake", "fraction_bankroll", "edge", "implied_prob", "kelly_full"):
        assert new[key] == old[key]
    assert new["ev"] == pytest.approx(0.155)
    assert new["devig_method"] == "shin"
    assert 0 < new["fair_prob"] < 1 / 2.10
    assert new["market_margin"] == pytest.approx(1 / 2.10 + 1 / 3.40 + 1 / 3.60 - 1, abs=1e-4)
    assert new["model_market_gap_warning"] is False


def test_kelly_warns_when_model_far_from_market():
    rec = stake_recommendation(0.70, 2.10, 10_000, market_odds=[2.10, 3.40, 3.60], outcome_index=0)
    assert rec["model_market_gap_warning"] is True


def test_kelly_without_market_odds_is_unchanged():
    rec = stake_recommendation(0.40, 2.0, 10_000)
    assert rec["recommended_stake"] == 0
    assert "fair_prob" not in rec
