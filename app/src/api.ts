/**
 * Backend HTTP client.
 *
 * The Python backend runs at http://127.0.0.1:8765 and is spawned by the
 * Tauri shell on app launch. All calls funnel through `request()` so we
 * have one place to change base URL, error handling, etc.
 */

const BACKEND_URL = "http://127.0.0.1:8765";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BACKEND_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!r.ok) {
    const text = await r.text().catch(() => "");
    throw new Error(`backend ${r.status}: ${text || r.statusText}`);
  }
  return r.json() as Promise<T>;
}

// ---------- Types matching backend responses ----------

export interface Health {
  ok: boolean;
  version: string;
  ledger_db: string;
  wiki_dir: string;
}

export interface SubsystemOk {
  ok: true;
  [k: string]: unknown;
}
export interface SubsystemErr {
  ok: false;
  error: string;
  [k: string]: unknown;
}
export type Subsystem = SubsystemOk | SubsystemErr;

export interface SystemStatus {
  backend: { ok: true; version: string };
  ledger:
    | { ok: true; schema_version: number; counts: Record<string, number> }
    | SubsystemErr;
  wiki:
    | { ok: true; page_counts: Record<string, number> }
    | SubsystemErr;
  scheduler:
    | { ok: true; running: boolean; jobs: SchedulerJob[] }
    | SubsystemErr;
  ollama:
    | {
        ok: true;
        host: string;
        configured_model: string;
        configured_model_present: boolean;
        available_models: string[];
      }
    | (SubsystemErr & { configured_model?: string });
}

export interface SchedulerJob {
  id: string;
  name: string;
  trigger: string;
  next_run: string | null;
}

export interface LlmEchoResponse {
  ok: boolean;
  model: string;
  response?: string;
  error?: string;
}

// ---------- Endpoints ----------

