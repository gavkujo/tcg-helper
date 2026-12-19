/** Dashboard — Phase 3.
 *  Real numbers from the ledger: cashflow, hit rate, spend mix, state mix,
 *  top pulls, recent activity. Trading-app aesthetic. Phase 4 layers in
 *  market-priced inventory value. */
import { useEffect, useState } from "react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ActivityItem,
  DashboardKpis,
  HitRateResponse,
  KindBreakdown,
  MonthCashflowPoint,
  StateCount,
  TopPull,
  dash,
} from "../api";
import { centsToDisplay } from "../utils/money";
import StateBadge from "../components/StateBadge";

// ---- shared chart palette (matches CSS vars in spirit) ----
const C = {
  up: "#2ecc71",
  down: "#ff5c5c",
  warn: "#f5a524",
  info: "#58a6ff",
  accent: "#7c5cff",
  faint: "#5a6374",
  dim: "#8a94a6",
  grid: "#232a36",
  bg: "#0b0d10",
};

const KIND_PALETTE = [C.accent, C.info, C.up, C.warn, C.down, "#c084fc", "#22d3ee", "#fb923c", "#a3e635"];

const STATE_PALETTE: Record<string, string> = {
  sealed: C.info,
  opened: C.faint,
  raw: C.accent,
  submitted: C.warn,
  graded: C.up,
  listed: C.info,
  sold: C.dim,
};

