"""
Compare les prédictions réellement servies par FasoBet (fichiers
predictions_raw.json et api_today_test.json du dépôt, CdM 2026) aux résultats réels.

Usage :
    python scripts/eval_production_snapshots.py chemin/vers/results.csv
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALIASES = {"USA": "United States", "Bosnia & Herzegovina": "Bosnia and Herzegovina"}
FAKE_ODDS = (2.5, 3.2, 2.8)  # cotes « Estimation » codées en dur (voir PR bankroll)


def main(argv: list[str]) -> int:
    results = {}
    with open(argv[0], encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["tournament"] == "FIFA World Cup" and r["date"].startswith("2026"):
                results[(r["date"], r["home_team"], r["away_team"])] = (int(r["home_score"]), int(r["away_score"]))
    seen: dict[tuple, dict] = {}
    for name in ("predictions_raw.json", "api_today_test.json"):
        for p in json.loads((ROOT / name).read_text(encoding="utf-8"))["matchs"]:
            key = (str(p["match_date"])[:10], ALIASES.get(p["home_team"], p["home_team"]),
                   ALIASES.get(p["away_team"], p["away_team"]))
            odds = (p.get("odds_home"), p.get("odds_draw"), p.get("odds_away"))
            stake = (p.get("stake_recommendation") or {}).get("recommended_stake", 0) or 0
            entry = seen.setdefault(key, {"pred": p["prediction"], "probs": p["probabilities"], "bets": []})
            if stake > 0:
                entry["bets"].append((name, stake, odds, tuple(odds) == FAKE_ODDS))
    n = hits = 0
    real_staked = real_return = 0.0
    fake_staked = fake_return = 0.0
    prob_counter = Counter()
    print(f"{'date':<11}{'match':<38}{'prédit':<7}{'réel':<6}{'ok':<4}paris")
    for (d, h, a), e in sorted(seen.items()):
        score = results.get((d, h, a))
        if not score and (d, a, h) in results:  # le fichier de résultats inverse domicile/extérieur
            away_goals, home_goals = results[(d, a, h)]
            score = (home_goals, away_goals)
        prob_counter[tuple(sorted(e["probs"].items()))] += 1
        if not score:
            print(f"{d:<11}{h + ' - ' + a:<38}{e['pred']:<7}{'?':<6}")
            continue
        actual = "HOME" if score[0] > score[1] else ("DRAW" if score[0] == score[1] else "AWAY")
        ok = e["pred"] == actual
        n += 1
        hits += ok
        bets_txt = []
        for src, stake, odds, fake in e["bets"]:
            idx = {"HOME": 0, "DRAW": 1, "AWAY": 2}[e["pred"]]
            gain = stake * odds[idx] if ok else 0.0
            if fake:
                fake_staked += stake; fake_return += gain
            else:
                real_staked += stake; real_return += gain
            bets_txt.append(f"{stake:.0f} FCFA @ {odds[idx]}{' (cote factice)' if fake else ''} -> {gain:.0f}")
        print(f"{d:<11}{h + ' - ' + a:<38}{e['pred']:<7}{f'{score[0]}-{score[1]}':<6}{'oui' if ok else 'non':<4}{'; '.join(bets_txt)}")
    print(f"\nMatchs distincts avec résultat : {n} | bons pronostics 1X2 : {hits} ({100 * hits / n:.1f}%)")
    print(f"Paris avec vraies cotes : misé {real_staked:.0f}, rendu {real_return:.0f}, "
          f"résultat {real_return - real_staked:+.0f} FCFA")
    print(f"Paris sur cotes factices 2.5/3.2/2.8 (non jouables) : misé {fake_staked:.0f}, rendu {fake_return:.0f}")
    same = prob_counter.most_common(1)[0]
    print(f"Probabilités identiques le plus souvent répétées : {dict(same[0])} sur {same[1]} matchs différents")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
