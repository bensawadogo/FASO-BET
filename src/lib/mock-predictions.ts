/**
 * Données de démonstration utilisées quand l'API Django est indisponible.
 */
export interface BankrollSummary {
  bankroll_initial: number;
  bankroll_current: number;
  currency: string;
  stake_default: number;
  roi: number;
  total_predictions: number;
  correct_predictions: number;
}

/** Bankroll de démo (valeurs fixes pour éviter les écarts serveur/client à l'hydratation). */
export function generateMockBankroll(): BankrollSummary {
  const bankroll_initial = 50_000;
  const bankroll_current = 54_000;
  return {
    bankroll_initial,
    bankroll_current,
    currency: "XOF",
    stake_default: 1_000,
    roi: Math.round(((bankroll_current - bankroll_initial) / bankroll_initial) * 1000) / 10,
    total_predictions: 42,
    correct_predictions: 25,
  };
}
