"""
Correction de Dixon-Coles (1997) — bloc 4 de la logique métier FasoBet.

Le Poisson indépendant sous-estime les petits scores serrés (0-0, 1-1) et
surestime 1-0 / 0-1. Dixon et Coles ajoutent un facteur tau(x, y) sur ces
4 scores, réglé par un seul paramètre rho (négatif en football, autour de
-0.05 à -0.15 selon les ligues). La masse totale reste égale à 1.

Ils pondèrent aussi les matchs anciens moins fort : poids = exp(-xi * jours),
xi = 0.0018 par jour (valeur par défaut de penaltyblog).

Référence : Dixon M.J., Coles S.G. (1997), "Modelling Association Football
Scores and Inefficiencies in the Football Betting Market", JRSS C 46(2).
Implémentations étudiées : penaltyblog (DixonColesGoalModel).
"""
from __future__ import annotations

import math
import os
from typing import Iterable, Optional, Sequence

DEFAULT_XI = 0.0018
RHO_ENV = "FASOBET_DC_RHO"


def tau(x: int, y: int, lambda_home: float, lambda_away: float, rho: float) -> float:
    """Facteur de correction des scores 0-0, 0-1, 1-0, 1-1 (1 ailleurs)."""
    if x == 0 and y == 0:
        return 1.0 - lambda_home * lambda_away * rho
    if x == 0 and y == 1:
        return 1.0 + lambda_home * rho
    if x == 1 and y == 0:
        return 1.0 + lambda_away * rho
    if x == 1 and y == 1:
        return 1.0 - rho
    return 1.0


def rho_bounds(lambda_home: float, lambda_away: float) -> tuple[float, float]:
    """Intervalle de rho où toutes les probabilités restent >= 0."""
    lo = max(-1.0 / lambda_home, -1.0 / lambda_away)
    hi = min(1.0 / (lambda_home * lambda_away), 1.0)
    return lo, hi


def clamp_rho(rho: float, lambda_home: float, lambda_away: float) -> float:
    lo, hi = rho_bounds(lambda_home, lambda_away)
    return min(max(rho, lo), hi)


def configured_rho() -> float:
    """rho de production, lu dans FASOBET_DC_RHO (0 = Poisson classique)."""
    raw = os.environ.get(RHO_ENV, "").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        return 0.0
    return value if math.isfinite(value) and -0.5 <= value <= 0.5 else 0.0


def time_decay_weight(days_ago: float, xi: float = DEFAULT_XI) -> float:
    """Poids d'un match joué il y a `days_ago` jours."""
    return math.exp(-xi * max(0.0, days_ago))


def estimate_rho(
    samples: Iterable[tuple[int, int, float, float]],
    weights: Optional[Sequence[float]] = None,
    *,
    lo: float = -0.30,
    hi: float = 0.10,
    step: float = 0.001,
) -> float:
    """
    rho du maximum de vraisemblance, lambdas fixées.

    samples : (buts_dom, buts_ext, lambda_dom, lambda_ext) avec des lambdas
    calculées AVANT le match. Seul log(tau) dépend de rho : on maximise
    sum(w * log tau) par grille (pas de dépendance à scipy).
    """
    data = [(int(x), int(y), float(lh), float(la)) for x, y, lh, la in samples]
    if not data:
        raise ValueError("Aucun match pour estimer rho")
    w = list(weights) if weights is not None else [1.0] * len(data)
    if len(w) != len(data):
        raise ValueError("weights doit avoir la même longueur que samples")

    low_scores = [(d, wi) for d, wi in zip(data, w) if d[0] <= 1 and d[1] <= 1]
    best_rho, best_ll = 0.0, -math.inf
    n = int(round((hi - lo) / step))
    for k in range(n + 1):
        rho = lo + k * step
        ll = 0.0
        for (x, y, lh, la), wi in low_scores:
            t = tau(x, y, lh, la, rho)
            if t <= 0:
                ll = -math.inf
                break
            ll += wi * math.log(t)
        if ll > best_ll:
            best_rho, best_ll = rho, ll
    return round(best_rho, 4)
