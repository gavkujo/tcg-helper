/** Horizontal gradient buy/sell signal slider à la packmagik.
 *  Strong sell (red) → Sell → Hold → Buy → Strong buy (green).
 *  We map the EMA 7 vs 50 spread % to a 0..1 position on the bar:
 *      -10% or below -> 0   (strong sell end)
 *      +10% or above -> 1   (strong buy end)
 *      0%            -> 0.5 (hold)
 */
import { SignalLabel } from "../api";

interface Props {
  signal: SignalLabel;
  spreadPct: number | null;
  height?: number;
}

const SEGMENT_LABELS = ["STRONG SELL", "SELL", "HOLD", "BUY", "STRONG BUY"];

const STRENGTH: Record<SignalLabel, string> = {
  strong_sell: "STRONG",
  sell: "MEDIUM",
  neutral: "NEUTRAL",
  buy: "MEDIUM",
  strong_buy: "STRONG",
  no_data: "—",
};

const STRENGTH_COLOR: Record<SignalLabel, string> = {
  strong_sell: "#ff5c5c",
  sell: "#ff8a5c",
  neutral: "#8a94a6",
  buy: "#7ad97a",
  strong_buy: "#2ecc71",
  no_data: "#5a6374",
};

export default function BuySignalBar({ signal, spreadPct, height = 10 }: Props) {
  const position =
    spreadPct == null
      ? 0.5
      : Math.max(0, Math.min(1, (spreadPct + 10) / 20));

  const activeIdx =
    signal === "strong_sell" ? 0 :
    signal === "sell"        ? 1 :
    signal === "neutral"     ? 2 :
    signal === "buy"         ? 3 :
    signal === "strong_buy"  ? 4 : 2;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ fontSize: 13, color: "var(--text)", fontWeight: 500 }}>
          Buy Signal
        </div>
        <div
          style={{
            fontSize: 10,
            letterSpacing: 1,
            color: STRENGTH_COLOR[signal],
            border: `1px solid ${STRENGTH_COLOR[signal]}40`,
            background: `${STRENGTH_COLOR[signal]}10`,
            padding: "3px 8px",
            borderRadius: 4,
            textTransform: "uppercase",
          }}
        >
          {STRENGTH[signal]}
        </div>
      </div>

      <div style={{ position: "relative", height: height + 16 }}>
        {/* gradient track */}
        <div
          style={{
            position: "absolute",
            top: 6,
            left: 0,
            right: 0,
            height,
            borderRadius: height / 2,
            background:
              "linear-gradient(90deg, " +
              "#ff5c5c 0%, " +
              "#ff8a5c 25%, " +
              "#8a94a6 50%, " +
              "#7ad97a 75%, " +
              "#2ecc71 100%)",
            opacity: 0.8,
          }}
        />
        {/* marker */}
        <div
          style={{
            position: "absolute",
            top: 6 - 4,
            left: `calc(${position * 100}% - 9px)`,
            width: 18,
            height: 18,
            borderRadius: 9,
            background: STRENGTH_COLOR[signal],
            boxShadow: `0 0 12px ${STRENGTH_COLOR[signal]}80`,
            border: "2px solid #0e1117",
            transition: "left 0.3s ease",
          }}
        />
      </div>

      {/* segment labels */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(5, 1fr)",
          fontSize: 9,
          letterSpacing: 1,
          color: "var(--text-faint)",
        }}
      >
        {SEGMENT_LABELS.map((l, i) => (
          <div
            key={l}
            style={{
              textAlign: ["left", "center", "center", "center", "right"][i] as any,
              color: i === activeIdx ? "var(--text)" : undefined,
              fontWeight: i === activeIdx ? 600 : 400,
            }}
          >
            {l}
          </div>
        ))}
      </div>
    </div>
  );
}