export default function Dashboard() {
  const [kpis, setKpis] = useState<DashboardKpis | null>(null);
  const [cashflow, setCashflow] = useState<MonthCashflowPoint[]>([]);
  const [byKind, setByKind] = useState<KindBreakdown[]>([]);
  const [byState, setByState] = useState<StateCount[]>([]);
  const [hit, setHit] = useState<HitRateResponse | null>(null);
  const [top, setTop] = useState<TopPull[]>([]);
  const [activity, setActivity] = useState<ActivityItem[]>([]);
  const [portfolio, setPortfolio] = useState<{ total_market_cents: number; total_cost_cents: number; unrealized_pnl_cents: number; card_count: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      const [k, cf, bk, bs, hr, tp, ac] = await Promise.all([
        dash.kpis(),
        dash.cashflowByMonth(12),
        dash.spendByKind(),
        dash.stateDistribution(),
        dash.hitRate(),
        dash.topPulls(8),
        dash.recentActivity(15),
      ]);
      setKpis(k); setCashflow(cf.data); setByKind(bk); setByState(bs);
      setHit(hr); setTop(tp); setActivity(ac);
      // Portfolio is slower (hits PackMagik), fetch separately
      try {
        const pf = await fetch("http://127.0.0.1:8765/dashboard/portfolio_value").then(r => r.json());
        setPortfolio(pf);
      } catch {} // non-fatal
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => { refresh(); }, []);

  return (
    <>
      {error && <div className="form-error">{error}</div>}

      {/* ---- KPI strip ---- */}
      <div className="kpi-grid">
        <Kpi
          label="Net cashflow"
          value={centsToDisplay(kpis?.net_cashflow_cents ?? 0)}
          tone={signTone(kpis?.net_cashflow_cents)}
          sub={`spent ${centsToDisplay(kpis?.cash_out_cents ?? 0)} · earned ${centsToDisplay(kpis?.cash_in_cents ?? 0)}`}
        />
        <Kpi
          label="Unrealized P&L"
          value={centsToDisplay(portfolio?.unrealized_pnl_cents ?? null)}
          tone={signTone(portfolio?.unrealized_pnl_cents)}
          sub={portfolio ? `${portfolio.card_count} cards · mkt ${centsToDisplay(portfolio.total_market_cents)}` : "loading…"}
        />
        <Kpi
          label="Realized P&L"
          value={centsToDisplay(kpis?.realized_pnl_cents ?? 0)}
          tone={signTone(kpis?.realized_pnl_cents)}
          sub="sales net minus cost basis of sold items"
        />
        <Kpi
          label="Total profit"
          value={centsToDisplay(
            (kpis?.realized_pnl_cents ?? 0) + (portfolio?.unrealized_pnl_cents ?? 0)
          )}
          tone={signTone((kpis?.realized_pnl_cents ?? 0) + (portfolio?.unrealized_pnl_cents ?? 0))}
          sub="realized + unrealized"
        />
        <Kpi
          label="This month"
          value={centsToDisplay(kpis?.month_spend_cents ?? 0)}
          sub={`+ ${centsToDisplay(kpis?.month_revenue_cents ?? 0)} revenue`}
        />
        <Kpi
          label="Pulls logged"
          value={String(kpis?.pulls_count ?? 0)}
          sub={`est value ${centsToDisplay(kpis?.pulls_total_estimated_cents ?? 0)}`}
        />
      </div>

      {/* ---- Cashflow chart ---- */}
      <div className="panel">
        <div className="panel-header">
          <span className="title">Cashflow · 12 months</span>
          <span className="meta">
            spend (red) vs value out — sales + held cards at market (green) vs running net (line)
          </span>
        </div>
        <div className="panel-body">
          <div style={{ width: "100%", height: 300 }}>
            <ResponsiveContainer>
              <CashflowChart data={cashflow} />
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* ---- Two-column row: spend by kind + state distribution ---- */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <div className="panel">
          <div className="panel-header">
            <span className="title">Spend by product kind</span>
          </div>
          <div className="panel-body">
            {byKind.length === 0 ? (
              <Empty />
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "180px 1fr", gap: 16, alignItems: "center" }}>
                <div style={{ width: 180, height: 180 }}>
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie
                        data={byKind}
                        dataKey="total_cents"
                        nameKey="kind"
                        cx="50%" cy="50%"
                        innerRadius={50} outerRadius={80}
                        stroke={C.bg}
                      >
                        {byKind.map((_, i) => (
                          <Cell key={i} fill={KIND_PALETTE[i % KIND_PALETTE.length]} />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(v: any) => centsToDisplay(Number(v))}
                        contentStyle={tooltipStyle}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <table className="data-table">
                  <thead>
                    <tr><th>Kind</th><th className="right">Total</th><th className="right">Count</th></tr>
                  </thead>
                  <tbody>
                    {byKind.map((r, i) => (
                      <tr key={r.kind}>
                        <td>
                          <span style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: KIND_PALETTE[i % KIND_PALETTE.length], marginRight: 8 }} />
                          {r.kind}
                        </td>
                        <td className="right num">{centsToDisplay(r.total_cents)}</td>
                        <td className="right num dim">{r.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <span className="title">Inventory state mix</span>
          </div>
          <div className="panel-body">
            {byState.length === 0 ? (
              <Empty />
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "180px 1fr", gap: 16, alignItems: "center" }}>
                <div style={{ width: 180, height: 180 }}>
                  <ResponsiveContainer>
                    <PieChart>
                      <Pie
                        data={byState}
                        dataKey="count"
                        nameKey="state"
                        cx="50%" cy="50%"
                        innerRadius={50} outerRadius={80}
                        stroke={C.bg}
                      >
                        {byState.map((s) => (
                          <Cell key={s.state} fill={STATE_PALETTE[s.state] ?? C.dim} />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={tooltipStyle} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <table className="data-table">
                  <thead>
                    <tr><th>State</th><th className="right">Count</th></tr>
                  </thead>
                  <tbody>
                    {byState.map((r) => (
                      <tr key={r.state}>
                        <td><StateBadge state={r.state} /></td>
                        <td className="right num">{r.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ---- Hit rate + Top pulls + Recent activity ---- */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 16 }}>
        <div className="panel">
          <div className="panel-header">
            <span className="title">Hit rate</span>
            <span className="meta">pulled value ÷ open cost</span>
          </div>
          <div className="panel-body">
            {!hit || hit.overall.opens === 0 ? (
              <Empty />
            ) : (
              <>
                <div className="kpi" style={{ background: "transparent", border: "none", padding: 0 }}>
                  <div className="label">Overall</div>
                  <div className={`value ${ratioClass(hit.overall.ratio)}`}>
                    {fmtRatio(hit.overall.ratio)}
                  </div>
                  <div className="delta dim">
                    {hit.overall.opens} open{hit.overall.opens === 1 ? "" : "s"} ·{" "}
                    cost {centsToDisplay(hit.overall.cost_cents)} →{" "}
                    pulled {centsToDisplay(hit.overall.pulled_value_cents)}
                  </div>
                </div>
                <table className="data-table" style={{ marginTop: 14 }}>
                  <thead>
                    <tr>
                      <th>Kind</th>
                      <th className="right">Opens</th>
                      <th className="right">Ratio</th>
                    </tr>
                  </thead>
                  <tbody>
                    {hit.by_kind.map((r) => (
                      <tr key={r.kind}>
                        <td>{r.kind}</td>
                        <td className="right num">{r.opens}</td>
                        <td className={`right num ${ratioClass(r.ratio)}`}>
                          {fmtRatio(r.ratio)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <span className="title">Top pulls</span>
            <span className="meta">by est value at pull</span>
          </div>
          <div className="panel-body" style={{ padding: 0 }}>
            {top.length === 0 ? (
              <Empty />
            ) : (
              <table className="data-table">
                <tbody>
                  {top.map((p) => (
                    <tr key={p.id}>
                      <td>
                        {p.card_name}
                        {p.card_number && (
                          <span className="dim"> · #{p.card_number}</span>
                        )}
                        <div className="dim" style={{ fontSize: 11 }}>
                          {p.set_name} · {p.rarity}
                        </div>
                      </td>
                      <td className="right num">{centsToDisplay(p.est)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <span className="title">Recent activity</span>
          </div>
          <div className="panel-body" style={{ padding: 0 }}>
            {activity.length === 0 ? (
              <Empty />
            ) : (
              <table className="data-table">
                <tbody>
                  {activity.map((a, i) => (
                    <tr key={i}>
                      <td className="num dim" style={{ width: 90 }}>
                        {a.occurred_at.slice(0, 10)}
                      </td>
                      <td>
                        <span style={{ color: activityColor(a.type), fontSize: 10, textTransform: "uppercase", letterSpacing: 1, marginRight: 8 }}>
                          {a.type}
                        </span>
                        {a.summary}
                      </td>
                      <td className="right num" style={{ color: a.type === "sale" ? C.up : a.type === "purchase" ? C.down : C.dim }}>
                        {a.type === "purchase" ? "-" : a.type === "sale" ? "+" : ""}
                        {centsToDisplay(a.value_cents)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

// ---- helpers --------------------------------------------------------------

function Kpi({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "up" | "down" | "neutral";
}) {
  const color =
    tone === "up" ? C.up : tone === "down" ? C.down : "inherit";
  return (
    <div className="kpi">
      <div className="label">{label}</div>
      <div className="value" style={{ color }}>{value}</div>
      {sub && <div className="delta dim">{sub}</div>}
    </div>
  );
}

function Empty() {
  return (
    <div className="empty" style={{ padding: 30 }}>
      <p>No data yet.</p>
    </div>
  );
}

function CashflowChart({ data }: { data: MonthCashflowPoint[] }) {
  const labelFor = (m: string) => m.slice(2).replace("-", "/"); // "2026-04" -> "26/04"
  let cum = 0;
  const enriched = data.map((d) => {
    cum += d.net_cents;
    return { ...d, label: labelFor(d.month), running: cum };
  });
  return (
    <ComposedChart data={enriched} margin={{ top: 8, right: 12, bottom: 0, left: -10 }}>
      <CartesianGrid strokeDasharray="3 3" stroke={C.grid} vertical={false} />
      <XAxis dataKey="label" tick={{ fill: C.dim, fontSize: 11 }} stroke={C.grid} />
      <YAxis
        tick={{ fill: C.dim, fontSize: 11 }}
        stroke={C.grid}
        tickFormatter={(v: number) => "$" + Math.round(v / 100).toLocaleString()}
      />
      <Tooltip
        contentStyle={tooltipStyle}
        formatter={(v: any, name: any) => {
          const label = String(name ?? "");
          if (label === "running") return [centsToDisplay(Number(v)), "running net"];
          return [centsToDisplay(Number(v)), label.replace("_cents", "")];
        }}
        labelStyle={{ color: C.dim }}
      />
      <Legend wrapperStyle={{ fontSize: 11, color: C.dim }} />
      <Bar dataKey="spend_cents" name="spend" fill={C.down} />
      <Bar dataKey="revenue_cents" name="revenue" fill={C.up} />
      <Line
        type="monotone"
        dataKey="running"
        name="running"
        stroke={C.accent}
        strokeWidth={2}
        dot={false}
      />
    </ComposedChart>
  );
}

const tooltipStyle: React.CSSProperties = {
  background: "#11141a",
  border: "1px solid #2d3646",
  borderRadius: 6,
  fontSize: 12,
};

function fmtRatio(r: number | null): string {
  if (r == null) return "—";
  return `${(r * 100).toFixed(0)}%`;
}
function ratioClass(r: number | null): string {
  if (r == null) return "dim";
  if (r >= 1) return "up";
  if (r >= 0.5) return "warn";
  return "down";
}
function signTone(v: number | null | undefined): "up" | "down" | "neutral" {
  if (v == null || v === 0) return "neutral";
  return v > 0 ? "up" : "down";
}
function activityColor(t: ActivityItem["type"]): string {
  if (t === "purchase") return C.down;
  if (t === "sale") return C.up;
  return C.info;
}
