/**
 * Pricing API types + client — powered by PackMagik scraper.
 */
const BACKEND_URL = "http://127.0.0.1:8765";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BACKEND_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!r.ok) throw new Error(`${r.status}: ${await r.text().catch(() => r.statusText)}`);
  return r.json() as Promise<T>;
}

// ---- Types ----

export interface PriceHistoryPoint {
  date: string;
  market: number | null;
  psa10: number | null;
  psa9: number | null;
  bgs10: number | null;
  cgc10: number | null;
  listings_removed: number | null;
}

export interface PackMagikCardData {
  unique_id: string;
  name: string;
  card_number: string;
  set_name: string;
  set_series: string | null;
  tcg: string;
  language: string;
  rarity: string | null;
  image_small: string | null;
  image_large: string | null;
  release_date: string | null;
  nickname: string | null;

  market: number | null;
  market_high: number | null;
  market_low: number | null;
  market_confidence: string | null;
  market_count: number | null;
  psa10: number | null;
  psa10_confidence: string | null;
  psa10_count: number | null;
  graded9: number | null;
  graded8: number | null;
  bgs10: number | null;
  cgc10: number | null;

  price_lp: number | null;
  price_mp: number | null;
  price_hp: number | null;
  price_dmg: number | null;

  change_7d_dollars: number | null;
  change_7d_percent: number | null;
  change_30d_dollars: number | null;
  change_30d_percent: number | null;
  change_90d_dollars: number | null;
  change_90d_percent: number | null;

  buy_label_raw: string | null;
  buy_label_psa10: string | null;
  buy_indicator_raw: number | null;
  buy_indicator_psa10: number | null;
  movement_index_raw: number | null;
  movement_index_psa10: number | null;
  volatility_score: number | null;
  breakout_score: number | null;
  liquidity_psa10: number | null;

  gradeable: string | null;
  gradeable_index: number | null;
  gradeable_label: string | null;
  gradeable_pros: string | null;
  gradeable_cons: string | null;

  pop10: number | null;
  pop9: number | null;
  pop8: number | null;
  graded_pop: number | null;

  pack_odds: number | null;
  cost_to_pull: number | null;

  ebay_listing_count: number | null;
  listings_removed: number | null;
  listings_new: number | null;

  buy_signal_breakdown: Record<string, any> | null;
  price_history: PriceHistoryPoint[] | null;
}

export interface SearchResultCard {
  unique_id: string;
  name: string;
  card_number: string;
  set_name: string;
  rarity: string | null;
  image_small: string | null;
  image_large: string | null;
  market: number | null;
  psa10: number | null;
  graded9: number | null;
  change_7d_dollars: number | null;
  change_7d_percent: number | null;
  buy_label_raw: string | null;
  buy_indicator_raw: number | null;
  gradeable_index: number | null;
}

// ---- API client ----

export const pricingApi = {
  search: (q: string, limit = 20) =>
    req<{ query: string; count: number; cards: SearchResultCard[] }>(
      `/pricing/search?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),
  cardDetail: (uid: string, refresh = false) =>
    req<PackMagikCardData>(`/pricing/card/${uid}${refresh ? "?refresh=true" : ""}`),
  cardPrices: (uid: string) =>
    req<{ unique_id: string; prices: Record<string, number> }>(`/pricing/card/${uid}/prices`),
  cardHistory: (uid: string) =>
    req<{ unique_id: string; history: PriceHistoryPoint[] }>(`/pricing/card/${uid}/history`),
  refresh: (uid: string) =>
    req<{ ok: boolean; unique_id: string; name: string }>(`/pricing/card/${uid}/refresh`, { method: "POST" }),
};
