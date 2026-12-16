"""
Estime rho (Dixon-Coles) sur les CSV football-data.co.uk (data/fdco/*.csv,
téléchargés par scripts/download_fdco.py). Lecture seule, aucun appel réseau.

Usage :
    python scripts/estimate_dc_rho.py                 # tous les CSV de data/fdco
    python scripts/estimate_dc_rho.py data/fdco/F1_2425.csv

Puis, si le résultat est stable, mettre FASOBET_DC_RHO=<valeur> dans .env.
Les lambdas de chaque match sont calculées uniquement avec les matchs
précédents (pas de fuite du résultat), pondérés exp(-xi * jours).
"""
from __future__ import annotations

import csv
import glob
import math
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.lib.dixon_coles import DEFAULT_XI, estimate_rho, time_decay_weight  # noqa: E402

MIN_HISTORY = 5  # matchs minimum par équipe avant d'utiliser un match


def _parse_date(raw: str) -> datetime | None:
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw.strip(), fmt)
        except ValueError:
            continue
    return None


def read_matches(paths: list[str]) -> list[tuple[datetime, str, str, int, int]]:
    matches = []
    for path in paths:
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                date = _parse_date(row.get("Date", ""))
                try:
                    hg, ag = int(row["FTHG"]), int(row["FTAG"])
                except (KeyError, TypeError, ValueError):
                    continue
                home, away = (row.get("HomeTeam") or "").strip(), (row.get("AwayTeam") or "").strip()
                if date and home and away:
                    matches.append((date, home, away, hg, ag))
    matches.sort(key=lambda m: m[0])
    return matches


def prematch_samples(matches, xi: float = DEFAULT_XI):
    """(buts_dom, buts_ext, lambda_dom, lambda_ext, date) avec lambdas pré-match."""
    history: dict[str, list[tuple[datetime, int, int, bool]]] = defaultdict(list)
    league: list[tuple[datetime, int, int]] = []
    samples = []
    for date, home, away, hg, ag in matches:
        if len(history[home]) >= MIN_HISTORY and len(history[away]) >= MIN_HISTORY and league:
            def wavg(items, fn):
                num = den = 0.0
                for it in items:
                    w = time_decay_weight((date - it[0]).days, xi)
                    num += w * fn(it)
                    den += w
                return num / den if den else 0.0

            avg_h = wavg(league, lambda m: m[1]) or 1.4
            avg_a = wavg(league, lambda m: m[2]) or 1.1
            h_att = wavg(history[home], lambda m: m[1]) / ((avg_h + avg_a) / 2)
            h_def = wavg(history[home], lambda m: m[2]) / ((avg_h + avg_a) / 2)
            a_att = wavg(history[away], lambda m: m[1]) / ((avg_h + avg_a) / 2)
            a_def = wavg(history[away], lambda m: m[2]) / ((avg_h + avg_a) / 2)
            lh = max(0.2, min(5.0, avg_h * h_att * a_def))
            la = max(0.2, min(5.0, avg_a * a_att * h_def))
            samples.append((hg, ag, lh, la, date))
        history[home].append((date, hg, ag, True))
        history[away].append((date, ag, hg, False))
        league.append((date, hg, ag))
    return samples


def main(argv: list[str]) -> int:
    paths = argv or sorted(glob.glob(str(ROOT / "data" / "fdco" / "*.csv")))
    if not paths:
        print("Aucun CSV : lance d'abord scripts/download_fdco.py")
        return 1
    matches = read_matches(paths)
    samples = prematch_samples(matches)
    if len(samples) < 500:
        print(f"Seulement {len(samples)} matchs utilisables : estimation peu fiable")
    last = max(s[4] for s in samples) if samples else None
    weights = [time_decay_weight((last - s[4]).days) for s in samples] if last else None
    rho = estimate_rho([s[:4] for s in samples], weights)
    print(f"Fichiers : {len(paths)} | matchs : {len(matches)} | utilisés : {len(samples)}")
    print(f"rho estimé : {rho}")
    print(f"À mettre dans .env : FASOBET_DC_RHO={rho}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
