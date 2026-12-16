"""
Cotes bookmaker -> probabilités équitables (retrait de la marge) et valeur attendue.

Bloc 2 de la logique métier FasoBet. Les formules suivent celles de
penaltyblog (implied), du paquet `shin` de M. Berk et du paquet R `implied` :
- multiplicative : 1/cote normalisée (méthode historique du projet)
- additive       : marge retirée à parts égales sur chaque issue
- power          : p_i = (1/cote_i)^k, k tel que somme = 1
- shin           : modèle de Shin (1993), corrige le biais favori/outsider

Aucune dépendance externe : seulement la bibliothèque standard (léger pour
les serveurs modestes et les téléphones bas de gamme côté API).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

METHODS = ("multiplicative", "additive", "power", "shin")
DEFAULT_METHOD = "shin"

_TOL = 1e-12
_MAX_ITER = 200


@dataclass(frozen=True)
class FairOdds:
    probabilities: list[float]
    margin: float
    method: str
    params: dict[str, float] = field(default_factory=dict)

    @property
    def fair_odds(self) -> list[float]:
        return [1.0 / p if p > 0 else math.inf for p in self.probabilities]


def _validate(odds: Sequence[float]) -> list[float]:
    values = [float(o) for o in odds]
    if len(values) < 2:
        raise ValueError("Il faut au moins deux issues pour retirer la marge")
    for o in values:
        if not math.isfinite(o) or o <= 1.0:
            raise ValueError(f"Cote décimale invalide : {o!r} (doit être > 1)")
    return values


def overround(odds: Sequence[float]) -> float:
    """Marge du bookmaker : somme(1/cote) - 1 (0.05 = 5 %)."""
    return sum(1.0 / o for o in _validate(odds)) - 1.0


def _bisect(func, lo: float, hi: float) -> float:
    """Racine de func sur [lo, hi] (func(lo) et func(hi) de signes opposés)."""
    f_lo = func(lo)
    for _ in range(_MAX_ITER):
        mid = (lo + hi) / 2.0
        f_mid = func(mid)
        if abs(f_mid) < _TOL or (hi - lo) / 2.0 < _TOL:
            return mid
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _multiplicative(inv: list[float]) -> tuple[list[float], dict[str, float]]:
    total = sum(inv)
    return [p / total for p in inv], {}


def _additive(inv: list[float]) -> tuple[list[float], dict[str, float]]:
    n = len(inv)
    excess = (sum(inv) - 1.0) / n
    probs = [p - excess for p in inv]
    if min(probs) <= 0:
        # Un outsider très coté deviendrait négatif : repli multiplicatif.
        return _multiplicative(inv)[0], {"fallback": 1.0}
    return probs, {}


def _power(inv: list[float]) -> tuple[list[float], dict[str, float]]:
    if abs(sum(inv) - 1.0) < _TOL:
        return list(inv), {"k": 1.0}

    def gap(k: float) -> float:
        return sum(p ** k for p in inv) - 1.0

    # sum(inv) > 1 -> k > 1 ; sum(inv) < 1 (cotes "boostées") -> k < 1
    lo, hi = (1.0, 50.0) if sum(inv) > 1.0 else (0.01, 1.0)
    k = _bisect(gap, lo, hi)
    return [p ** k for p in inv], {"k": k}


def _shin(inv: list[float]) -> tuple[list[float], dict[str, float]]:
    """Shin (1993), formule de Jullien & Salanié : z = part de parieurs initiés."""
    booksum = sum(inv)
    if booksum <= 1.0:
        return _multiplicative(inv)[0], {"z": 0.0}

    def probs_for(z: float) -> list[float]:
        return [
            (math.sqrt(z * z + 4.0 * (1.0 - z) * p * p / booksum) - z) / (2.0 * (1.0 - z))
            for p in inv
        ]

    def gap(z: float) -> float:
        return sum(probs_for(z)) - 1.0

    z = _bisect(gap, 0.0, 0.999)
    return probs_for(z), {"z": z}


_IMPL = {
    "multiplicative": _multiplicative,
    "additive": _additive,
    "power": _power,
    "shin": _shin,
}


def devig(odds: Sequence[float], method: str = DEFAULT_METHOD) -> FairOdds:
    """Probabilités équitables d'un marché complet (ex. 1X2 : [domicile, nul, extérieur])."""
    if method not in _IMPL:
        raise ValueError(f"Méthode inconnue : {method!r}. Choix : {', '.join(METHODS)}")
    values = _validate(odds)
    inv = [1.0 / o for o in values]
    probs, params = _IMPL[method](inv)
    return FairOdds(probabilities=probs, margin=sum(inv) - 1.0, method=method, params=params)


def devig_1x2(odds_home: float, odds_draw: float, odds_away: float,
              method: str = DEFAULT_METHOD) -> dict[str, float]:
    """Raccourci 1X2 au format des prédictions FasoBet : {'HOME','DRAW','AWAY'}."""
    fair = devig([odds_home, odds_draw, odds_away], method)
    home, draw, away = fair.probabilities
    return {"HOME": home, "DRAW": draw, "AWAY": away}


def expected_value(prob: float, odds: float) -> float:
    """Gain moyen pour 1 unité misée : p * cote - 1 (0.08 = +8 %)."""
    if not 0.0 <= prob <= 1.0:
        raise ValueError(f"Probabilité hors [0, 1] : {prob!r}")
    if odds <= 1.0:
        raise ValueError(f"Cote décimale invalide : {odds!r}")
    return prob * odds - 1.0


def find_value_bets(
    model_probs: Mapping[str, float],
    odds: Mapping[str, float],
    *,
    min_ev: float = 0.05,
    max_model_market_gap: float = 0.15,
    method: str = DEFAULT_METHOD,
) -> list[dict]:
    """
    Issues où le modèle voit de la valeur sur la cote réellement payée.

    - EV calculée sur la vraie cote (c'est elle qui paie).
    - Probabilité équitable du marché (sans marge) pour mesurer l'écart.
    - Un écart modèle/marché > max_model_market_gap est signalé `suspect` :
      le marché se trompe rarement de 15 points, c'est souvent le modèle
      (données manquantes, blessure non prise en compte...).
    """
    keys = [k for k in odds if k in model_probs]
    if len(keys) != len(odds):
        raise ValueError("model_probs doit couvrir toutes les issues du marché")
    fair = devig([odds[k] for k in keys], method)
    out = []
    for key, fair_p in zip(keys, fair.probabilities):
        p = float(model_probs[key])
        ev = expected_value(p, odds[key])
        if ev < min_ev:
            continue
        gap = p - fair_p
        out.append({
            "outcome": key,
            "odds": float(odds[key]),
            "model_prob": round(p, 4),
            "fair_prob": round(fair_p, 4),
            "edge_vs_fair": round(gap, 4),
            "ev": round(ev, 4),
            "suspect": gap > max_model_market_gap,
        })
    return sorted(out, key=lambda b: b["ev"], reverse=True)


def compare_methods(odds: Iterable[float]) -> dict[str, list[float]]:
    """Probabilités des 4 méthodes, pour l'audit et l'affichage admin."""
    values = list(odds)
    return {m: [round(p, 4) for p in devig(values, m).probabilities] for m in METHODS}
