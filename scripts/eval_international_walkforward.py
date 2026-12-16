"""
Mesure réelle du modèle international FasoBet (XGBoost + LightGBM), sans fuite.

Reconstruit les 9 features de production (scripts/build_international.py,
scripts/train_international.py) à partir de results.csv (martj42, la source
de scripts/download_international.py), puis, pour chaque tournoi testé :
  1. entraîne XGBoost + LightGBM avec les réglages de production, uniquement
     sur les matchs joués AVANT le début du tournoi ;
  2. prédit chaque match du tournoi avec des features calculées avant le match ;
  3. compare au résultat réel.

Références comparées :
  - ELO -> Poisson (formule de predictions/views.py pour la CdM) ;
  - « équipe la mieux classée ELO gagne » ;
  - fréquences de base (aucune information sur le match).

Usage :
    python scripts/eval_international_walkforward.py chemin/vers/results.csv
"""
from __future__ import annotations

import csv
import math
import sys
from collections import defaultdict, deque
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from api.lib.backtest import brier_score, log_loss  # noqa: E402
from api.lib.poisson import prob_1x2, prob_btts, prob_over_25  # noqa: E402
from ml.feature_defaults import XG_AWAY_DEFAULT, XG_HOME_DEFAULT  # noqa: E402

FEATURES = ["elo_home", "elo_away", "form_home", "form_away", "form_wc_home", "form_wc_away",
            "h2h_wins", "xg_home", "xg_away"]
# Liste de production, recopiée telle quelle (voir le rapport : 'Africa Cup of
# Nations' ne correspond à rien dans results.csv, qui écrit 'African ...').
WC_TOURNAMENTS = {"FIFA World Cup", "FIFA World Cup qualification", "Confederations Cup", "UEFA Euro",
                  "Copa América", "Africa Cup of Nations", "African Cup of Nations qualification", "CHAN"}
START = date(2000, 1, 1)
K = 32
OUTCOMES = ("HOME", "DRAW", "AWAY")

TEST_SETS = [
    ("Coupe du monde 2022", "FIFA World Cup", date(2022, 11, 1), date(2022, 12, 31)),
    ("CAN 2023 (jouée en 2024)", "African Cup of Nations", date(2024, 1, 1), date(2024, 2, 29)),
    ("Euro 2024", "UEFA Euro", date(2024, 6, 1), date(2024, 7, 31)),
    ("Copa América 2024", "Copa América", date(2024, 6, 1), date(2024, 7, 31)),
    ("CAN 2025", "African Cup of Nations", date(2025, 12, 1), date(2026, 1, 31)),
    ("Coupe du monde 2026", "FIFA World Cup", date(2026, 6, 1), date(2026, 7, 31)),
]


def load(path: str) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = date.fromisoformat(r["date"])
            if d < START or r["home_score"] in ("", "NA") or r["away_score"] in ("", "NA"):
                continue
            rows.append({"date": d, "home": r["home_team"], "away": r["away_team"],
                         "hs": int(r["home_score"]), "as": int(r["away_score"]),
                         "tournament": r["tournament"], "neutral": r["neutral"] == "TRUE"})
    rows.sort(key=lambda m: m["date"])
    return rows


