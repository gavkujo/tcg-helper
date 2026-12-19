/** Card detail modal — PackMagik-inspired layout.
 *
 *  Layout:
 *    - Card image (left) + name/set/rarity header
 *    - 3 grade price tiles: Market | PSA 10 | PSA 9
 *    - Price chart: line or candle view, period selector, grade toggle
 *    - Buy Signal gradient bar
 *    - Analytics: condition prices, gradeability, pack odds, population, volatility
 */
import { useEffect, useState } from "react";
import { PackMagikCardData, PriceHistoryPoint, pricingApi } from "../api-pricing";
import BuySignalBar from "./BuySignalBar";
import Modal from "./Modal";
import PriceChart, { ChartMode } from "./PriceChart";

type GradeView = "market" | "psa10" | "psa9";
type Period = "1M" | "3M" | "6M" | "1Y" | "ALL";

const PERIOD_DAYS: Record<Period, number> = { "1M": 30, "3M": 90, "6M": 180, "1Y": 365, "ALL": 9999 };

interface Props {
  open: boolean;
  uid: string | null;
  onClose: () => void;
}

export default function CardDetailModal({ open, uid, onClose }: Props) {
  const [card, setCard] = useState<PackMagikCardData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [grade, setGrade] = useState<GradeView>("market");
  const [mode, setMode] = useState<ChartMode>("line");
  const [period, setPeriod] = useState<Period>("3M");
  const [refreshing, setRefreshing] = useState(false);

  async function load() {
    if (!uid) return;
    setLoading(true);
    setError(null);
    try {
      const c = await pricingApi.cardDetail(uid);
      setCard(c);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function refresh() {
    if (!uid) return;
    setRefreshing(true);
    try {
      await pricingApi.refresh(uid);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    if (open && uid) load();
    if (!open) setCard(null);
  }, [open, uid]);

  if (!open) return null;

  const history = filterHistory(card?.price_history ?? null, period);
  const gradeKey = grade === "market" ? "market" : grade === "psa10" ? "psa10" : "psa9";
  const chartLine = history
    ?.filter((p) => p[gradeKey] != null)
    .map((p) => ({ time: p.date, value: p[gradeKey] as number, volume: p.listings_removed ?? 0 }));
  const chartCandles = buildCandles(history, gradeKey, 7);

  const currentPrice = grade === "market" ? card?.market : grade === "psa10" ? card?.psa10 : card?.graded9;
  const buyLabel = grade === "psa10" ? card?.buy_label_psa10 : card?.buy_label_raw;
  const buyIndicator = grade === "psa10" ? card?.buy_indicator_psa10 : card?.buy_indicator_raw;

  return (
    <Modal open={open} onClose={onClose} title="" width={1200}>
      {loading && <div className="empty"><p>Loading card data…</p></div>}
      {error && <div className="form-error">{error}</div>}
      {card && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {/* Header: image + info */}
          <div style={{ display: "grid", gridTemplateColumns: "200px 1fr", gap: 20 }}>
            {card.image_large ? (
              <img
                src={card.image_large}
                alt={card.name}
                style={{ width: "100%", borderRadius: 8, boxShadow: "0 4px 20px rgba(0,0,0,0.4)" }}
              />
            ) : (
              <div style={{ width: "100%", height: 280, background: "var(--bg-3)", borderRadius: 8 }} />
            )}
            <div>
              <h2 style={{ margin: "0 0 4px", fontSize: 22, fontWeight: 600 }}>{card.name}</h2>
              <div style={{ color: "var(--accent)", fontSize: 13 }}>
                {card.set_name} · #{card.card_number} · {card.rarity}
              </div>
              {card.nickname && <div className="dim" style={{ fontSize: 11, marginTop: 2 }}>"{card.nickname}"</div>}

              {/* Grade tiles */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10, marginTop: 16 }}>
                <GradeTile
                  label="MARKET"
                  price={card.market}
                  sub={`${fmt(card.market_low)} ↔ ${fmt(card.market_high)}`}
                  delta={card.change_7d_percent}
                  active={grade === "market"}
                  onClick={() => setGrade("market")}
                  color="var(--text)"
                />
                <GradeTile
                  label="PSA 10"
                  price={card.psa10}
                  sub={card.psa10 && card.market ? `+${Math.round(((card.psa10 - card.market) / card.market) * 100)}%` : "—"}
                  delta={null}
                  active={grade === "psa10"}
                  onClick={() => setGrade("psa10")}
                  color="var(--down)"
                />
                <GradeTile
                  label="PSA 9"
                  price={card.graded9}
                  sub={card.graded9 && card.market ? `${Math.round(((card.graded9 - card.market) / card.market) * 100)}%` : "—"}
                  delta={null}
                  active={grade === "psa9"}
                  onClick={() => setGrade("psa9")}
                  color="var(--warn)"
                />
              </div>

              {/* Condition prices */}
              <div style={{ display: "flex", gap: 16, marginTop: 12 }}>
                <CondPrice label="NM" value={card.market} />
                <CondPrice label="LP" value={card.price_lp} />
                <CondPrice label="MP" value={card.price_mp} />
                <CondPrice label="HP" value={card.price_hp} />
              </div>
            </div>
          </div>

          {/* Chart */}
          <div className="panel" style={{ padding: 0 }}>
            <div className="panel-header">
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span className="num" style={{ fontSize: 16 }}>{fmt(currentPrice)}</span>
                {card.change_7d_dollars != null && (
                  <span className={`num ${(card.change_7d_dollars ?? 0) >= 0 ? "up" : "down"}`} style={{ fontSize: 12 }}>
                    {(card.change_7d_dollars ?? 0) >= 0 ? "+" : ""}${card.change_7d_dollars?.toFixed(2)} ({card.change_7d_percent?.toFixed(1)}%)
                  </span>
                )}
              </div>
              <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                {/* Grade toggle */}
                <div className="chips">
                  {(["market", "psa10", "psa9"] as GradeView[]).map((g) => (
                    <span key={g} className={`chip ${grade === g ? "active" : ""}`} onClick={() => setGrade(g)}>
                      {g === "market" ? "Raw" : g === "psa10" ? "PSA 10" : "PSA 9"}
                    </span>
                  ))}
                </div>
                {/* Mode toggle */}
                <ModeToggle mode={mode} setMode={setMode} />
              </div>
            </div>
            <div className="panel-body" style={{ padding: 0 }}>
              {(chartLine?.length ?? 0) < 2 ? (
                <div className="empty"><p>Not enough data for chart</p></div>
              ) : (
                <PriceChart
                  mode={mode}
                  line={mode === "line" ? chartLine : undefined}
                  candles={mode === "candle" ? chartCandles : undefined}
                  height={380}
                />
              )}
            </div>
            <div style={{ padding: "10px 16px", borderTop: "1px solid var(--border)", display: "flex", justifyContent: "center", gap: 8 }}>
              {(Object.keys(PERIOD_DAYS) as Period[]).map((p) => (
                <span key={p} className={`chip ${period === p ? "active" : ""}`} onClick={() => setPeriod(p)}>{p}</span>
              ))}
            </div>
          </div>

          {/* Buy Signal + Analytics */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div className="panel">
              <div className="panel-header"><span className="title">Buy Signal</span></div>
              <div className="panel-body">
                <BuySignalBar
                  signal={mapBuyLabel(buyLabel)}
                  spreadPct={buyIndicator != null ? (buyIndicator - 0.5) * 20 : null}
                />
              </div>
            </div>
            <div className="panel">
              <div className="panel-header"><span className="title">Gradeability</span></div>
              <div className="panel-body">
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div className="num" style={{ fontSize: 24, color: card.gradeable === "yes" ? "var(--up)" : "var(--text-dim)" }}>
                    {card.gradeable_index ?? "—"}
                  </div>
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 500 }}>{card.gradeable_label ?? "—"}</div>
                    {card.gradeable_pros && <div className="dim" style={{ fontSize: 11 }}>✓ {card.gradeable_pros}</div>}
                    {card.gradeable_cons && <div style={{ fontSize: 11, color: "var(--down)" }}>✗ {card.gradeable_cons}</div>}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Stats row */}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 10 }}>
            <StatTile label="Pack odds" value={card.pack_odds ? `1 in ${Math.round(1 / card.pack_odds).toLocaleString()}` : "—"} />
            <StatTile label="Cost to pull" value={card.cost_to_pull ? `$${card.cost_to_pull.toLocaleString()}` : "—"} />
            <StatTile label="PSA 10 pop" value={card.pop10?.toLocaleString() ?? "—"} />
            <StatTile label="Total graded" value={card.graded_pop?.toLocaleString() ?? "—"} />
            <StatTile label="Volatility" value={card.volatility_score?.toFixed(1) ?? "—"} />
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 10 }}>
            <StatTile label="Breakout" value={card.breakout_score?.toFixed(2) ?? "—"} />
            <StatTile label="Liquidity (PSA10)" value={String(card.liquidity_psa10 ?? "—")} />
            <StatTile label="eBay listings" value={String(card.ebay_listing_count ?? "—")} />
            <StatTile label="30d change" value={card.change_30d_percent != null ? `${card.change_30d_percent > 0 ? "+" : ""}${card.change_30d_percent}%` : "—"} />
            <StatTile label="90d change" value={card.change_90d_percent != null ? `${card.change_90d_percent > 0 ? "+" : ""}${card.change_90d_percent}%` : "—"} />
          </div>

          {/* Footer */}
          <div className="form-actions">
            <span className="dim" style={{ fontSize: 11, marginRight: "auto" }}>
              Data: PackMagik · updated {card.release_date ? "daily" : "—"}
            </span>
            <button onClick={refresh} disabled={refreshing}>{refreshing ? "refreshing…" : "refresh"}</button>
            <button className="primary" onClick={onClose}>Close</button>
          </div>
        </div>
      )}
    </Modal>
  );
}

