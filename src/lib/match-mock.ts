/**
 * Détail de match de démonstration (fallback quand FastAPI ne répond pas,
 * et pour les identifiants "match_demo_*").
 */
export type AgentName = "collector" | "statistician" | "strategist";

export interface MatchAgentInsight {
  agent: AgentName;
  title: string;
  text: string;
}

export interface MatchH2HRow {
  match: string;
  score: string;
  date: string;
  winner?: "home" | "away" | "draw";
}

export interface MatchDetail {
  match_id: string;
  home: string;
  away: string;
  competition: string;
  /** Date ISO 8601 */
  date: string;
  venue: string;
  prediction: string;
  /** Cote réelle de l'issue prédite, si le bookmaker la fournit */
  odds?: number;
  /** 0-100 */
  confidence: number;
  stability: string;
  volatility: string;
  risk: string;
  /** Probabilités en pourcentage (0-100) */
  prob_home: number;
  prob_draw: number;
  prob_away: number;
  reasons: string[];
  agent_insights: MatchAgentInsight[];
  h2h: MatchH2HRow[];
}

interface DemoFixture {
  home: string;
  away: string;
  competition: string;
  venue: string;
}

const DEMO_FIXTURES: DemoFixture[] = [
  { home: "Burkina Faso", away: "Côte d'Ivoire", competition: "Amical international", venue: "Stade du 4 Août, Ouagadougou" },
  { home: "Senegal", away: "Morocco", competition: "Amical international", venue: "Stade Abdoulaye Wade, Diamniadio" },
  { home: "ASFA Yennenga", away: "Rail Club du Kadiogo", competition: "Ligue 1 Burkina Faso", venue: "Stade Municipal, Ouagadougou" },
];

/** Hash déterministe (même id → mêmes données côté serveur et client). */
function hashId(id: string): number {
  let h = 0;
  for (let i = 0; i < id.length; i++) {
    h = (h * 31 + id.charCodeAt(i)) >>> 0;
  }
  return h;
}

export function getMockMatchDetail(matchId: string): MatchDetail {
  const seed = hashId(matchId);
  const fixture = DEMO_FIXTURES[seed % DEMO_FIXTURES.length];

  const probHome = 40 + (seed % 16); // 40-55
  const probDraw = 22 + (seed % 9); // 22-30
  const probAway = 100 - probHome - probDraw;
  const confidence = Math.max(probHome, probAway) + 15;

  return {
    match_id: matchId,
    home: fixture.home,
    away: fixture.away,
    competition: fixture.competition,
    date: "2026-06-20T18:00:00Z",
    venue: fixture.venue,
    prediction: probHome >= probAway ? "HOME" : "AWAY",
    confidence,
    stability: "Élevée",
    volatility: "Faible",
    risk: "MODÉRÉ",
    prob_home: probHome,
    prob_draw: probDraw,
    prob_away: probAway,
    reasons: [
      `${fixture.home} reste sur une bonne dynamique à domicile.`,
      "Écart d'ELO favorable selon le modèle Poisson.",
      "Données de démonstration : l'analyse réelle s'affiche quand l'API répond.",
    ],
    agent_insights: [
      { agent: "collector", title: "COLLECTEUR", text: "Forme récente, compositions probables et historique chargés." },
      { agent: "statistician", title: "STATISTICIEN", text: `Modèle Poisson : ${probHome}% / ${probDraw}% / ${probAway}%.` },
      { agent: "strategist", title: "STRATÈGE", text: "Mise prudente recommandée (Kelly fractionné)." },
    ],
    h2h: [],
  };
}
