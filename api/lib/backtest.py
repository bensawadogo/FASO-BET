"""
Backtest walk-forward — bloc 5 de la logique métier FasoBet.

Rejoue des prédictions passées jour par jour, avec les mêmes règles de mise
que la production (api.lib.bankroll.allocate_stakes : Kelly 1/4, plafonds,
stop-loss), et mesure ce qu'elles auraient rapporté.

Inspirations :
- sports-betting (G. Douzas) : backtest sur fenêtres temporelles, ROI,
  yield, nombre de paris, bankroll finale.
- Pratique des parieurs pros : CLV (closing line value, battre la cote de
  clôture) est le meilleur indicateur à long terme ; Brier score et
  log-loss mesurent la qualité des probabilités, indépendamment des mises.

Pas de fuite d'information : chaque journée n'utilise que les probabilités
et cotes connues avant les matchs, puis la bankroll est mise à jour avec
les résultats de la journée avant de passer à la suivante.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from api.lib.bankroll import DEFAULT_LIMITS, BetCandidate, RiskLimits, allocate_stakes

OUTCOMES = ("HOME", "DRAW", "AWAY")


@dataclass(frozen=True)
class MatchRecord:
    day: date
    match_id: str
    probs: dict[str, float]                 # probabilités du modèle, HOME/DRAW/AWAY
    odds: dict[str, Optional[float]]        # cotes prises au moment du pari
    result: str                             # HOME, DRAW ou AWAY
    closing_odds: Optional[dict[str, float]] = None
    label: str = ""


@dataclass
class BacktestReport:
    start_bankroll: float
    final_bankroll: float
    n_matches: int
    n_bets: int
    n_won: int
    staked: float
    profit: float
    max_drawdown: float
    brier: float
    log_loss: float
    avg_clv: Optional[float]
    skipped_no_odds: int
    bets: list[dict] = field(default_factory=list)
    calibration: list[dict] = field(default_factory=list)

    @property
    def roi(self) -> float:
        """Rendement sur la bankroll de départ (%)."""
        return 100.0 * self.profit / self.start_bankroll if self.start_bankroll else 0.0

    @property
    def yield_pct(self) -> float:
        """Profit / total misé (%)."""
        return 100.0 * self.profit / self.staked if self.staked else 0.0

    @property
    def hit_rate(self) -> float:
        return 100.0 * self.n_won / self.n_bets if self.n_bets else 0.0

    def summary(self) -> dict:
        return {
            "matchs": self.n_matches,
            "paris": self.n_bets,
            "gagnés": self.n_won,
            "taux_réussite_%": round(self.hit_rate, 2),
            "misé": round(self.staked),
            "profit": round(self.profit),
            "roi_%": round(self.roi, 2),
            "yield_%": round(self.yield_pct, 2),
            "bankroll_finale": round(self.final_bankroll),
            "drawdown_max_%": round(100 * self.max_drawdown, 2),
            "brier": round(self.brier, 4),
            "log_loss": round(self.log_loss, 4),
            "clv_moyen_%": None if self.avg_clv is None else round(100 * self.avg_clv, 2),
            "sans_cotes": self.skipped_no_odds,
        }


def brier_score(probs: dict[str, float], result: str) -> float:
    """Brier multiclasse : somme des (p - issue)^2, 0 = parfait, 2 = pire."""
    return sum((probs.get(k, 0.0) - (1.0 if k == result else 0.0)) ** 2 for k in OUTCOMES)


def log_loss(probs: dict[str, float], result: str, eps: float = 1e-12) -> float:
    return -math.log(max(eps, probs.get(result, 0.0)))


def calibration_table(records: Iterable[MatchRecord], bins: int = 10) -> list[dict]:
    """Par tranche de probabilité annoncée : fréquence réellement observée."""
    buckets = [[0, 0.0, 0] for _ in range(bins)]  # n, somme p, réussites
    for r in records:
        for k in OUTCOMES:
            p = r.probs.get(k)
            if p is None:
                continue
            i = min(bins - 1, int(p * bins))
            buckets[i][0] += 1
            buckets[i][1] += p
            buckets[i][2] += 1 if r.result == k else 0
    out = []
    for i, (n, sp, hits) in enumerate(buckets):
        if n:
            out.append({"tranche": f"{i * 100 // bins}-{(i + 1) * 100 // bins}%", "n": n,
                        "annoncé": round(sp / n, 4), "observé": round(hits / n, 4)})
    return out


def run_backtest(
    records: Iterable[MatchRecord],
    start_bankroll: float = 100_000.0,
    *,
    limits: RiskLimits = DEFAULT_LIMITS,
) -> BacktestReport:
    """Rejoue les journées dans l'ordre chronologique."""
    by_day: "OrderedDict[date, list[MatchRecord]]" = OrderedDict()
    all_records = sorted(records, key=lambda r: (r.day, r.match_id))
    for r in all_records:
        if r.result not in OUTCOMES:
            raise ValueError(f"Résultat inconnu pour {r.match_id}: {r.result!r}")
        by_day.setdefault(r.day, []).append(r)

    bankroll = start_bankroll
    peak = bankroll
    max_dd = 0.0
    staked = profit = 0.0
    n_bets = n_won = skipped = 0
    clv_values: list[float] = []
    bets: list[dict] = []

    for day, day_records in by_day.items():
        candidates = []
        index = {}
        for r in day_records:
            pick = max(OUTCOMES, key=lambda k: r.probs.get(k, 0.0))
            odds = r.odds.get(pick)
            if odds is None:
                skipped += 1
            cid = f"{r.match_id}:{pick}"
            index[cid] = (r, pick)
            candidates.append(BetCandidate(id=cid, prob=r.probs.get(pick, 0.0), odds=odds,
                                           label=r.label or r.match_id))
        rows = allocate_stakes(candidates, bankroll, limits=limits)

        day_pnl = 0.0
        for row in rows:
            if not row["stake"]:
                continue
            r, pick = index[row["id"]]
            odds = float(row["odds"])
            won = r.result == pick
            pnl = row["stake"] * (odds - 1.0) if won else -row["stake"]
            day_pnl += pnl
            staked += row["stake"]
            n_bets += 1
            n_won += int(won)
            clv = None
            if r.closing_odds and r.closing_odds.get(pick):
                clv = odds / float(r.closing_odds[pick]) - 1.0
                clv_values.append(clv)
            bets.append({"jour": day.isoformat(), "match": r.label or r.match_id, "pari": pick,
                         "cote": odds, "mise": row["stake"], "gagné": won,
                         "résultat": round(pnl), "clv": None if clv is None else round(clv, 4)})

        bankroll += day_pnl
        profit += day_pnl
        peak = max(peak, bankroll)
        if peak > 0:
            max_dd = max(max_dd, (peak - bankroll) / peak)

    n = len(all_records)
    return BacktestReport(
        start_bankroll=start_bankroll,
        final_bankroll=bankroll,
        n_matches=n,
        n_bets=n_bets,
        n_won=n_won,
        staked=staked,
        profit=profit,
        max_drawdown=max_dd,
        brier=sum(brier_score(r.probs, r.result) for r in all_records) / n if n else 0.0,
        log_loss=sum(log_loss(r.probs, r.result) for r in all_records) / n if n else 0.0,
        avg_clv=sum(clv_values) / len(clv_values) if clv_values else None,
        skipped_no_odds=skipped,
        bets=bets,
        calibration=calibration_table(all_records),
    )