// ---- Sub-components ----

function GradeTile({ label, price, sub, delta, active, onClick, color }: {
  label: string; price: number | null; sub: string; delta: number | null;
  active: boolean; onClick: () => void; color: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        background: active ? "var(--bg-3)" : "var(--bg-2)",
        border: `1px solid ${active ? color : "var(--border)"}`,
        borderRadius: 8, padding: "12px 14px", textAlign: "left",
        cursor: "pointer", color: "inherit",
      }}
    >
      <div style={{ fontSize: 10, letterSpacing: 1, color, fontWeight: 600 }}>{label}</div>
      <div className="num" style={{ fontSize: 20, marginTop: 4 }}>{fmt(price)}</div>
      <div className="num" style={{ fontSize: 11, marginTop: 2 }}>
        {delta != null ? (
          <span className={delta >= 0 ? "up" : "down"}>{delta >= 0 ? "+" : ""}{delta.toFixed(1)}%</span>
        ) : (
          <span className="dim">{sub}</span>
        )}
      </div>
    </button>
  );
}

function CondPrice({ label, value }: { label: string; value: number | null }) {
  return (
    <div>
      <span style={{ fontSize: 10, color: "var(--text-faint)", marginRight: 4 }}>{label}</span>
      <span className="num" style={{ fontSize: 12 }}>{fmt(value)}</span>
    </div>
  );
}

