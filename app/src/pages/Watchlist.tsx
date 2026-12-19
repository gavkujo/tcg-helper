/** Watchlist / Discover — Phase 4 powered by PackMagik.
 *
 *  Search any card, see summary data (price, 7d delta, buy signal),
 *  click to open full detail with chart + analytics.
 *  Also auto-lists owned cards from inventory.
 */
import { useEffect, useState } from "react";
import { pricingApi, SearchResultCard } from "../api-pricing";
import CardDetailModal from "../components/CardDetailModal";

export default function Watchlist() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResultCard[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedUid, setSelectedUid] = useState<string | null>(null);

  // Auto-search on mount with popular cards
  useEffect(() => { doSearch("prismatic evolutions"); }, []);

  async function doSearch(q?: string) {
    const searchQ = q ?? query;
    if (!searchQ.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const r = await pricingApi.search(searchQ, 20);
      setResults(r.cards);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      {/* Search bar */}
      <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
        <input
          style={{ flex: 1, fontSize: 14, padding: "10px 14px" }}
          placeholder="Search any card… (e.g. 'Charizard ex Obsidian Flames')"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && doSearch()}
        />
        <button className="primary" onClick={() => doSearch()} disabled={loading}>
          {loading ? "searching…" : "Search"}
        </button>
      </div>

      {error && <div className="form-error">{error}</div>}

      <div className="panel">
        <div className="panel-header">
          <span className="title">Results · {results.length} card(s)</span>
          <span className="meta">click any card for full detail + chart</span>
        </div>
        <div className="panel-body" style={{ padding: 0 }}>
          {results.length === 0 ? (
            <div className="empty">
              <p>Search for a card to see market data.</p>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 40 }}></th>
                  <th>Card</th>
                  <th>Set</th>
                  <th>Rarity</th>
                  <th className="right">Market</th>
                  <th className="right">PSA 10</th>
                  <th className="right">7d</th>
                  <th>Signal</th>
                </tr>
              </thead>
              <tbody>
                {results.map((r) => (
                  <tr
                    key={r.unique_id}
                    style={{ cursor: "pointer" }}
                    onClick={() => setSelectedUid(r.unique_id)}
                  >
                    <td>
                      {r.image_small ? (
                        <img src={r.image_small} alt="" style={{ width: 32, height: 44, objectFit: "cover", borderRadius: 3 }} />
                      ) : (
                        <div style={{ width: 32, height: 44, background: "var(--bg-3)", borderRadius: 3 }} />
                      )}
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{r.name}</div>
                      <div className="dim" style={{ fontSize: 11 }}>#{r.card_number}</div>
                    </td>
                    <td className="dim">{r.set_name}</td>
                    <td className="dim" style={{ fontSize: 11 }}>{r.rarity ?? "—"}</td>
                    <td className="right num">{fmtPrice(r.market)}</td>
                    <td className="right num">{fmtPrice(r.psa10)}</td>
                    <td className={`right num ${(r.change_7d_percent ?? 0) >= 0 ? "up" : "down"}`}>
                      {r.change_7d_percent != null ? `${r.change_7d_percent > 0 ? "+" : ""}${r.change_7d_percent.toFixed(1)}%` : "—"}
                    </td>
                    <td>
                      <BuyPill label={r.buy_label_raw} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <CardDetailModal
        open={selectedUid !== null}
        uid={selectedUid}
        onClose={() => setSelectedUid(null)}
      />
    </>
  );
}

function fmtPrice(v: number | null | undefined): string {
  if (v == null) return "—";
  return `$${v.toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`;
}

function BuyPill({ label }: { label: string | null }) {
  if (!label) return <span className="dim">—</span>;
  const l = label.toUpperCase();
  const color =
    l === "STRONG BUY" || l === "BUY" ? "var(--up)" :
    l === "STRONG SELL" || l === "SELL" ? "var(--down)" :
    "var(--text-dim)";
  return (
    <span style={{
      color, fontSize: 10, letterSpacing: 1, fontWeight: 500,
      border: `1px solid ${color}40`, background: `${color}10`,
      padding: "2px 7px", borderRadius: 4,
    }}>
      {l}
    </span>
  );
}
