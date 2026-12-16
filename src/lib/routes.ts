/**
 * Routes centralisées de l'application (évite les chaînes en dur dans les composants).
 */
export const routes = {
  home: () => "/",
  matchDetail: (id: string | number) => `/match/${encodeURIComponent(String(id))}`,
  coupon: () => "/coupon",
  history: () => "/history",
  bankroll: () => "/bankroll",
  premium: () => "/premium",
  profile: () => "/profile",
  login: () => "/login",
} as const;

export type Routes = typeof routes;