function StatTile({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ background: "var(--bg-2)", border: "1px solid var(--border)", borderRadius: 6, padding: "10px 12px" }}>
      <div style={{ fontSize: 9, letterSpacing: 1, color: "var(--text-faint)", textTransform: "uppercase" }}>{label}</div>
      <div className="num" style={{ fontSize: 14, marginTop: 3 }}>{value}</div>
    </div>
  );
}

function ModeToggle({ mode, setMode }: { mode: ChartMode; setMode: (m: ChartMode) => void }) {
  return (
    <div style={{ display: "inline-flex", background: "var(--bg-3)", border: "1px solid var(--border)", borderRadius: 6, padding: 2 }}>
      <TogBtn active={mode === "line"} onClick={() => setMode("line")} title="Line">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><polyline points="1,10 4,7 7,9 10,4 13,6" stroke="currentColor" strokeWidth="1.5" fill="none" strokeLinecap="round" /></svg>
      </TogBtn>
      <TogBtn active={mode === "candle"} onClick={() => setMode("candle")} title="Candle">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none"><line x1="4" y1="2" x2="4" y2="12" stroke="currentColor" strokeWidth="1"/><rect x="2.5" y="5" width="3" height="4" fill="currentColor"/><line x1="10" y1="1" x2="10" y2="13" stroke="currentColor" strokeWidth="1"/><rect x="8.5" y="3" width="3" height="5" fill="currentColor"/></svg>
      </TogBtn>
    </div>
  );
}

