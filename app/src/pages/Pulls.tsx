/** Pulls page — Phase 2.
 *  Tape of every card you've pulled, with current state of each card. */
import { useEffect, useState } from "react";
import { api, Pull } from "../api";
import { centsToDisplay } from "../utils/money";
import StateBadge from "../components/StateBadge";

export default function Pulls() {
  const [items, setItems] = useState<Pull[]>([]);
  const [summary, setSummary] = useState<{ count: number; total_estimated_cents: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      const [list, s] = await Promise.all([
        api.listPulls(),
        api.pullsSummary(),
      ]);
      setItems(list);
      setSummary(s);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => { refresh(); }, []);

  return (
    <>
      <div className="kpi-grid">
        <Tile label="Pull count" value={String(summary?.count ?? 0)} />
        <Tile
          label="Total estimated value (at pull)"
          value={centsToDisplay(summary?.total_estimated_cents ?? 0)}
        />
      </div>
      {error && <div className="form-error">{error}</div>}
      <div className="panel">
        <div className="panel-header">
          <span className="title">Pull history</span>
          <span className="meta">tape of every card pulled</span>
        </div>
        <div className="panel-body" style={{ padding: 0 }}>
          {items.length === 0 ? (
            <div className="empty">
              <h2>No pulls yet</h2>
              <p>Open a sealed product from Inventory to record pulls.</p>
            </div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Source #</th>
                  <th>Card</th>
                  <th>Set</th>
                  <th>Number</th>
                  <th>Rarity</th>
                  <th>State</th>
                  <th className="right">Est value</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td className="num dim">{p.occurred_at.slice(0, 10)}</td>
                    <td className="num dim">
                      {p.source_inventory_id ?? "—"}
                    </td>
                    <td>{p.card_name || <span className="faint">—</span>}</td>
                    <td className="dim">{p.set_name || ""}</td>
                    <td className="num dim">{p.card_number || ""}</td>
                    <td className="dim">{p.rarity || ""}</td>
                    <td>
                      {p.state ? <StateBadge state={p.state} /> : null}
                    </td>
                    <td className="right num">
                      {centsToDisplay(p.estimated_value_cents_at_pull)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="kpi">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
    </div>
  );
}
