/** Tiny inline SVG sparkline for watchlist rows. No deps. */
export default function Sparkline({
  values,
  width = 100,
  height = 28,
  stroke = "#7c5cff",
}: {
  values: number[];
  width?: number;
  height?: number;
  stroke?: string;
}) {
  if (!values || values.length < 2) {
    return <span style={{ color: "#5a6374", fontSize: 11 }}>—</span>;
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const step = width / (values.length - 1);
  const points = values
    .map((v, i) => `${(i * step).toFixed(1)},${(height - ((v - min) / span) * height).toFixed(1)}`)
    .join(" ");
  const trend = values[values.length - 1] - values[0];
  const color = trend >= 0 ? "#2ecc71" : "#ff5c5c";
  return (
    <svg width={width} height={height}>
      <polyline
        fill="none"
        stroke={stroke || color}
        strokeWidth="1.5"
        points={points}
      />
    </svg>
  );
}
