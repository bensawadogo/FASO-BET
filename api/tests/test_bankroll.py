"""Bloc 3 — bankroll et risque."""
import pytest

from api.lib.bankroll import (
    NO_ODDS_REASON,
    BetCandidate,
    RiskLimits,
    allocate_stakes,
    combo_recommendation,
    daily_stop_triggered,
    has_real_odds,
    kelly_fraction,
    no_odds_recommendation,
    round_stake,
)


@pytest.mark.parametrize("odds,ok", [
    ((2.1, 3.4, 3.6), True),
    ((None, 3.4, 3.6), False),
    ((2.1, 0, 3.6), False),
    ((1.0, 3.4, 3.6), False),
    (("2.1", "3.4", "3.6"), True),
    (("abc",), False),
    ((float("inf"),), False),
    ((), False),
])
def test_has_real_odds(odds, ok):
    assert has_real_odds(*odds) is ok


def test_no_odds_recommendation_has_no_stake_and_no_value():
    rec = no_odds_recommendation()
    assert rec["recommended_stake"] == 0
    assert rec["edge"] == 0  # le frontend n'affiche pas le badge value bet
    assert rec["odds_available"] is False
    assert rec["reason"] == NO_ODDS_REASON


def test_kelly_fraction():
    assert kelly_fraction(0.55, 2.0, 1.0) == pytest.approx(0.10)
    assert kelly_fraction(0.55, 2.0, 0.25) == pytest.approx(0.025)
    assert kelly_fraction(0.40, 2.0, 0.25) == 0.0


def test_round_stake_to_100_fcfa():
    assert round_stake(1_234) == 1_200
    assert round_stake(99) == 0
    assert round_stake(100) == 100
    # Kelly 1/4 de p=0.6 à 2.0 vaut 0.04999999999999999 en flottant
    assert round_stake(kelly_fraction(0.6, 2.0, 0.25) * 100_000) == 5_000


def test_daily_stop_loss():
    assert daily_stop_triggered(-1_000, 10_000) is True
    assert daily_stop_triggered(-999, 10_000) is False
    assert daily_stop_triggered(0, 0) is True


def _cands():
    return [
        BetCandidate("a", 0.60, 2.00, "A"),   # EV +20 %
        BetCandidate("b", 0.55, 2.10, "B"),   # EV +15.5 %
        BetCandidate("c", 0.50, 2.20, "C"),   # EV +10 %
        BetCandidate("d", 0.40, 2.40, "D"),   # EV -4 %
        BetCandidate("e", 0.80, 1.20, "E"),   # cote trop basse
        BetCandidate("f", 0.12, 12.0, "F"),   # cote trop haute
        BetCandidate("g", 0.60, None, "G"),   # pas de cotes
    ]


def test_allocate_filters_and_explains_each_refusal():
    rows = {r["id"]: r for r in allocate_stakes(_cands(), 100_000)}
    assert rows["d"]["stake"] == 0 and rows["d"]["reason"] == "Valeur attendue insuffisante"
    assert rows["e"]["stake"] == 0 and "trop basse" in rows["e"]["reason"]
    assert rows["f"]["stake"] == 0 and "trop haute" in rows["f"]["reason"]
    assert rows["g"]["stake"] == 0 and rows["g"]["reason"] == NO_ODDS_REASON
    for k in "abc":
        assert rows[k]["stake"] > 0
        assert rows[k]["stake"] % 100 == 0


def test_allocate_caps_single_bet_at_5_percent():
    rows = allocate_stakes([BetCandidate("x", 0.90, 3.0)], 100_000)
    assert rows[0]["stake"] == 5_000


def test_allocate_scales_down_to_daily_exposure():
    many = [BetCandidate(str(i), 0.90, 3.0) for i in range(5)]  # 5 x 5 % = 25 % voulus
    rows = allocate_stakes(many, 100_000)
    total = sum(r["stake"] for r in rows)
    assert total <= 15_000
    assert total >= 14_500
    assert all("plafond" in r["reason"] for r in rows)


def test_allocate_keeps_best_ev_when_too_many_bets():
    limits = RiskLimits(max_bets_per_day=2)
    rows = {r["id"]: r for r in allocate_stakes(_cands(), 100_000, limits=limits)}
    assert rows["a"]["stake"] > 0 and rows["b"]["stake"] > 0
    assert rows["c"]["stake"] == 0 and "2 paris par jour" in rows["c"]["reason"]


