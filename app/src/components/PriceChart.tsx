/** Unified price chart for one card_key.
 *  Modes:
 *    - 'line'   : daily median close as a line (default; smoother for thin volume)
 *    - 'candle' : OHLC bars at configurable bucket size
 *  Both modes overlay EMA 7 / 21 / 50.
 */
import { useEffect, useRef } from "react";
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  AreaSeries,
  createChart,
  type IChartApi,
  type ISeriesApi,
} from "lightweight-charts";
import type { Candle, LinePoint } from "../api";

export type ChartMode = "line" | "candle";

interface Props {
  mode: ChartMode;
  candles?: Candle[];
  line?: LinePoint[];
  height?: number;
}

const COL = {
  bg: "#0e1117",
  grid: "#1d2330",
  border: "#232a36",
  text: "#8a94a6",
  accent: "#7c5cff",
  up: "#2ecc71",
  down: "#ff5c5c",
  ema7: "#22d3ee",
  ema21: "#f5a524",
  ema50: "#fb923c",
};

const FONT =
  "'JetBrains Mono', 'SF Mono', ui-monospace, Menlo, monospace";


export default function PriceChart({ mode, candles, line, height = 380 }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: COL.bg },
        textColor: COL.text,
        fontFamily: FONT,
        fontSize: 11,
      },
      grid: {
        vertLines: { color: COL.grid },
        horzLines: { color: COL.grid },
      },
      rightPriceScale: { borderColor: COL.border },
      timeScale: { borderColor: COL.border, timeVisible: false, secondsVisible: false },
      crosshair: {
        vertLine: { color: COL.accent, width: 1, style: 3 },
        horzLine: { color: COL.accent, width: 1, style: 3 },
      },
    });
    chartRef.current = chart;

    if (mode === "candle" && candles && candles.length > 0) {
      drawCandles(chart, candles);
    } else if (mode === "line" && line && line.length > 0) {
      drawLine(chart, line);
    }

    chart.timeScale().fitContent();

    const onResize = () => chart.applyOptions({ autoSize: true });
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.remove();
      chartRef.current = null;
    };
  }, [mode, candles, line]);

  return (
    <div style={{ position: "relative", height }}>
      <div ref={containerRef} style={{ position: "absolute", inset: 0 }} />
      <div
        style={{
          position: "absolute",
          top: 8,
          left: 12,
          display: "flex",
          gap: 12,
          fontSize: 10,
          fontFamily: FONT,
          pointerEvents: "none",
          zIndex: 2,
          letterSpacing: 1,
        }}
      >
        <span style={{ color: COL.ema7 }}>● EMA 7</span>
        <span style={{ color: COL.ema21 }}>● EMA 21</span>
        <span style={{ color: COL.ema50 }}>● EMA 50</span>
      </div>
    </div>
  );
}

// ---------- drawing helpers ----------

function drawCandles(chart: IChartApi, data: Candle[]) {
  const sorted = [...data].sort((a, b) => a.time.localeCompare(b.time));

  const cs: ISeriesApi<"Candlestick"> = chart.addSeries(CandlestickSeries, {
    upColor: COL.up,
    downColor: COL.down,
    borderUpColor: COL.up,
    borderDownColor: COL.down,
    wickUpColor: COL.up,
    wickDownColor: COL.down,
    priceFormat: { type: "price", precision: 2, minMove: 0.01 },
  });
  cs.setData(
    sorted.map((c) => ({
      time: c.time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    })),
  );

  attachEmaSeries(chart, sorted);
  attachVolume(chart, sorted.map((c) => ({
    time: c.time,
    value: c.volume,
    rising: c.close >= c.open,
  })));
}

function drawLine(chart: IChartApi, data: LinePoint[]) {
  const sorted = [...data].sort((a, b) => a.time.localeCompare(b.time));

  // Use AreaSeries for that subtle gradient under the line, plus a Line on top.
  const area = chart.addSeries(AreaSeries, {
    lineColor: COL.text,
    topColor: "rgba(124, 92, 255, 0.18)",
    bottomColor: "rgba(124, 92, 255, 0.00)",
    priceFormat: { type: "price", precision: 2, minMove: 0.01 },
    lineWidth: 2,
    crosshairMarkerVisible: true,
    crosshairMarkerBorderColor: COL.accent,
    crosshairMarkerBackgroundColor: COL.accent,
  });
  area.setData(sorted.map((p) => ({ time: p.time, value: p.value })));

  attachEmaSeries(
    chart,
    sorted.map((p) => ({ time: p.time, ema7: null, ema21: null, ema50: null })),
    /* synth */ true,
    sorted.map((p) => p.value),
  );

  attachVolume(chart, sorted.map((p) => ({
    time: p.time,
    value: p.volume,
    rising: true,
  })));
}

/** EMA overlays. If `synth` is true (line mode), we compute EMAs on the
 *  fly from the close array since the line endpoint doesn't pre-compute them. */
function attachEmaSeries(
  chart: IChartApi,
  rows: { time: string; ema7?: number | null; ema21?: number | null; ema50?: number | null }[],
  synth = false,
  closes?: number[],
) {
  let e7v: (number | null)[];
  let e21v: (number | null)[];
  let e50v: (number | null)[];
  if (synth && closes) {
    e7v = ema(closes, 7);
    e21v = ema(closes, 21);
    e50v = ema(closes, 50);
  } else {
    e7v = rows.map((r) => r.ema7 ?? null);
    e21v = rows.map((r) => r.ema21 ?? null);
    e50v = rows.map((r) => r.ema50 ?? null);
  }
  const draw = (values: (number | null)[], color: string) => {
    const series = chart.addSeries(LineSeries, {
      color,
      lineWidth: 1,
      priceLineVisible: false,
      crosshairMarkerVisible: false,
    });
    series.setData(
      rows
        .map((r, i) => ({ time: r.time, value: values[i] }))
        .filter((p): p is { time: string; value: number } => p.value != null),
    );
  };
  draw(e7v, COL.ema7);
  draw(e21v, COL.ema21);
  draw(e50v, COL.ema50);
}

function attachVolume(
  chart: IChartApi,
  rows: { time: string; value: number; rising: boolean }[],
) {
  const vol = chart.addSeries(HistogramSeries, {
    priceFormat: { type: "volume" },
    priceScaleId: "volume",
    color: "#3a4250",
  });
  chart.priceScale("volume").applyOptions({
    scaleMargins: { top: 0.85, bottom: 0 },
  });
  vol.setData(
    rows.map((r) => ({
      time: r.time,
      value: r.value,
      color: r.rising ? "rgba(46,204,113,0.35)" : "rgba(255,92,92,0.35)",
    })),
  );
}

function ema(values: number[], period: number): (number | null)[] {
  if (!values.length || period <= 1) return values.map(() => null);
  const alpha = 2 / (period + 1);
  const out: (number | null)[] = [];
  let prev: number | null = null;
  for (let i = 0; i < values.length; i++) {
    if (i < period - 1) { out.push(null); continue; }
    if (i === period - 1) {
      const seed = values.slice(0, period).reduce((s, v) => s + v, 0) / period;
      prev = seed;
      out.push(seed);
      continue;
    }
    prev = values[i] * alpha + (prev as number) * (1 - alpha);
    out.push(prev);
  }
  return out;
}