def build_features(rows: list[dict]) -> list[dict]:
    """Features calculées avec les seuls matchs des JOURS précédents (comme get_form : date < date du match)."""
    elo: dict[str, float] = defaultdict(lambda: 1500.0)
    form = defaultdict(lambda: deque(maxlen=5))
    form_wc = defaultdict(lambda: deque(maxlen=5))
    h2h = defaultdict(lambda: deque(maxlen=5))
    out = []
    i = 0
    while i < len(rows):
        day = rows[i]["date"]
        j = i
        while j < len(rows) and rows[j]["date"] == day:
            j += 1
        day_rows = rows[i:j]
        # 1) features de la journée avec l'état d'avant la journée (form / h2h)
        for m in day_rows:
            h, a = m["home"], m["away"]
            pair = tuple(sorted((h, a)))
            hist = h2h[pair]
            h2h_val = round(sum(1 for w in hist if w == h) / len(hist), 4) if hist else 0.5
            f = {
                "elo_home": None, "elo_away": None,  # rempli ci-dessous (ELO mis à jour match par match)
                "form_home": round(sum(form[h]) / len(form[h]), 4) if form[h] else 0.5,
                "form_away": round(sum(form[a]) / len(form[a]), 4) if form[a] else 0.5,
                "form_wc_home": round(sum(form_wc[h]) / len(form_wc[h]), 4) if form_wc[h] else 0.5,
                "form_wc_away": round(sum(form_wc[a]) / len(form_wc[a]), 4) if form_wc[a] else 0.5,
                "h2h_wins": h2h_val, "xg_home": XG_HOME_DEFAULT, "xg_away": XG_AWAY_DEFAULT,
            }
            m["features"] = f
        # 2) ELO lu puis mis à jour match par match (comme build_international.py)
        for m in day_rows:
            h, a = m["home"], m["away"]
            eh, ea = elo[h], elo[a]
            m["features"]["elo_home"], m["features"]["elo_away"] = eh, ea
            res = 1.0 if m["hs"] > m["as"] else (0.5 if m["hs"] == m["as"] else 0.0)
            exp_h = 1 / (1 + 10 ** ((ea - eh) / 400))
            elo[h] = eh + K * (res - exp_h)
            elo[a] = ea + K * ((1 - res) - (1 - exp_h))
            m["label"] = "HOME" if res == 1.0 else ("DRAW" if res == 0.5 else "AWAY")
            out.append(m)
        # 3) mise à jour forme / h2h après la journée
        for m in day_rows:
            h, a = m["home"], m["away"]
            form[h].append(1 if m["hs"] > m["as"] else 0)
            form[a].append(1 if m["as"] > m["hs"] else 0)
            if m["tournament"] in WC_TOURNAMENTS:
                form_wc[h].append(1 if m["hs"] > m["as"] else 0)
                form_wc[a].append(1 if m["as"] > m["hs"] else 0)
            if m["hs"] != m["as"]:
                h2h[tuple(sorted((h, a)))].append(h if m["hs"] > m["as"] else a)
            else:
                h2h[tuple(sorted((h, a)))].append(None)
        i = j
    return out


def elo_poisson_probs(f: dict) -> dict[str, float]:
    """Formule ELO -> lambdas de predictions/views.py (branche CdM)."""
    eh, ea = f["elo_home"], f["elo_away"]
    home_strength = 10 ** ((eh - ea) / 400.0)
    total = home_strength + 1
    base = 1.3 * (((eh + ea) / 2.0) / 1500.0)
    lh, la = base * 2 * home_strength / total, base * 2 / total
    p = prob_1x2(lh, la, rho=0.0)
    return {"HOME": p["home"], "DRAW": p["draw"], "AWAY": p["away"], "_lambdas": (lh, la)}


def train_production_models(train: list[dict]):
    from lightgbm import LGBMClassifier
    from sklearn.preprocessing import LabelEncoder
    from sklearn.utils.class_weight import compute_sample_weight
    from xgboost import XGBClassifier

    X = np.array([[m["features"][k] for k in FEATURES] for m in train], dtype=float)
    le = LabelEncoder()
    y = le.fit_transform([m["label"] for m in train])
    xgb = XGBClassifier(n_estimators=300, max_depth=4, learning_rate=0.04, subsample=0.8,
                        colsample_bytree=0.8, random_state=42, eval_metric="mlogloss", verbosity=0)
    lgbm = LGBMClassifier(n_estimators=300, learning_rate=0.04, max_depth=5, num_leaves=31,
                          class_weight="balanced", random_state=42, verbose=-1)
    xgb.fit(X, y, sample_weight=compute_sample_weight(class_weight="balanced", y=y))
    lgbm.fit(X, y)
    return xgb, lgbm, le


def ensemble_probs(models, test: list[dict]) -> list[dict[str, float]]:
    xgb, lgbm, le = models
    X = np.array([[m["features"][k] for k in FEATURES] for m in test], dtype=float)
    p = xgb.predict_proba(X) * 0.45 + lgbm.predict_proba(X) * 0.55  # poids de predictions/views.py
    return [{le.classes_[k]: float(row[k]) for k in range(len(le.classes_))} for row in p]


