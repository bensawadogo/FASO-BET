import { describe, expect, it } from "vitest";
import { getCountryCode, getFlagUrl } from "./country-flags";

describe("country-flags", () => {
  it("maps national teams in English and French, with or without accents", () => {
    expect(getCountryCode("Burkina Faso")).toBe("bf");
    expect(getCountryCode("Côte d'Ivoire")).toBe("ci");
    expect(getCountryCode("Ivory Coast")).toBe("ci");
    expect(getCountryCode("  SÉNÉGAL ")).toBe("sn");
    expect(getCountryCode("England")).toBe("gb-eng");
  });

  it("covers every team of the WC 2026 seed fixtures", () => {
    const teams = [
      "Mexico", "South Africa", "Argentina", "Algeria", "Brazil", "Morocco", "Ghana", "Croatia",
      "Egypt", "New Zealand", "Senegal", "Norway", "Ivory Coast", "Curacao", "Spain", "Cape Verde",
      "France", "Belgium", "Sweden", "Tunisia", "Portugal", "DR Congo", "Germany", "Scotland",
      "Austria", "South Korea", "Japan", "Netherlands", "Ecuador", "England", "Colombia", "Iran",
      "Saudi Arabia", "Iraq", "Jordan", "Haiti", "Czech Republic", "Turkey",
    ];
    expect(teams.filter((t) => getCountryCode(t) === null)).toEqual([]);
  });

  it("returns null for clubs so the logo lookup can continue", () => {
    expect(getFlagUrl("ASFA Yennenga")).toBeNull();
    expect(getFlagUrl("PSG")).toBeNull();
    expect(getFlagUrl("")).toBeNull();
  });

  it("builds flagcdn URLs", () => {
    expect(getFlagUrl("Mali")).toBe("https://flagcdn.com/w80/ml.png");
    expect(getFlagUrl("Mali", 40)).toBe("https://flagcdn.com/w40/ml.png");
  });
});
