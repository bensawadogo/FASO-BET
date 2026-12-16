/**
 * Drapeaux des sélections nationales via flagcdn.com.
 * Clés : nom normalisé (minuscules, sans accents). Valeurs : code ISO 3166-1 alpha-2
 * (ou sous-code flagcdn pour les nations britanniques).
 */
export const COUNTRY_FLAGS: Record<string, string> = {
  // Afrique
  "burkina faso": "bf", "cote d'ivoire": "ci", "ivory coast": "ci", "senegal": "sn",
  "mali": "ml", "niger": "ne", "ghana": "gh", "togo": "tg", "benin": "bj",
  "guinea": "gn", "guinee": "gn", "nigeria": "ng", "cameroon": "cm", "cameroun": "cm",
  "morocco": "ma", "maroc": "ma", "algeria": "dz", "algerie": "dz", "tunisia": "tn", "tunisie": "tn",
  "egypt": "eg", "egypte": "eg", "south africa": "za", "afrique du sud": "za",
  "dr congo": "cd", "rd congo": "cd", "congo dr": "cd", "congo": "cg",
  "cape verde": "cv", "cap-vert": "cv", "cap vert": "cv", "gabon": "ga", "zambia": "zm",
  "angola": "ao", "mauritania": "mr", "mauritanie": "mr", "gambia": "gm", "gambie": "gm",
  "guinea-bissau": "gw", "equatorial guinea": "gq", "kenya": "ke", "uganda": "ug",
  "tanzania": "tz", "ethiopia": "et", "sudan": "sd", "libya": "ly", "libye": "ly",
  "zimbabwe": "zw", "mozambique": "mz", "madagascar": "mg", "namibia": "na", "comoros": "km",
  // Europe
  "france": "fr", "spain": "es", "espagne": "es", "portugal": "pt", "germany": "de",
  "allemagne": "de", "italy": "it", "italie": "it", "england": "gb-eng", "angleterre": "gb-eng",
  "scotland": "gb-sct", "ecosse": "gb-sct", "wales": "gb-wls", "pays de galles": "gb-wls",
  "northern ireland": "gb-nir", "netherlands": "nl", "pays-bas": "nl", "belgium": "be",
  "belgique": "be", "switzerland": "ch", "suisse": "ch", "austria": "at", "autriche": "at",
  "croatia": "hr", "croatie": "hr", "serbia": "rs", "denmark": "dk", "danemark": "dk",
  "sweden": "se", "suede": "se", "norway": "no", "norvege": "no", "poland": "pl", "pologne": "pl",
  "czech republic": "cz", "czechia": "cz", "republique tcheque": "cz", "turkey": "tr",
  "turquie": "tr", "ukraine": "ua", "greece": "gr", "grece": "gr", "hungary": "hu",
  "romania": "ro", "slovakia": "sk", "slovenia": "si", "ireland": "ie", "irlande": "ie",
  "albania": "al", "bosnia and herzegovina": "ba", "georgia": "ge", "iceland": "is", "finland": "fi",
  // Amériques
  "mexico": "mx", "mexique": "mx", "usa": "us", "united states": "us", "etats-unis": "us",
  "canada": "ca", "brazil": "br", "bresil": "br", "argentina": "ar", "argentine": "ar",
  "uruguay": "uy", "colombia": "co", "colombie": "co", "ecuador": "ec", "equateur": "ec",
  "paraguay": "py", "peru": "pe", "perou": "pe", "chile": "cl", "chili": "cl",
  "venezuela": "ve", "bolivia": "bo", "panama": "pa", "costa rica": "cr", "jamaica": "jm",
  "haiti": "ht", "curacao": "cw", "honduras": "hn",
  // Asie / Océanie
  "japan": "jp", "japon": "jp", "south korea": "kr", "korea republic": "kr", "coree du sud": "kr",
  "iran": "ir", "saudi arabia": "sa", "arabie saoudite": "sa", "qatar": "qa", "iraq": "iq",
  "irak": "iq", "jordan": "jo", "jordanie": "jo", "australia": "au", "australie": "au",
  "new zealand": "nz", "nouvelle-zelande": "nz", "uzbekistan": "uz", "ouzbekistan": "uz",
  "united arab emirates": "ae", "china": "cn", "chine": "cn",
};

function normalizeCountry(name: string): string {
  return name
    .toLowerCase()
    .trim()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[’`]/g, "'")
    .replace(/\s+/g, " ");
}

export function getCountryCode(teamName: string): string | null {
  if (!teamName) return null;
  return COUNTRY_FLAGS[normalizeCountry(teamName)] ?? null;
}

/** URL du drapeau si l'équipe est une sélection nationale connue, sinon null. */
export function getFlagUrl(teamName: string, width: 40 | 80 | 160 = 80): string | null {
  const code = getCountryCode(teamName);
  return code ? `https://flagcdn.com/w${width}/${code}.png` : null;
}
