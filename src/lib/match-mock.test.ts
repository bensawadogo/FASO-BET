import { describe, expect, it } from "vitest";
import { getMockMatchDetail } from "./match-mock";
import { generateMockBankroll } from "./mock-predictions";
import { routes } from "./routes";

describe("getMockMatchDetail", () => {
  it("is deterministic for a given id (no hydration mismatch)", () => {
    expect(getMockMatchDetail("match_demo_1")).toEqual(getMockMatchDetail("match_demo_1"));
  });

  it("returns probabilities summing to 100 and a valid date", () => {
    for (const id of ["match_demo_1", "match_demo_2", "42", "abc"]) {
      const d = getMockMatchDetail(id);
      expect(d.match_id).toBe(id);
      expect(d.prob_home + d.prob_draw + d.prob_away).toBe(100);
      expect(d.confidence).toBeLessThanOrEqual(100);
      expect(Number.isNaN(new Date(d.date).getTime())).toBe(false);
      expect(d.agent_insights.map((a) => a.agent)).toEqual(["collector", "statistician", "strategist"]);
    }
  });
});

describe("generateMockBankroll", () => {
  it("returns a consistent ROI in percent", () => {
    const b = generateMockBankroll();
    expect(b.roi).toBe(8);
    expect(b.correct_predictions).toBeLessThanOrEqual(b.total_predictions);
  });
});

describe("routes", () => {
  it("builds match detail URLs", () => {
    expect(routes.matchDetail("12")).toBe("/match/12");
    expect(routes.matchDetail(7)).toBe("/match/7");
    expect(routes.matchDetail("a b")).toBe("/match/a%20b");
  });
});