def score(name: str, probs: list[dict], labels: list[str]) -> dict:
    n = len(labels)
    hits = sum(1 for p, y in zip(probs, labels) if max(OUTCOMES, key=lambda k: p.get(k, 0)) == y)
    draws_pred = sum(1 for p in probs if max(OUTCOMES, key=lambda k: p.get(k, 0)) == "DRAW")
    return {"modèle": name, "n": n, "réussite_%": round(100 * hits / n, 1), "bons": hits,
            "brier": round(sum(brier_score(p, y) for p, y in zip(probs, labels)) / n, 4),
            "log_loss": round(sum(log_loss(p, y) for p, y in zip(probs, labels)) / n, 4),
            "nuls_prédits": draws_pred}


def main(argv: list[str]) -> int:
    path = argv[0] if argv else str(ROOT / "data" / "international" / "results.csv")
    rows = build_features(load(path))
    print(f"Matchs avec résultat depuis 2000 : {len(rows)} (dernier : {rows[-1]['date']})")
    print(f"xG : valeurs par défaut de production pour tous les matchs ({XG_HOME_DEFAULT} / {XG_AWAY_DEFAULT})")
    totals = defaultdict(lambda: [0, 0, 0.0, 0.0])
    market_rows = {"btts": [0, 0], "over25": [0, 0]}
    for label, tournament, start, end in TEST_SETS:
        test = [m for m in rows if m["tournament"] == tournament and start <= m["date"] <= end]
        if not test:
            print(f"\n== {label} : aucun match dans le fichier")
            continue
        train = [m for m in rows if m["date"] < start]
        models = train_production_models(train)
        labels = [m["label"] for m in test]
        base_counts = {k: sum(1 for m in train if m["label"] == k) / len(train) for k in OUTCOMES}
        results = [
            score("XGB+LGBM (prod)", ensemble_probs(models, test), labels),
            score("ELO -> Poisson", [elo_poisson_probs(m["features"]) for m in test], labels),
            score("Meilleur ELO gagne", [
                {"HOME": 1.0, "DRAW": 0.0, "AWAY": 0.0} if m["features"]["elo_home"] >= m["features"]["elo_away"]
                else {"HOME": 0.0, "DRAW": 0.0, "AWAY": 1.0} for m in test], labels),
            score("Fréquences de base", [base_counts for _ in test], labels),
        ]
        print(f"\n== {label} : {len(test)} matchs | entraînement : {len(train)} matchs avant le {start}")
        print(f"{'modèle':<22}{'réussite':>10}{'bons':>7}{'brier':>9}{'log-loss':>10}{'nuls prédits':>14}")
        for r in results:
            ll = r["log_loss"] if math.isfinite(r["log_loss"]) and r["log_loss"] < 20 else float("inf")
            print(f"{r['modèle']:<22}{r['réussite_%']:>9}%{r['bons']:>7}{r['brier']:>9}{ll:>10}{r['nuls_prédits']:>14}")
            t = totals[r["modèle"]]
            t[0] += r["n"]; t[1] += r["bons"]; t[2] += r["brier"] * r["n"]; t[3] += r["log_loss"] * r["n"]
        # Marchés BTTS / plus de 2.5 buts (Poisson ELO, comme l'API)
        for m in test:
            lh, la = elo_poisson_probs(m["features"])["_lambdas"]
            btts_pred = prob_btts(lh, la, rho=0.0) >= 0.5
            over_pred = prob_over_25(lh, la, rho=0.0) >= 0.5
            market_rows["btts"][0] += 1
            market_rows["btts"][1] += int(btts_pred == (m["hs"] > 0 and m["as"] > 0))
            market_rows["over25"][0] += 1
            market_rows["over25"][1] += int(over_pred == (m["hs"] + m["as"] > 2))
    print("\n== TOTAL (tous les tournois testés)")
    for name, (n, hits, b, ll) in totals.items():
        print(f"{name:<22} réussite {100 * hits / n:5.1f}% ({hits}/{n})  brier {b / n:.4f}  log-loss {ll / n:.4f}")
    for k, (n, ok) in market_rows.items():
        print(f"Marché {k:<7} (Poisson ELO) : {100 * ok / n:5.1f}% ({ok}/{n})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
