/** Compact buy/sell signal label pill. */
import { SignalLabel } from "../api";

const STYLE: Record<SignalLabel, { color: string; bg: string; label: string }> = {
  strong_buy:  { color: "#2ecc71", bg: "rgba(46,204,113,0.12)",  label: "STRONG BUY"  },
  buy:         { color: "#2ecc71", bg: "rgba(46,204,113,0.08)",  label: "BUY"         },
  neutral:     { color: "#8a94a6", bg: "rgba(138,148,166,0.10)", label: "NEUTRAL"     },
  sell:        { color: "#ff5c5c", bg: "rgba(255,92,92,0.08)",   label: "SELL"        },
  strong_sell: { color: "#ff5c5c", bg: "rgba(255,92,92,0.16)",   label: "STRONG SELL" },
  no_data:     { color: "#5a6374", bg: "rgba(90,99,116,0.08)",   label: "NO DATA"     },
};

export default function SignalPill({ signal }: { signal: SignalLabel }) {
  const s = STYLE[signal] ?? STYLE.no_data;
  return (
    <span
      style={{
        color: s.color,
        background: s.bg,
        border: `1px solid ${s.color}30`,
        padding: "3px 8px",
        borderRadius: 999,
        fontSize: 10,
        letterSpacing: 1,
        fontWeight: 500,
        whiteSpace: "nowrap",
      }}
    >
      {s.label}
    </span>
  );
}