export const api = {
  health: () => request<Health>("/health"),
  systemStatus: () => request<SystemStatus>("/system/status"),
  llmEcho: (prompt: string) =>
    request<LlmEchoResponse>("/llm/echo", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
  runJob: (jobId: string) =>
    request<{ ok: boolean; job_id: string }>(`/scheduler/run/${jobId}`, {
      method: "POST",
    }),

  // ---- Purchases
  listPurchases: (params?: { kind?: string; vendor?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.kind) q.set("kind", params.kind);
    if (params?.vendor) q.set("vendor", params.vendor);
    if (params?.limit) q.set("limit", String(params.limit));
    const qs = q.toString();
    return request<Purchase[]>(`/purchases${qs ? `?${qs}` : ""}`);
  },
  createPurchase: (body: PurchaseCreateBody) =>
    request<{ id: number; total_cost_cents: number; inventory_ids_created: number[]; wiki_pages: string[] }>(
      "/purchases",
      { method: "POST", body: JSON.stringify(body) },
    ),
  purchaseTotals: () =>
    request<{
      total_cents: number;
      month_to_date_cents: number;
      by_kind: { kind: string; total_cents: number; count: number }[];
    }>("/purchases/summary/totals"),

  // ---- Inventory
  listInventory: (params?: { state?: InventoryState; kind?: InventoryKind }) => {
    const q = new URLSearchParams();
    if (params?.state) q.set("state", params.state);
    if (params?.kind) q.set("kind", params.kind);
    const qs = q.toString();
    return request<InventoryItem[]>(`/inventory${qs ? `?${qs}` : ""}`);
  },
  updateInventoryState: (id: number, new_state: InventoryState, note?: string) =>
    request<InventoryItem>(`/inventory/${id}/state`, {
      method: "PATCH",
      body: JSON.stringify({ new_state, note }),
    }),

  // ---- Opens / Pulls
  openSealed: (body: OpenSealedBody) =>
    request<{ ok: boolean; pull_ids: number[]; card_inventory_ids: number[] }>(
      "/opens",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listPulls: (params?: { source_id?: number; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.source_id) q.set("source_id", String(params.source_id));
    if (params?.limit) q.set("limit", String(params.limit));
    const qs = q.toString();
    return request<Pull[]>(`/pulls${qs ? `?${qs}` : ""}`);
  },
  pullsSummary: () =>
    request<{ count: number; total_estimated_cents: number }>("/pulls/summary"),

  // ---- Sales
  createSale: (body: SaleCreateBody) =>
    request<{ id: number; net_cents: number; occurred_at: string }>(
      "/sales",
      { method: "POST", body: JSON.stringify(body) },
    ),
  salesSummary: () =>
    request<{
      count: number;
      total_net_cents: number;
      month_to_date_net_cents: number;
    }>("/sales/summary"),
};

export { BACKEND_URL };


// ---------- Domain types (mirror backend pydantic) ----------

export type ProductKind =
  | "booster_box" | "etb" | "booster_bundle" | "single_pack"
  | "single_card" | "sealed_other" | "grading_fee" | "shipping" | "other";

export const PRODUCT_KINDS: { value: ProductKind; label: string }[] = [
  { value: "booster_box",    label: "Booster box" },
  { value: "etb",            label: "Elite Trainer Box" },
  { value: "booster_bundle", label: "Booster bundle" },
  { value: "single_pack",    label: "Single pack" },
  { value: "single_card",    label: "Single card" },
  { value: "sealed_other",   label: "Sealed (other)" },
  { value: "grading_fee",    label: "Grading fee" },
  { value: "shipping",       label: "Shipping" },
  { value: "other",          label: "Other" },
];

export const SEALED_KINDS: ReadonlySet<ProductKind> = new Set([
  "booster_box", "etb", "booster_bundle", "single_pack", "sealed_other",
]);

export interface Purchase {
  id: number;
  occurred_at: string;
  vendor: string | null;
  product_name: string;
  product_kind: ProductKind;
  quantity: number;
  unit_cost_cents: number;
  total_cost_cents: number;
  currency: string;
  notes: string | null;
  raw_path: string | null;
}

export interface PurchaseCreateBody {
  occurred_at?: string;
  vendor?: string;
  product_name: string;
  product_kind: ProductKind;
  quantity?: number;
  unit_cost_cents: number;
  currency?: string;
  notes?: string;
  set_name?: string;
  set_code?: string;
  card_name?: string;
  card_number?: string;
  rarity?: string;
}

export type InventoryState =
  | "sealed" | "opened" | "raw" | "submitted"
  | "graded" | "listed" | "sold";

export type InventoryKind = "sealed" | "raw_card" | "graded_card";

export interface InventoryItem {
  id: number;
  kind: InventoryKind;
  product_name: string | null;
  set_code: string | null;
  set_name: string | null;
  card_name: string | null;
  card_number: string | null;
  rarity: string | null;
  state: InventoryState;
  grading_company: string | null;
  grade: number | null;
  cert_number: string | null;
  source_purchase_id: number | null;
  source_pull_id: number | null;
  acquired_at: string | null;
  notes: string | null;
}

export interface PullInputItem {
  card_name: string;
  set_name?: string;
  set_code?: string;
  card_number?: string;
  rarity?: string;
  estimated_value_cents_at_pull?: number;
  notes?: string;
}

export interface OpenSealedBody {
  sealed_inventory_id: number;
  occurred_at?: string;
  pulls: PullInputItem[];
}

export interface Pull {
  id: number;
  occurred_at: string;
  source_inventory_id: number | null;
  card_inventory_id: number | null;
  estimated_value_cents_at_pull: number | null;
  notes: string | null;
  card_name: string | null;
  set_name: string | null;
  card_number: string | null;
  rarity: string | null;
  state: InventoryState | null;
}

export interface SaleCreateBody {
  inventory_item_id: number;
  occurred_at?: string;
  venue?: string;
  gross_cents: number;
  fees_cents?: number;
  shipping_cents?: number;
  currency?: string;
  notes?: string;
}


// ---------- Dashboard types & extra api methods ----------

export interface DashboardKpis {
  cash_out_cents: number;
  cash_in_cents: number;
  net_cashflow_cents: number;
  realized_pnl_cents: number;
  month_spend_cents: number;
  month_revenue_cents: number;
  inventory_value_estimate_cents: number;
  inventory_held_count: number;
  unopened_sealed_count: number;
  pulls_count: number;
  pulls_total_estimated_cents: number;
}
export interface MonthSpendPoint { month: string; value_cents: number; }
export interface MonthCashflowPoint {
  month: string;
  spend_cents: number;
  revenue_cents: number;
  net_cents: number;
}
export interface KindBreakdown { kind: string; total_cents: number; count: number; }
export interface StateCount { state: InventoryState; count: number; }
export interface HitRateRow {
  kind?: string;
  opens: number;
  cost_cents: number;
  pulled_value_cents: number;
  ratio: number | null;
}
export interface HitRateResponse {
  overall: HitRateRow;
  by_kind: HitRateRow[];
}
export interface TopPull {
  id: number;
  occurred_at: string;
  est: number | null;
  card_name: string | null;
  set_name: string | null;
  card_number: string | null;
  rarity: string | null;
  state: InventoryState | null;
}
export interface ActivityItem {
  type: "purchase" | "open" | "sale";
  occurred_at: string;
  summary: string;
  value_cents: number;
  vendor?: string | null;
  ref_id: number;
}

export const dash = {
  kpis: () => request<DashboardKpis>("/dashboard/kpis"),
  spendByMonth: (months = 12) =>
    request<MonthSpendPoint[]>(`/dashboard/spend_by_month?months=${months}`),
  cashflowByMonth: (months = 12) =>
    request<{ data: MonthCashflowPoint[]; portfolio_included_cents: number }>(
      `/dashboard/cashflow_by_month?months=${months}`,
    ),
  spendByKind: () => request<KindBreakdown[]>("/dashboard/spend_by_kind"),
  stateDistribution: () => request<StateCount[]>("/dashboard/state_distribution"),
  hitRate: () => request<HitRateResponse>("/dashboard/hit_rate"),
  topPulls: (limit = 10) =>
    request<TopPull[]>(`/dashboard/top_pulls?limit=${limit}`),
  recentActivity: (limit = 25) =>
    request<ActivityItem[]>(`/dashboard/recent_activity?limit=${limit}`),
};


// ---------- Pricing / Watchlist ----------

export interface Candle {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ema7: number | null;
  ema21: number | null;
  ema50: number | null;
}

export type SignalLabel =
  | "strong_buy" | "buy" | "neutral" | "sell" | "strong_sell" | "no_data";

export interface SignalSummary {
  signal: SignalLabel;
  ema7: number | null;
  ema21: number | null;
  ema50: number | null;
  delta_7d_pct: number | null;
  spread_7_50_pct: number | null;
}

export interface CandlesResponse {
  card_key: string;
  bucket_days: number;
  candles: Candle[];
  signal: SignalSummary;
  sample_size: number;
}

export interface LinePoint {
  time: string;
  value: number;
  volume: number;
}

export interface LineResponse {
  card_key: string;
  points: LinePoint[];
  signal: SignalSummary;
  sample_size: number;
}

export interface GradeTile {
  card_key: string;
  solds_count: number;
  actives_count: number;
  last_sold_cents: number | null;
  last_sold_at: string | null;
  floor_ask_cents: number | null;
  delta_7d_pct: number | null;
}

export interface GradesResponse {
  set_id: string;
  card_number: string;
  grades: Record<string, GradeTile>;
}

export interface ActivesResponse {
  card_key: string;
  count: number;
  floor_cents: number | null;
  listings: {
    seen_at: string;
    price_cents: number;
    source: string;
    listing_url: string | null;
    raw_title: string | null;
  }[];
}

export interface PriceSummary extends SignalSummary {
  card_key: string;
  solds_count: number;
  actives_count: number;
  last_sold_cents: number | null;
  last_sold_at: string | null;
  floor_ask_cents: number | null;
  ask_premium_pct: number | null;
}

export interface WatchlistRow {
  card_key: string;
  card_name: string;
  set_name: string | null;
  set_code: string | null;
  card_number: string;
  grade: string;
  solds_count: number;
  actives_count: number;
  last_sold_cents: number | null;
  last_sold_at: string | null;
  floor_ask_cents: number | null;
  signal: SignalLabel;
  delta_7d_pct: number | null;
  spread_7_50_pct: number | null;
  ema7: number | null;
  ema21: number | null;
  ema50: number | null;
  sparkline: number[];
}

export const pricing = {
  candles: (cardKey: string, days = 365, bucketDays = 1) =>
    request<CandlesResponse>(
      `/pricing/${encodeURIComponent(cardKey)}/candles?days=${days}&bucket_days=${bucketDays}`,
    ),
  line: (cardKey: string, days = 365) =>
    request<LineResponse>(
      `/pricing/${encodeURIComponent(cardKey)}/line?days=${days}`,
    ),
  actives: (cardKey: string, hours = 24) =>
    request<ActivesResponse>(`/pricing/${encodeURIComponent(cardKey)}/actives?hours=${hours}`),
  summary: (cardKey: string) =>
    request<PriceSummary>(`/pricing/${encodeURIComponent(cardKey)}/summary`),
  grades: (setId: string, cardNumber: string) =>
    request<GradesResponse>(
      `/pricing/card/${encodeURIComponent(setId)}/${encodeURIComponent(cardNumber)}/grades`,
    ),
  scrape: (cardKey: string, opts?: { ebay?: boolean }) =>
    request<{
      card_key: string;
      snapshot_cents: number | null;
      new_sold_rows: number;
      new_active_rows: number;
      ebay_attempted: boolean;
    }>(
      `/pricing/${encodeURIComponent(cardKey)}/scrape?both=true&ebay=${opts?.ebay ? "true" : "false"}`,
      { method: "POST" },
    ),
  watchlist: () => request<WatchlistRow[]>("/watchlist"),
};


export interface ManualSnapshotBody {
  sold_at?: string;
  price_cents: number;
  note?: string;
  source?: string;
}

export const pricingExtras = {
  manualSnapshot: (cardKey: string, body: ManualSnapshotBody) =>
    request<{ ok: boolean; card_key: string; sold_at: string; price_cents: number }>(
      `/pricing/${encodeURIComponent(cardKey)}/manual`,
      { method: "POST", body: JSON.stringify(body) },
    ),
};


// ---------- Grading ----------

export interface GradingSubmitBody {
  company: string;
  inventory_item_ids: number[];
  fee_cents: number;
  shipping_cents?: number;
  notes?: string;
}

export interface GradeEntryBody {
  inventory_item_id: number;
  grade: number;
  cert_number?: string;
}

export interface GradingReturnBody {
  sub_id: number;
  grades: GradeEntryBody[];
  notes?: string;
}

export const gradingApi = {
  submit: (body: GradingSubmitBody) =>
    request<{ ok: boolean; sub_id: number; cards_submitted: number }>(
      "/grading/submit",
      { method: "POST", body: JSON.stringify(body) },
    ),
  returnGrades: (body: GradingReturnBody) =>
    request<{ ok: boolean; sub_id: number; graded: any[] }>(
      "/grading/return",
      { method: "POST", body: JSON.stringify(body) },
    ),
  listSubs: (status?: "pending" | "returned") =>
    request<any[]>(`/grading/subs${status ? `?status=${status}` : ""}`),
};