def test_allocate_respects_what_was_already_staked():
    rows = allocate_stakes([BetCandidate("x", 0.90, 3.0)], 100_000, already_staked_today=15_000)
    assert rows[0]["stake"] == 0
    assert rows[0]["reason"] == "Budget du jour épuisé"


def test_allocate_stops_after_daily_loss():
    rows = allocate_stakes([BetCandidate("x", 0.90, 3.0)], 90_000, pnl_today=-10_000)
    assert rows[0]["stake"] == 0
    assert rows[0]["reason"] == "Stop-loss du jour atteint"


def test_combo_recommendation():
    legs = [BetCandidate("a", 0.60, 2.0, "A"), BetCandidate("b", 0.55, 2.1, "B")]
    combo = combo_recommendation(legs, 100_000)
    assert combo["combined_odds"] == pytest.approx(4.2)
    assert combo["combined_prob"] == pytest.approx(0.33)
    assert combo["ev"] == pytest.approx(0.386, abs=1e-3)
    assert 0 < combo["stake"] <= 1_000  # plafond 1 %


def test_combo_refuses_bad_legs():
    good = BetCandidate("a", 0.60, 2.0, "A")
    assert combo_recommendation([good, BetCandidate("x", 0.6, None)], 100_000)["reason"] == NO_ODDS_REASON
    assert "Valeur négative" in combo_recommendation([good, BetCandidate("y", 0.3, 2.0, "Y")], 100_000)["reason"]
    assert "trop risqué" in combo_recommendation([good] * 5, 100_000)["reason"]
    assert combo_recommendation([], 100_000)["stake"] == 0


def test_views_helper_refuses_without_real_odds():
    from predictions.views import _value_and_stake

    o_h, o_d, o_a, value_bet, market_prob, rec = _value_and_stake(None, None, None, "HOME", 0.7, 10_000)
    assert (o_h, o_d, o_a, value_bet, market_prob) == (None, None, None, False, None)
    assert rec["recommended_stake"] == 0 and rec["odds_available"] is False

    o_h, _, _, value_bet, _, rec = _value_and_stake(2.1, 3.4, 3.6, "HOME", 0.55, 10_000)
    assert o_h == 2.1 and value_bet is True
    assert rec["recommended_stake"] > 0 and rec["odds_available"] is True
    assert rec["devig_method"] == "shin"


def test_views_daily_limits_reduce_total_exposure():
    from predictions.views import _apply_daily_risk_limits

    results = [
        {"id": i, "prediction": "HOME", "probabilities": {"HOME": 0.9},
         "odds_home": 3.0, "odds_draw": 3.4, "odds_away": 3.6,
         "home_team": "A", "away_team": "B",
         "stake_recommendation": {"recommended_stake": 5_000, "fraction_bankroll": 5.0}}
        for i in range(5)
    ]
    _apply_daily_risk_limits(results, 100_000)
    total = sum(r["stake_recommendation"]["recommended_stake"] for r in results)
    assert total <= 15_000
    assert all("risk_note" in r["stake_recommendation"] for r in results)


def test_collector_never_persists_estimated_odds(monkeypatch):
    """Les cotes par défaut du collecteur ne doivent pas devenir des cotes en base."""
    import asyncio

    from api.agents import agent1_collector
    from api.agents.agent1_collector import AgentCollector, default_odds
    from api.models import MatchType, VerifiedMatch

    saved = []
    import api.db.repositories as repos
    monkeypatch.setattr(repos, "save_match", lambda payload: saved.append(payload) or len(saved))

    def vm(source):
        return VerifiedMatch(id=f"m_{source}", home="A", away="B", competition="L", date="2026-12-20T18:00:00Z",
                             match_type=MatchType.CLUB_OFFICIAL, odds=default_odds(), odds_source=source)

    asyncio.run(AgentCollector()._persist_to_django([vm("Estimation"), vm("TheOddsAPI")]))
    assert saved[0]["odds_home"] is None and saved[0]["odds_away"] is None
    assert saved[1]["odds_home"] == agent1_collector.DEFAULT_HOME_WIN