function TogBtn({ active, onClick, title, children }: { active: boolean; onClick: () => void; title: string; children: React.ReactNode }) {
  return (
    <button type="button" title={title} onClick={onClick} style={{
      background: active ? "var(--bg-1)" : "transparent", color: active ? "var(--text)" : "var(--text-faint)",
      border: "none", padding: "5px 9px", borderRadius: 4, cursor: "pointer", display: "inline-flex", alignItems: "center",
    }}>{children}</button>
  );
}

// ---- Helpers ----

function fmt(v: number | null | undefined): string {
  if (v == null) return "—";
  return `$${v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function filterHistory(history: PriceHistoryPoint[] | null, period: Period): PriceHistoryPoint[] | null {
  if (!history) return null;
  const days = PERIOD_DAYS[period];
  if (days >= 9999) return history;
  const cutoff = new Date();
  cutoff.setDate(cutoff.getDate() - days);
  const cutStr = cutoff.toISOString().slice(0, 10);
  return history.filter((p) => p.date >= cutStr);
}

function mapBuyLabel(label: string | null | undefined): "strong_buy" | "buy" | "neutral" | "sell" | "strong_sell" | "no_data" {
  if (!label) return "no_data";
  const l = label.toUpperCase();
  if (l === "STRONG BUY") return "strong_buy";
  if (l === "BUY") return "buy";
  if (l === "HOLD" || l === "NEUTRAL") return "neutral";
  if (l === "SELL") return "sell";
  if (l === "STRONG SELL") return "strong_sell";
  return "neutral";
}

/** Build weekly candles from price history for the candle view. */
function buildCandles(
  history: PriceHistoryPoint[] | null,
  key: "market" | "psa10" | "psa9",
  bucketDays: number,
): { time: string; open: number; high: number; low: number; close: number; volume: number; ema7: null; ema21: null; ema50: null }[] | undefined {
  if (!history) return undefined;
  const points = history.filter((p) => p[key] != null).map((p) => ({ date: p.date, price: p[key] as number, vol: p.listings_removed ?? 0 }));
  if (points.length < 2) return undefined;

  const buckets: Map<string, { prices: number[]; vols: number[] }> = new Map();
  for (const p of points) {
    const d = new Date(p.date);
    const epoch = Math.floor(d.getTime() / (bucketDays * 86400000));
    const bucketStart = new Date(epoch * bucketDays * 86400000).toISOString().slice(0, 10);
    if (!buckets.has(bucketStart)) buckets.set(bucketStart, { prices: [], vols: [] });
    buckets.get(bucketStart)!.prices.push(p.price);
    buckets.get(bucketStart)!.vols.push(p.vol);
  }

  const out: any[] = [];
  for (const [time, { prices, vols }] of [...buckets.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
    out.push({
      time,
      open: prices[0],
      high: Math.max(...prices),
      low: Math.min(...prices),
      close: prices[prices.length - 1],
      volume: vols.reduce((a, b) => a + b, 0),
      ema7: null, ema21: null, ema50: null,
    });
  }
  return out;
}
