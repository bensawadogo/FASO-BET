"""Bloc 5 — backtest walk-forward."""
import importlib.util
import math
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

from api.lib.backtest import MatchRecord, brier_score, calibration_table, log_loss, run_backtest
from api.lib.bankroll import RiskLimits

D0 = date(2026, 1, 1)
ODDS = {"HOME": 2.0, "DRAW": 3.5, "AWAY": 4.0}


def rec(i, result, probs=None, odds=ODDS, day=None, closing=None):
    return MatchRecord(day=day or D0 + timedelta(days=i), match_id=str(i),
                       probs=probs or {"HOME": 0.60, "DRAW": 0.25, "AWAY": 0.15},
                       odds=odds, result=result, closing_odds=closing)


def test_scores():
    p = {"HOME": 0.6, "DRAW": 0.25, "AWAY": 0.15}
    assert brier_score(p, "HOME") == pytest.approx(0.16 + 0.0625 + 0.0225)
    assert log_loss(p, "HOME") == pytest.approx(-math.log(0.6))


def test_one_win_one_loss_exact_pnl():
    # p=0.6 cote 2.0 -> Kelly plein 0.2, 1/4 = 5 % (= plafond) -> 5 000 sur 100 000
    report = run_backtest([rec(0, "HOME"), rec(1, "AWAY")], 100_000)
    assert [b["mise"] for b in report.bets] == [5_000, 5_200]  # 5 % de 105 000, arrondi à 100
    assert report.profit == pytest.approx(5_000 - 5_200)
    assert report.final_bankroll == pytest.approx(99_800)
    assert report.n_bets == 2 and report.n_won == 1
    assert report.yield_pct == pytest.approx(100 * -200 / 10_200)
    assert report.max_drawdown == pytest.approx(5_200 / 105_000)


def test_same_day_respects_daily_exposure():
    day = D0
    records = [rec(i, "HOME", day=day) for i in range(5)]  # 5 x 5 % voulus
    report = run_backtest(records, 100_000)
    assert sum(b["mise"] for b in report.bets) <= 15_000


def test_no_odds_no_bet():
    report = run_backtest([rec(0, "HOME", odds={"HOME": None, "DRAW": None, "AWAY": None})], 100_000)
    assert report.n_bets == 0 and report.skipped_no_odds == 1
    assert report.final_bankroll == 100_000


def test_clv():
    report = run_backtest([rec(0, "HOME", closing={"HOME": 1.8, "DRAW": 3.6, "AWAY": 4.5})], 100_000)
    assert report.avg_clv == pytest.approx(2.0 / 1.8 - 1)


def test_unknown_result_raises():
    with pytest.raises(ValueError):
        run_backtest([rec(0, "X")])


def test_calibration_table_counts_every_outcome():
    table = calibration_table([rec(0, "HOME"), rec(1, "DRAW")])
    assert sum(row["n"] for row in table) == 6


def test_honest_model_on_fair_odds_does_not_print_money():
    """Probabilités exactes + cotes équitables : EV nulle, donc aucun pari (EV < 2 %)."""
    rng = random.Random(1)
    records = []
    for i in range(300):
        ph = rng.uniform(0.3, 0.6); pd = 0.27; pa = 1 - ph - pd
        probs = {"HOME": ph, "DRAW": pd, "AWAY": pa}
        result = rng.choices(list(probs), weights=list(probs.values()))[0]
        records.append(rec(i, result, probs=probs, odds={k: 1 / v for k, v in probs.items()}))
    report = run_backtest(records, 100_000)
    assert report.n_bets == 0
    assert report.final_bankroll == 100_000


def test_edge_model_makes_profit_over_many_days():
    """Le modèle connaît la vraie proba, le bookmaker paie 12 % trop : profit attendu."""
    rng = random.Random(2)
    records = []
    for i in range(1_500):
        ph = rng.uniform(0.40, 0.55); pd = 0.27; pa = 1 - ph - pd
        probs = {"HOME": ph, "DRAW": pd, "AWAY": pa}
        result = rng.choices(list(probs), weights=list(probs.values()))[0]
        records.append(rec(i, result, probs=probs, odds={k: 1.12 / v for k, v in probs.items()}))
    report = run_backtest(records, 100_000, limits=RiskLimits())
    assert report.n_bets > 1_000
    assert report.profit > 0


def _script():
    spec = importlib.util.spec_from_file_location(
        "backtest_script", Path(__file__).resolve().parents[2] / "scripts" / "backtest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_reads_predictions_csv(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text(
        "date,match_id,home,away,p_home,p_draw,p_away,odds_home,odds_draw,odds_away,result\n"
        "2026-01-01,1,A,B,0.6,0.25,0.15,2.0,3.5,4.0,H\n"
        "2026-01-02,2,C,D,0.6,0.25,0.15,,,,A\n")
    records = _script().read_predictions_csv(str(path))
    assert len(records) == 2
    assert records[1].odds["HOME"] is None
    assert _script().main(["--csv", str(path)]) == 0


def test_script_fdco_market_baseline(tmp_path):
    path = tmp_path / "F1_2425.csv"
    path.write_text(
        "Date,HomeTeam,AwayTeam,FTR,B365H,B365D,B365A,PSCH,PSCD,PSCA\n"
        "16/08/2024,Le Havre,PSG,A,9.0,6.0,1.25,9.5,6.2,1.28\n"
        "17/08/2024,Brest,Marseille,A,3.1,3.6,2.25,3.2,3.7,2.30\n")
    records = _script().read_fdco_market_baseline([str(path)])
    assert len(records) == 2
    assert sum(records[0].probs.values()) == pytest.approx(1.0)
    assert _script().main(["--fdco", str(path)]) == 0
