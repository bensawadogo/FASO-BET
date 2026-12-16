import { beforeEach, describe, expect, it, vi } from "vitest";
import { couponStore, COUPON_EVENT, type CouponMatch } from "./coupon-store";

function installFakeWindow() {
  const data = new Map<string, string>();
  const target = new EventTarget();
  const fakeWindow = {
    localStorage: {
      getItem: (k: string) => data.get(k) ?? null,
      setItem: (k: string, v: string) => void data.set(k, v),
      removeItem: (k: string) => void data.delete(k),
    },
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  };
  vi.stubGlobal("window", fakeWindow);
  return { data, fakeWindow };
}

const leg = (id: string, odds = 2): CouponMatch => ({
  id,
  homeTeam: "Burkina Faso",
  awayTeam: "Mali",
  competition: "Amical",
  prediction: "HOME",
  odds,
});

describe("couponStore", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    installFakeWindow();
  });

  it("returns an empty coupon by default", () => {
    expect(couponStore.get()).toEqual([]);
  });

  it("adds, replaces and removes legs", () => {
    couponStore.add(leg("1", 2));
    couponStore.add(leg("2", 1.5));
    couponStore.add(leg("1", 3)); // replace selection of match 1
    expect(couponStore.get().map((l) => [l.id, l.odds])).toEqual([["2", 1.5], ["1", 3]]);
    expect(couponStore.has("1")).toBe(true);
    couponStore.remove("1");
    expect(couponStore.has("1")).toBe(false);
    couponStore.clear();
    expect(couponStore.get()).toEqual([]);
  });

  it("computes the combined odds", () => {
    couponStore.add(leg("1", 2));
    couponStore.add(leg("2", 1.5));
    expect(couponStore.totalOdds()).toBeCloseTo(3);
    expect(couponStore.totalOdds([])).toBe(1);
  });

  it("emits coupon-updated on every change", () => {
    const listener = vi.fn();
    window.addEventListener(COUPON_EVENT, listener);
    couponStore.add(leg("1"));
    couponStore.remove("1");
    couponStore.clear();
    expect(listener).toHaveBeenCalledTimes(3);
  });

  it("ignores corrupted storage", () => {
    const { data } = installFakeWindow();
    data.set("fasobet_coupon", "{not json");
    expect(couponStore.get()).toEqual([]);
    data.set("fasobet_coupon", JSON.stringify([{ id: 1 }, leg("ok")]));
    expect(couponStore.get().map((l) => l.id)).toEqual(["ok"]);
  });

  it("is a no-op on the server", () => {
    vi.unstubAllGlobals();
    expect(couponStore.get()).toEqual([]);
    expect(() => couponStore.add(leg("x"))).not.toThrow();
  });
});
