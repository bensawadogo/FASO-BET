/**
 * Charge la méthodologie de prédiction (src/skills/football-prediction.md).
 * Server-only : utilise `fs`. Repris de l'ancienne version de anthropic.ts.
 */
import { readFileSync } from "fs";
import { join } from "path";

const FALLBACK_SKILL = "Suivre la méthodologie Poisson, score composite et value bet.";

let cached: string | null = null;

export function loadFootballSkill(): string {
  if (cached !== null) return cached;
  try {
    const path = join(process.cwd(), "src", "skills", "football-prediction.md");
    cached = readFileSync(path, "utf-8");
  } catch {
    cached = FALLBACK_SKILL;
  }
  return cached;
}
