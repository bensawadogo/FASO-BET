/**
 * Coupon combiné stocké côté client (localStorage).
 * Chaque changement émet l'événement window "coupon-updated",
 * écouté par CouponDrawer et la page /coupon.
 */
export interface CouponMatch {
  id: string;
  homeTeam: string;
  awayTeam: string;
  competition: string;
  prediction: string;
  odds: number;
}

const STORAGE_KEY = "fasobet_coupon";
export const COUPON_EVENT = "coupon-updated";

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function isCouponMatch(value: unknown): value is CouponMatch {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.id === "string" &&
    typeof v.homeTeam === "string" &&
    typeof v.awayTeam === "string" &&
    typeof v.prediction === "string" &&
    typeof v.odds === "number" &&
    Number.isFinite(v.odds)
  );
}

function read(): CouponMatch[] {
  if (!isBrowser()) return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(isCouponMatch)
      .map((m) => ({ ...m, competition: typeof m.competition === "string" ? m.competition : "" }));
  } catch {
    return [];
  }
}

function write(legs: CouponMatch[]): void {
  if (!isBrowser()) return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(legs));
  } catch {
    // quota plein ou navigation privée : on garde l'état en mémoire de l'événement
  }
  window.dispatchEvent(new CustomEvent(COUPON_EVENT, { detail: legs }));
}

export const couponStore = {
  get(): CouponMatch[] {
    return read();
  },

  /** Ajoute un match ; si le match est déjà présent, la sélection est remplacée. */
  add(leg: CouponMatch): void {
    const legs = read().filter((m) => m.id !== leg.id);
    legs.push({ ...leg, odds: leg.odds > 1 ? leg.odds : 1 });
    write(legs);
  },

  remove(id: string): void {
    write(read().filter((m) => m.id !== id));
  },

  clear(): void {
    write([]);
  },

  has(id: string): boolean {
    return read().some((m) => m.id === id);
  },

  /** Cote totale du combiné (produit des cotes), 1 si vide. */
  totalOdds(legs: CouponMatch[] = read()): number {
    return legs.reduce((acc, leg) => acc * leg.odds, 1);
  },
};
