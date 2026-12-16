"""
Backtest des prédictions FasoBet (bloc 5). Lecture seule, aucun pari réel.

1) Tes prédictions exportées en CSV :
    python scripts/backtest.py --csv predictions.csv [--bankroll 100000]
   Colonnes : date (AAAA-MM-JJ), match_id, home, away, p_home, p_draw, p_away,
   odds_home, odds_draw, odds_away, result (HOME/DRAW/AWAY ou H/D/A),
   et en option close_home, close_draw, close_away (cotes de clôture -> CLV).

2) Référence « marché » sur les CSV football-data.co.uk (data/fdco) :
    python scripts/backtest.py --fdco data/fdco/*.csv
   Probabilités = cotes de clôture Pinnacle sans marge (Shin), paris pris aux
   cotes Bet365. Sert de point de comparaison : un modèle doit faire mieux
   que le marché (Brier plus bas, CLV positif) pour mériter des mises.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.lib.backtest import MatchRecord, run_backtest  # noqa: E402
from api.lib.bankroll import has_real_odds  # noqa: E402
from api.lib.odds import devig  # noqa: E402

_RESULT = {"H": "HOME", "D": "DRAW", "A": "AWAY", "HOME": "HOME", "DRAW": "DRAW", "AWAY": "AWAY"}


def _date(raw: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _float(raw) -> float | None:
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    return v if has_real_odds(v) else None


def read_predictions_csv(path: str) -> list[MatchRecord]:
    out = []
    with open(path, newline="", encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            day = _date(row.get("date", ""))
            result = _RESULT.get((row.get("result") or "").strip().upper())
            if not day or not result:
                continue
            probs = {"HOME": float(row["p_home"]), "DRAW": float(row["p_draw"]), "AWAY": float(row["p_away"])}
            odds = {"HOME": _float(row.get("odds_home")), "DRAW": _float(row.get("odds_draw")),
                    "AWAY": _float(row.get("odds_away"))}
            closing = None
            if row.get("close_home"):
                closing = {"HOME": _float(row.get("close_home")), "DRAW": _float(row.get("close_draw")),
                           "AWAY": _float(row.get("close_away"))}
            out.append(MatchRecord(day=day, match_id=row.get("match_id") or str(i), probs=probs, odds=odds,
                                   result=result, closing_odds=closing,
                                   label=f"{row.get('home', '')} - {row.get('away', '')}"))
    return out


def read_fdco_market_baseline(paths: list[str]) -> list[MatchRecord]:
    out = []
    for path in paths:
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                day = _date(row.get("Date", ""))
                result = _RESULT.get((row.get("FTR") or "").strip().upper())
                close = [_float(row.get(k)) for k in ("PSCH", "PSCD", "PSCA")]
                bet = [_float(row.get(k)) for k in ("B365H", "B365D", "B365A")]
                if not day or not result or None in close or None in bet:
                    continue
                fair = devig(close, "shin").probabilities
                out.append(MatchRecord(
                    day=day, match_id=f"{Path(path).stem}:{i}",
                    probs=dict(zip(("HOME", "DRAW", "AWAY"), fair)),
                    odds=dict(zip(("HOME", "DRAW", "AWAY"), bet)),
                    closing_odds=dict(zip(("HOME", "DRAW", "AWAY"), close)),
                    result=result, label=f"{row.get('HomeTeam')} - {row.get('AwayTeam')}"))
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--csv", help="CSV de prédictions")
    src.add_argument("--fdco", nargs="+", help="CSV football-data.co.uk (référence marché)")
    parser.add_argument("--bankroll", type=float, default=100_000.0)
    parser.add_argument("--json", action="store_true", help="sortie JSON complète")
    args = parser.parse_args(argv)

    records = read_predictions_csv(args.csv) if args.csv else read_fdco_market_baseline(args.fdco)
    if not records:
        print("Aucun match exploitable dans les fichiers donnés")
        return 1
    report = run_backtest(records, args.bankroll)
    if args.json:
        print(json.dumps({"résumé": report.summary(), "calibration": report.calibration,
                          "paris": report.bets}, ensure_ascii=False, indent=2))
    else:
        for k, v in report.summary().items():
            print(f"{k:>18} : {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
