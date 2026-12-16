"""
Bankroll et risque — bloc 3 de la logique métier FasoBet.

Inspirations :
- flumine (betcode-org) : contrôles de risque avant chaque mise
  (exposition maximale, nombre d'ordres, arrêt automatique).
- Kelly fractionné multi-paris : quand plusieurs paris tombent le même
  jour, la somme des fractions Kelly individuelles surexpose la bankroll ;
  on les réduit proportionnellement sous un plafond d'exposition.
- Kelly sur combinés : probabilité = produit des jambes (supposées
  indépendantes), donc variance très forte -> fraction et plafond plus bas.

Règle choisie par Ben (16/12/2026) : sans vraies cotes du bookmaker,
aucune mise n'est recommandée ; la prédiction reste affichée.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

from api.lib.odds import expected_value

NO_ODDS_REASON = "Cotes du bookmaker indisponibles : pas de mise recommandée"


@dataclass(frozen=True)
class RiskLimits:
    kelly_multiplier: float = 0.25        # 1/4 Kelly sur un pari simple
    max_stake_fraction: float = 0.05      # jamais plus de 5 % sur un pari
    max_daily_exposure: float = 0.15      # total misé par jour <= 15 % de la bankroll
    max_bets_per_day: int = 5
    daily_stop_loss: float = 0.10         # arrêt si -10 % sur la journée
    min_ev: float = 0.02                  # EV minimale (+2 %)
    min_odds: float = 1.30                # en dessous, le gain ne paie pas le risque
    max_odds: float = 10.0                # au-dessus, le modèle est trop peu fiable
    min_stake: int = 100                  # FCFA
    stake_step: int = 100                 # mises arrondies à 100 FCFA
    combo_kelly_multiplier: float = 0.125 # 1/8 Kelly sur un combiné
    combo_max_fraction: float = 0.01      # 1 % maximum sur un combiné
    combo_max_legs: int = 4


DEFAULT_LIMITS = RiskLimits()


def has_real_odds(*odds: Optional[float]) -> bool:
    """Vrai si toutes les cotes sont fournies et valides (décimales > 1)."""
    if not odds:
        return False
    for o in odds:
        try:
            value = float(o)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return False
        if not math.isfinite(value) or value <= 1.0:
            return False
    return True


def no_odds_recommendation(currency: str = "FCFA") -> dict:
    """Recommandation vide, même forme que ml.kelly.stake_recommendation."""
    return {
        "recommended_stake": 0,
        "fraction_bankroll": 0,
        "edge": 0,
        "implied_prob": None,
        "kelly_full": 0,
        "currency": currency,
        "odds_available": False,
        "reason": NO_ODDS_REASON,
    }


def kelly_fraction(prob: float, odds: float, multiplier: float) -> float:
    """Fraction Kelly fractionnée, 0 si la valeur attendue est négative."""
    b = odds - 1.0
    if b <= 0 or not 0.0 <= prob <= 1.0:
        return 0.0
    full = (b * prob - (1.0 - prob)) / b
    return max(0.0, full * multiplier)


def round_stake(amount: float, limits: RiskLimits = DEFAULT_LIMITS) -> int:
    """Arrondi vers le bas au pas (100 FCFA) ; 0 si sous la mise minimale."""
    # 1e-6 absorbe les erreurs d'arrondi des flottants (4999.999... -> 5000)
    stake = int((amount + 1e-6) // limits.stake_step) * limits.stake_step
    return stake if stake >= limits.min_stake else 0


def daily_stop_triggered(pnl_today: float, bankroll_start_of_day: float,
                         limits: RiskLimits = DEFAULT_LIMITS) -> bool:
    """Vrai si la perte du jour atteint le stop-loss."""
    if bankroll_start_of_day <= 0:
        return True
    return pnl_today <= -limits.daily_stop_loss * bankroll_start_of_day


@dataclass(frozen=True)
class BetCandidate:
    id: str
    prob: float
    odds: Optional[float]
    label: str = ""


def allocate_stakes(
    candidates: Iterable[BetCandidate],
    bankroll: float,
    *,
    limits: RiskLimits = DEFAULT_LIMITS,
    pnl_today: float = 0.0,
    already_staked_today: float = 0.0,
) -> list[dict]:
    """
    Répartit les mises d'une journée sous les limites de risque.

    1. Filtre : vraies cotes, cotes dans [min_odds, max_odds], EV >= min_ev.
    2. Classe par EV décroissante, garde les max_bets_per_day meilleurs.
    3. Kelly fractionné par pari, plafonné à max_stake_fraction.
    4. Si la somme dépasse le budget du jour (max_daily_exposure moins ce qui
       est déjà misé), toutes les mises sont réduites dans la même proportion.
    5. Arrondi à 100 FCFA, mises < 100 FCFA abandonnées.
    Chaque candidat reçoit une ligne avec stake et, si refusé, la raison.
    """
    rows: list[dict] = []
    eligible: list[tuple[BetCandidate, float, float]] = []

    stopped = daily_stop_triggered(pnl_today, bankroll - pnl_today, limits)

    for c in candidates:
        row = {"id": c.id, "label": c.label, "odds": c.odds, "prob": round(c.prob, 4),
               "ev": None, "stake": 0, "fraction": 0.0, "reason": None}
        rows.append(row)
        if not has_real_odds(c.odds):
            row["reason"] = NO_ODDS_REASON
            continue
        odds = float(c.odds)  # type: ignore[arg-type]
        ev = expected_value(c.prob, odds)
        row["ev"] = round(ev, 4)
        if stopped:
            row["reason"] = "Stop-loss du jour atteint"
        elif odds < limits.min_odds:
            row["reason"] = f"Cote trop basse (< {limits.min_odds})"
        elif odds > limits.max_odds:
            row["reason"] = f"Cote trop haute (> {limits.max_odds})"
        elif ev < limits.min_ev:
            row["reason"] = "Valeur attendue insuffisante"
        else:
            frac = min(kelly_fraction(c.prob, odds, limits.kelly_multiplier),
                       limits.max_stake_fraction)
            eligible.append((c, ev, frac))

    eligible.sort(key=lambda t: t[1], reverse=True)
    kept = eligible[: limits.max_bets_per_day]
    for c, _, _ in eligible[limits.max_bets_per_day:]:
        _row(rows, c.id)["reason"] = f"Limite de {limits.max_bets_per_day} paris par jour"

    budget = max(0.0, limits.max_daily_exposure * bankroll - already_staked_today)
    wanted = sum(frac for _, _, frac in kept) * bankroll
    scale = min(1.0, budget / wanted) if wanted > 0 else 0.0

    for c, _, frac in kept:
        row = _row(rows, c.id)
        stake = round_stake(frac * bankroll * scale, limits)
        row["stake"] = stake
        row["fraction"] = round(stake / bankroll * 100, 2) if bankroll > 0 else 0.0
        if stake == 0:
            row["reason"] = ("Budget du jour épuisé" if budget <= 0
                             else "Mise inférieure au minimum (100 FCFA)")
        elif scale < 1.0:
            row["reason"] = "Réduite pour respecter le plafond d'exposition du jour"
    return rows


def _row(rows: list[dict], cid: str) -> dict:
    return next(r for r in rows if r["id"] == cid)


def combo_recommendation(
    legs: Sequence[BetCandidate],
    bankroll: float,
    *,
    limits: RiskLimits = DEFAULT_LIMITS,
) -> dict:
    """
    Mise sur un combiné (coupon). Les jambes sont supposées indépendantes :
    p = produit des p, cote = produit des cotes. 1/8 Kelly, plafond 1 %.
    Refus si une jambe n'a pas de vraies cotes ou a une EV négative
    (une mauvaise jambe détruit la valeur du combiné).
    """
    if not legs:
        return {"stake": 0, "reason": "Combiné vide"}
    if len(legs) > limits.combo_max_legs:
        return {"stake": 0, "reason": f"Plus de {limits.combo_max_legs} matchs : trop risqué"}
    for leg in legs:
        if not has_real_odds(leg.odds):
            return {"stake": 0, "reason": NO_ODDS_REASON}
        if expected_value(leg.prob, float(leg.odds)) < 0:  # type: ignore[arg-type]
            return {"stake": 0, "reason": f"Valeur négative sur {leg.label or leg.id}"}

    prob = math.prod(leg.prob for leg in legs)
    odds = math.prod(float(leg.odds) for leg in legs)  # type: ignore[arg-type]
    ev = expected_value(prob, odds)
    frac = min(kelly_fraction(prob, odds, limits.combo_kelly_multiplier), limits.combo_max_fraction)
    stake = round_stake(frac * bankroll, limits)
    return {
        "stake": stake,
        "combined_odds": round(odds, 2),
        "combined_prob": round(prob, 4),
        "ev": round(ev, 4),
        "fraction": round(stake / bankroll * 100, 2) if bankroll > 0 else 0.0,
        "reason": None if stake else "Valeur ou bankroll insuffisante pour un combiné",
    }
