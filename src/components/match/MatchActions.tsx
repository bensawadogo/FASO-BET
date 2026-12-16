'use client'

import { couponStore } from '@/lib/coupon-store'

interface MatchActionsProps {
  matchId: string
  homeTeam: string
  awayTeam: string
  league: string
  prediction: string
  odds?: number
}

export function MatchActions({ matchId, homeTeam, awayTeam, league, prediction, odds }: MatchActionsProps) {
  // Sans vraie cote, pas d'ajout au coupon : la cote combinée serait fausse.
  const hasOdds = typeof odds === 'number' && odds > 1

  const handleAdd = () => {
    if (!hasOdds) return
    couponStore.add({
      id: matchId,
      homeTeam,
      awayTeam,
      competition: league,
      prediction,
      odds,
    })
  }

  return (
    <button
      type="button"
      onClick={handleAdd}
      disabled={!hasOdds}
      className="w-full py-4 bg-amber-500 text-black font-bold rounded-xl text-lg tracking-wide active:scale-95 transition-transform disabled:opacity-40 disabled:active:scale-100"
    >
      {hasOdds ? 'AJOUTER AU COUPON' : 'COTES INDISPONIBLES'}
    </button>
  )
}
