import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  LineChart, Line,
  BarChart, Bar,
  XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer,
  Cell, ReferenceLine, Legend,
} from "recharts";
import "./Analytics.css";

const STRATEGY_KEY = "nlp_last_strategy";
const BACKTEST_KEY = "nlp_last_backtest";

// ── helpers ────────────────────────────────────────────────────────────────
function loadStrategy() {
  try { return JSON.parse(localStorage.getItem(STRATEGY_KEY)); } catch { return null; }
}
function loadBacktest() {
  try { return JSON.parse(localStorage.getItem(BACKTEST_KEY)); } catch { return null; }
}

function StatCard({ icon, label, value, sub, color = "#00e5a0" }) {
  return (
    <div className="an-stat-card">
      <div className="an-stat-icon">{icon}</div>
      <div className="an-stat-value" style={{ color }}>{value}</div>
      <div className="an-stat-label">{label}</div>
      {sub && <div className="an-stat-sub">{sub}</div>}
    </div>
  );
}

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Peak-to-trough decline over time, derived from the equity curve.
function computeDrawdownSeries(chartData) {
  let peak = -Infinity;
  return (chartData || []).map((c) => {
    if (typeof c.equity === "number") peak = Math.max(peak, c.equity);
    const drawdown = peak > 0 && typeof c.equity === "number"
      ? ((c.equity - peak) / peak) * 100
      : 0;
    return { date: c.date, drawdown };
  });
}

// One entry per calendar month present in the equity curve — the month's
// return % and absolute profit, based on the last equity value recorded
// in that month vs. the last equity value of the previous month.
function computeMonthlyReturns(chartData, initialCapital) {
  if (!chartData || chartData.length === 0) return [];
  const lastEquityByMonth = new Map();
  chartData.forEach((c) => {
    if (typeof c.equity !== "number" || !c.date) return;
    lastEquityByMonth.set(c.date.slice(0, 7), c.equity); // keeps the latest write per YYYY-MM
  });

  const keys = Array.from(lastEquityByMonth.keys()).sort();
  let prevEquity = initialCapital ?? null;

  return keys.map((key) => {
    const equity = lastEquityByMonth.get(key);
    const [year, month] = key.split("-").map(Number);
    const pct = prevEquity ? ((equity - prevEquity) / prevEquity) * 100 : 0;
    const profit = prevEquity != null ? equity - prevEquity : 0;
    prevEquity = equity;
    return { key, year, month, pct, profit, equity };
  });
}

// Groups monthly returns into a year x month grid for the heatmap, plus a
// properly compounded year-to-date return per row (not a naive sum of the
// monthly percentages).
function buildHeatmapGrid(monthlyReturns) {
  const years = Array.from(new Set(monthlyReturns.map((r) => r.year))).sort();
  let prevYearEndEquity = null;

  return years.map((year) => {
    const monthsInYear = monthlyReturns.filter((r) => r.year === year);
    const row = { year };
    monthsInYear.forEach((r) => { row[r.month] = r.pct; });

    const yearEndEquity   = monthsInYear[monthsInYear.length - 1]?.equity;
    const firstMonth      = monthsInYear[0];
    const yearStartEquity = prevYearEndEquity ?? (firstMonth ? firstMonth.equity - firstMonth.profit : null);

    row.yearReturn = yearStartEquity
      ? ((yearEndEquity - yearStartEquity) / yearStartEquity) * 100
      : null;

    prevYearEndEquity = yearEndEquity;
    return row;
  });
}

function heatCellColor(pct) {
  if (pct === null || pct === undefined) return "rgba(255,255,255,0.02)";
  const intensity = Math.min(Math.abs(pct) / 12, 1); // clamps once magnitude hits ~12%
  return pct >= 0
    ? `rgba(0,229,160,${(0.12 + intensity * 0.55).toFixed(2)})`
    : `rgba(255,107,107,${(0.12 + intensity * 0.55).toFixed(2)})`;
}

// Profit factor + average holding time, derived from the raw trade list —
// used as a fallback whenever the backend doesn't already return these on
// the metrics object.
function computeTradeStats(trades) {
  if (!trades || trades.length === 0) return null;
  // Threshold matches metrics_calculator.py exactly: a trade is a win only
  // if profit_pct > 0. A trade that rounds to exactly 0.00% is a loss, not
  // a win — this must agree with the backend or the "Losing Trades" count
  // on this page (which comes straight from m.losing_trades) won't match
  // any locally-derived win/loss visuals.
  const wins   = trades.filter((t) => Number(t.profit_pct) > 0);
  const losses = trades.filter((t) => Number(t.profit_pct) <= 0);
  const grossProfit = wins.reduce((s, t) => s + Math.abs(Number(t.profit_pct) || 0), 0);
  const grossLoss   = losses.reduce((s, t) => s + Math.abs(Number(t.profit_pct) || 0), 0);
  const profitFactor = grossLoss > 0 ? grossProfit / grossLoss : (grossProfit > 0 ? Infinity : 0);

  let totalHoldDays = 0, holdCount = 0;
  trades.forEach((t) => {
    if (t.entry_date && t.exit_date) {
      const days = Math.round((new Date(t.exit_date) - new Date(t.entry_date)) / 86400000);
      if (Number.isFinite(days) && days >= 0) { totalHoldDays += days; holdCount += 1; }
    }
  });
  const avgHoldingDays = holdCount ? totalHoldDays / holdCount : null;

  return { profitFactor, avgHoldingDays };
}

// Buckets trades by profit_pct into fixed P&L ranges for the distribution
// histogram. Each trade falls into exactly one bucket: [min, max).
const DISTRIBUTION_BUCKETS = [
  { label: "< -10",     min: -Infinity, max: -10 },
  { label: "-10 to -5", min: -10,       max: -5  },
  { label: "-5 to -2",  min: -5,        max: -2  },
  { label: "-2 to 0",   min: -2,        max: 0   },
  { label: "0 to 2",    min: 0,         max: 2   },
  { label: "2 to 5",    min: 2,         max: 5   },
  { label: "5 to 10",   min: 5,         max: 10  },
  { label: "> 10",      min: 10,        max: Infinity },
];

function computeTradeDistribution(trades) {
  if (!trades || trades.length === 0) return [];
  return DISTRIBUTION_BUCKETS.map((b) => ({
    ...b,
    count: trades.filter((t) => {
      const p = Number(t.profit_pct);
      if (!Number.isFinite(p)) return false;
      // Win/loss boundary must match the backend's threshold (profit_pct > 0),
      // which is what winning_trades/losing_trades and win_rate are built on.
      // Without these two special cases, a trade at exactly 0.00% falls into
      // the "0 to 2" bucket (colored green/win) here, while every other stat
      // on this page (and the backend) counts it as a loss — so the green
      // bars in this histogram wouldn't sum to m.winning_trades.
      if (b.min === 0) return p > 0 && (b.max === Infinity || p < b.max);
      if (b.max === 0) return p >= b.min && p <= 0;
      return b.max === Infinity ? p >= b.min : p >= b.min && p < b.max;
    }).length,
  }));
}

// Finds the single best and worst trade by profit_pct.
function computeBestWorstTrade(trades) {
  if (!trades || trades.length === 0) return null;
  let best = trades[0], worst = trades[0];
  trades.forEach((t) => {
    const p = Number(t.profit_pct);
    if (!Number.isFinite(p)) return;
    if (p > Number(best.profit_pct)) best = t;
    if (p < Number(worst.profit_pct)) worst = t;
  });
  return { best, worst };
}

// "17 May" style short date, used on the Best/Worst trade cards.
function formatDateShort(dateStr) {
  if (!dateStr) return "—";
  const d = new Date(dateStr);
  if (Number.isNaN(d.getTime())) return dateStr;
  return `${d.getDate()} ${MONTH_NAMES[d.getMonth()]}`;
}

// 1–5 star risk score — lower drawdown means less risk, so a higher score.
function riskScoreStars(maxDrawdown) {
  const dd = Math.abs(Number(maxDrawdown) || 0);
  if (dd <= 5)  return 5;
  if (dd <= 10) return 4;
  if (dd <= 20) return 3;
  if (dd <= 35) return 2;
  return 1;
}

// Composite 0–100 strategy quality score, weighted across the five metrics
// professional platforms typically lead with.
function computeStrategyScore({ winRate, profitFactor, sharpe, maxDrawdown, totalReturn }) {
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const pf = Number.isFinite(profitFactor) ? profitFactor : 3;

  const winRateScore      = clamp(Number(winRate) || 0, 0, 100);
  const profitFactorScore = clamp((pf / 3) * 100, 0, 100);
  const sharpeScore       = clamp((Number(sharpe) || 0) / 3 * 100, 0, 100);
  const drawdownScore     = clamp(100 - Math.abs(Number(maxDrawdown) || 0) * 2, 0, 100);
  const returnScore       = clamp((Number(totalReturn) || 0) / 50 * 100, 0, 100);

  const score =
    winRateScore * 0.25 +
    profitFactorScore * 0.25 +
    sharpeScore * 0.20 +
    drawdownScore * 0.15 +
    returnScore * 0.15;

  return Math.round(clamp(score, 0, 100));
}

function starString(count, max = 5) {
  const filled = Math.max(0, Math.min(max, Math.round(count)));
  return "★".repeat(filled) + "☆".repeat(max - filled);
}

export default function Analytics() {
  const navigate = useNavigate();
  const [strategy, setStrategy] = useState(null);
  const [backtest, setBacktest] = useState(null);
  const [pnlView, setPnlView]   = useState("trade"); // "trade" | "monthly"

  useEffect(() => {
    setStrategy(loadStrategy());
    setBacktest(loadBacktest());
  }, []);

  const bt  = backtest?.result;
  const m   = bt?.metrics;
  const cur = bt?.currency_symbol || "₹";
  const stg = strategy?.strategy;
  const frm = strategy?.form;

  // ── chart datasets ────────────────────────────────────────────────────────

  // Equity curve from backtest chart array
  const equityData = bt?.chart?.map((c) => ({
    date:   c.date,
    equity: c.equity,
  })) || [];

  // Per-trade P&L bars
  const tradeBarData = bt?.trades?.map((t, i) => ({
    name:   `#${i + 1}`,
    pnl:    t.profit_pct,
    // > 0 matches backend's win/loss threshold (metrics_calculator.py) —
    // a trade at exactly 0.00% is a loss there, so it must render red here
    // too, or this chart visually disagrees with the Losing Trades count.
    fill:   t.profit_pct > 0 ? "#00e5a0" : "#ff6b6b",
    entry:  t.entry_date,
    exit:   t.exit_date,
    reason: t.exit_reason,
  })) || [];

  // Win vs Loss pie-style summary for bar chart
  const wlData = m
    ? [
        { name: "Winning Trades", value: m.winning_trades, fill: "#00e5a0" },
        { name: "Losing Trades",  value: m.losing_trades,  fill: "#ff6b6b" },
      ]
    : [];

  // Drawdown, derived from the same equity curve.
  const drawdownData = computeDrawdownSeries(bt?.chart);

  // Monthly returns → feeds both the heatmap and the "Monthly" P&L view.
  const monthlyReturns = computeMonthlyReturns(bt?.chart, m?.initial_capital);
  const heatmapGrid     = buildHeatmapGrid(monthlyReturns);
  const monthlyBarData  = monthlyReturns.map((r) => ({
    name:   `${MONTH_NAMES[r.month - 1]} '${String(r.year).slice(-2)}`,
    profit: r.profit,
    pct:    r.pct,
    fill:   r.profit >= 0 ? "#00e5a0" : "#ff6b6b",
  }));

  // Profit factor / avg holding time — prefer whatever the backend sends,
  // fall back to a client-side computation from the trade list.
  const distributionData = computeTradeDistribution(bt?.trades);
  const bestWorst = computeBestWorstTrade(bt?.trades);

  const tradeStats  = computeTradeStats(bt?.trades);
  const profitFactor = m?.profit_factor       ?? tradeStats?.profitFactor;
  const avgHoldDays  = m?.avg_holding_days    ?? tradeStats?.avgHoldingDays;

  const riskStars = m ? riskScoreStars(m.max_drawdown) : 0;

  const strategyScore = m
    ? computeStrategyScore({
        winRate:      m.win_rate,
        profitFactor,
        sharpe:       m.sharpe_ratio,
        maxDrawdown:  m.max_drawdown,
        totalReturn:  m.total_return,
      })
    : null;
  const strategyStars = strategyScore != null ? Math.max(1, Math.round(strategyScore / 20)) : 0;

  // Risk-per-trade can live in a few different shapes depending on how the
  // strategy was generated — check the common ones.
  const riskInfo =
    (stg?.risk && typeof stg.risk === "object" && stg.risk) ||
    (stg?.risk_management && typeof stg.risk_management === "object" && stg.risk_management) ||
    null;
  const riskPerTrade =
    riskInfo?.risk_percent != null
      ? `${riskInfo.risk_percent}%`
      : frm?.risk_per_trade != null
      ? `${frm.risk_per_trade}%`
      : typeof stg?.risk_per_trade === "number" || typeof stg?.risk_per_trade === "string"
      ? `${stg.risk_per_trade}%`
      : "—";

  const hasBacktest = !!bt;
  const hasStrategy = !!stg;

  return (
    <div className="an-page">

      {/* Hero */}
      <div className="an-hero">
        <img
          src="https://images.unsplash.com/photo-1518186285589-2f7649de83e0?w=1400&auto=format&fit=crop&q=70"
          alt="Analytics"
          className="an-hero-img"
        />
        <div className="an-hero-overlay" />
        <div className="an-hero-content">
          <span className="an-hero-badge">📈 Analytics</span>
          <h1>Strategy Analytics</h1>
          <p>Backtest performance + strategy overview in one place</p>
        </div>
      </div>

      <div className="an-body">

        {/* ── Empty state ─────────────────────────────────────────────────── */}
        {!hasStrategy && !hasBacktest && (
          <div className="an-empty">
            <div className="an-empty-icon">📊</div>
            <h2>No data yet</h2>
            <p>Generate a strategy and run a backtest to see your analytics here.</p>
            <div className="an-empty-btns">
              <button
                className="an-cta-btn"
                onClick={() => navigate("/strategy-generator")}
              >
                ✨ Generate Strategy
              </button>
              <button
                className="an-cta-btn outline"
                onClick={() => navigate("/backtesting")}
              >
                📊 Run Backtest
              </button>
            </div>
          </div>
        )}

        {/* ══════════════════════════════════════════════════════════════════
            SECTION 1 — STRATEGY OVERVIEW
        ══════════════════════════════════════════════════════════════════ */}
        {hasStrategy && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Strategy Overview</h2>
              <button
                className="an-action-link"
                onClick={() => navigate("/strategy-generator")}
              >
                View Strategy →
              </button>
            </div>

            {/* Strategy meta */}
            <div className="an-strategy-card">
              <div className="an-strategy-left">
                <span className="an-strategy-tag">
                  {frm?.deployment || stg?.deployment_target || "—"}
                </span>
                <h3>{stg?.name || "Unnamed Strategy"}</h3>
                <p>{stg?.description || "—"}</p>
              </div>
              <div className="an-strategy-right">
                <div className="an-strategy-detail">
                  <span className="an-detail-label">Market</span>
                  <span className="an-detail-value">{frm?.market || "—"}</span>
                </div>
                <div className="an-strategy-detail">
                  <span className="an-detail-label">Symbol</span>
                  <span className="an-detail-value">{frm?.symbol || "—"}</span>
                </div>
                <div className="an-strategy-detail">
                  <span className="an-detail-label">Timeframe</span>
                  <span className="an-detail-value">{frm?.timeframe || "—"}</span>
                </div>
                <div className="an-strategy-detail">
                  <span className="an-detail-label">Mode</span>
                  <span className="an-detail-value">{frm?.trading_mode || "—"}</span>
                </div>
              </div>
            </div>

            {/* Indicators used */}
            {stg?.indicators?.length > 0 && (
              <div className="an-indicators-row">
                <span className="an-indicators-label">Indicators:</span>
                {stg.indicators.map((ind) => (
                  <span key={ind} className="an-badge">{ind}</span>
                ))}
              </div>
            )}
          </section>
        )}

        {/* ══════════════════════════════════════════════════════════════════
            SECTION 2 — BACKTEST PERFORMANCE METRICS
        ══════════════════════════════════════════════════════════════════ */}
        {hasBacktest && m && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Backtest Performance</h2>
              <span className="an-section-meta">
                {bt.symbol} · {bt.start_date} → {bt.end_date} · {bt.data_points} candles
              </span>
            </div>

            {/* Key metrics grid */}
            <div className="an-stats-grid">
              <StatCard
                icon="📈"
                label="Total Return"
                value={`${m.total_return >= 0 ? "+" : ""}${m.total_return}%`}
                color={m.total_return >= 0 ? "#00e5a0" : "#ff6b6b"}
                sub={`${cur}${Number(m.initial_capital).toLocaleString()} → ${cur}${Number(m.final_value).toLocaleString()}`}
              />
              <StatCard
                icon="🎯"
                label="Win Rate"
                value={`${m.win_rate}%`}
                color={m.win_rate >= 50 ? "#00e5a0" : "#fb923c"}
                sub={`${m.winning_trades}W / ${m.losing_trades}L`}
              />
              <StatCard
                icon="📉"
                label="Max Drawdown"
                value={`${m.max_drawdown}%`}
                color="#ff6b6b"
                sub="Worst peak-to-trough"
              />
              <StatCard
                icon="⚡"
                label="Sharpe Ratio"
                value={Number(m.sharpe_ratio).toFixed(2)}
                color={m.sharpe_ratio >= 1 ? "#00e5a0" : "#fb923c"}
                sub={m.sharpe_ratio >= 1 ? "Good risk-adjusted return" : "Below 1 — review risk"}
              />
              <StatCard
                icon="🔄"
                label="Total Trades"
                value={m.total_trades}
                color="#a78bfa"
                sub={`Avg win ${m.avg_win}% / Avg loss ${m.avg_loss}%`}
              />
              <StatCard
                icon="💰"
                label="Final Value"
                value={`${cur}${Number(m.final_value).toLocaleString()}`}
                color="#4f9eff"
                sub={`Started with ${cur}${Number(m.initial_capital).toLocaleString()}`}
              />
            </div>

            {/* ── Chart 1: Equity Curve (Line) ─────────────────────────── */}
            {equityData.length > 0 && (
              <div className="an-chart-card">
                <div className="an-chart-header">
                  <h3>Equity Curve</h3>
                  <span className="an-chart-sub">Portfolio value over time</span>
                </div>
                <ResponsiveContainer width="100%" height={280}>
                  <LineChart
                    data={equityData}
                    margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                      tickLine={false}
                      axisLine={{ stroke: "rgba(255,255,255,0.07)" }}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v) => `${cur}${v.toLocaleString()}`}
                      width={85}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "#1a1d26",
                        border: "1px solid rgba(255,255,255,0.1)",
                        borderRadius: "8px", fontSize: "0.8rem",
                      }}
                      formatter={(v) => [`${cur}${Number(v).toLocaleString()}`, "Portfolio"]}
                      labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                      itemStyle={{ color: "#f5f6fa" }}
                    />
                    <ReferenceLine
                      y={m.initial_capital}
                      stroke="rgba(255,255,255,0.15)"
                      strokeDasharray="4 4"
                      label={{
                        value: "Start",
                        fill: "rgba(255,255,255,0.25)",
                        fontSize: 10,
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="equity"
                      stroke="#00e5a0"
                      strokeWidth={2}
                      dot={false}
                      name="Portfolio Value"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* ── Drawdown Chart ─────────────────────────────────────────── */}
            {drawdownData.length > 0 && (
              <div className="an-chart-card">
                <div className="an-chart-header">
                  <h3>Drawdown</h3>
                  <span className="an-chart-sub">Peak-to-trough decline over time</span>
                </div>
                <ResponsiveContainer width="100%" height={200}>
                  <LineChart
                    data={drawdownData}
                    margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                      tickLine={false}
                      axisLine={{ stroke: "rgba(255,255,255,0.07)" }}
                      interval="preserveStartEnd"
                    />
                    <YAxis
                      tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v) => `${v.toFixed(0)}%`}
                      width={50}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "#1a1d26",
                        border: "1px solid rgba(255,255,255,0.1)",
                        borderRadius: "8px", fontSize: "0.8rem",
                      }}
                      formatter={(v) => [`${Number(v).toFixed(2)}%`, "Drawdown"]}
                      labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                      itemStyle={{ color: "#f5f6fa" }}
                    />
                    <ReferenceLine y={0} stroke="rgba(255,255,255,0.15)" />
                    <Line
                      type="monotone"
                      dataKey="drawdown"
                      stroke="#ff6b6b"
                      strokeWidth={2}
                      dot={false}
                      name="Drawdown"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* ── Chart 2: Per-Trade / Monthly P&L Bars ──────────────────── */}
            {(tradeBarData.length > 0 || monthlyBarData.length > 0) && (
              <div className="an-chart-card">
                <div className="an-chart-header">
                  <h3>Trade P&amp;L</h3>
                  <div className="an-chart-tabs">
                    <button
                      className={`an-chart-tab ${pnlView === "trade" ? "active" : ""}`}
                      onClick={() => setPnlView("trade")}
                    >
                      Per Trade
                    </button>
                    <button
                      className={`an-chart-tab ${pnlView === "monthly" ? "active" : ""}`}
                      onClick={() => setPnlView("monthly")}
                    >
                      Monthly
                    </button>
                  </div>
                </div>
                <span className="an-chart-sub">
                  {pnlView === "trade"
                    ? "Profit/loss % per trade — green = win, red = loss"
                    : "Net profit per calendar month — green = gain, red = loss"}
                </span>

                {pnlView === "trade" ? (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart
                      data={tradeBarData}
                      margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                      <XAxis
                        dataKey="name"
                        tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                        tickLine={false}
                        axisLine={{ stroke: "rgba(255,255,255,0.07)" }}
                      />
                      <YAxis
                        tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(v) => `${v}%`}
                        width={45}
                      />
                      <Tooltip
                        contentStyle={{
                          background: "#1a1d26",
                          border: "1px solid rgba(255,255,255,0.1)",
                          borderRadius: "8px", fontSize: "0.8rem",
                        }}
                        formatter={(v, _, props) => [
                          `${v >= 0 ? "+" : ""}${v}%`,
                          `Trade ${props.payload.name} · ${props.payload.reason}`,
                        ]}
                        labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                        itemStyle={{ color: "#f5f6fa" }}
                      />
                      <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" />
                      <Bar dataKey="pnl" radius={[3, 3, 0, 0]}>
                        {tradeBarData.map((entry, i) => (
                          <Cell key={i} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <ResponsiveContainer width="100%" height={220}>
                    <BarChart
                      data={monthlyBarData}
                      margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                      <XAxis
                        dataKey="name"
                        tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                        tickLine={false}
                        axisLine={{ stroke: "rgba(255,255,255,0.07)" }}
                        interval="preserveStartEnd"
                      />
                      <YAxis
                        tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(v) => `${cur}${v.toLocaleString()}`}
                        width={70}
                      />
                      <Tooltip
                        contentStyle={{
                          background: "#1a1d26",
                          border: "1px solid rgba(255,255,255,0.1)",
                          borderRadius: "8px", fontSize: "0.8rem",
                        }}
                        formatter={(v, _, props) => [
                          `${cur}${Number(v).toLocaleString()} (${props.payload.pct >= 0 ? "+" : ""}${props.payload.pct.toFixed(2)}%)`,
                          props.payload.name,
                        ]}
                        labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                        itemStyle={{ color: "#f5f6fa" }}
                      />
                      <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" />
                      <Bar dataKey="profit" radius={[3, 3, 0, 0]}>
                        {monthlyBarData.map((entry, i) => (
                          <Cell key={i} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            )}

            {/* ── Chart 3: Win vs Loss Bar ──────────────────────────────── */}
            {wlData.length > 0 && m.total_trades > 0 && (
              <div className="an-chart-card an-chart-half">
                <div className="an-chart-header">
                  <h3>Win / Loss Split</h3>
                  <span className="an-chart-sub">Number of trades</span>
                </div>
                <ResponsiveContainer width="100%" height={200}>
                  <BarChart
                    data={wlData}
                    margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                    <XAxis
                      dataKey="name"
                      tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 11 }}
                      tickLine={false}
                      axisLine={false}
                    />
                    <YAxis
                      tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                      tickLine={false}
                      axisLine={false}
                      allowDecimals={false}
                      width={30}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "#1a1d26",
                        border: "1px solid rgba(255,255,255,0.1)",
                        borderRadius: "8px", fontSize: "0.8rem",
                      }}
                      formatter={(v, name) => [`${v} trades`, name]}
                      labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                      itemStyle={{ color: "#f5f6fa" }}
                    />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                      {wlData.map((entry, i) => (
                        <Cell key={i} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>

                {/* Avg win / loss summary beside chart */}
                <div className="an-wl-summary">
                  <div className="an-wl-item">
                    <span className="an-wl-dot win" />
                    <div>
                      <span className="an-wl-label">Avg Win</span>
                      <span className="an-wl-val win-val">+{m.avg_win}%</span>
                    </div>
                  </div>
                  <div className="an-wl-item">
                    <span className="an-wl-dot loss" />
                    <div>
                      <span className="an-wl-label">Avg Loss</span>
                      <span className="an-wl-val loss-val">{m.avg_loss}%</span>
                    </div>
                  </div>
                  <div className="an-wl-item">
                    <span className="an-wl-dot neutral" />
                    <div>
                      <span className="an-wl-label">Expectancy</span>
                      <span
                        className="an-wl-val"
                        style={{
                          color:
                            m.win_rate / 100 * m.avg_win +
                            (1 - m.win_rate / 100) * m.avg_loss >= 0
                              ? "#00e5a0"
                              : "#ff6b6b",
                        }}
                      >
                        {(
                          (m.win_rate / 100) * m.avg_win +
                          (1 - m.win_rate / 100) * m.avg_loss
                        ).toFixed(2)}%
                      </span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* No backtest trades message */}
            {bt && m.total_trades === 0 && (
              <div className="an-no-trades">
                <span>ℹ️</span>
                <p>
                  The backtest ran but generated 0 trades. The strategy conditions
                  may be too strict for the selected date range or symbol.
                  Try a wider date range or different symbol.
                </p>
              </div>
            )}

          </section>
        )}



        {/* ══════════════════════════════════════════════════════════════════
            SECTION 4 — RISK ANALYSIS
        ══════════════════════════════════════════════════════════════════ */}
        {hasBacktest && m && m.total_trades > 0 && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Risk Analysis</h2>
              <span className="an-section-meta">How much risk this strategy is taking on</span>
            </div>
            <div className="an-stats-grid">
              <StatCard
                icon="🛡️"
                label="Risk Score"
                value={starString(riskStars)}
                color="#4f9eff"
                sub="Lower drawdown → higher score"
              />
              <StatCard
                icon="🎚️"
                label="Risk Per Trade"
                value={riskPerTrade}
                color="#a78bfa"
              />
              <StatCard
                icon="⚖️"
                label="Profit Factor"
                value={Number.isFinite(profitFactor) ? profitFactor.toFixed(2) : "∞"}
                color={profitFactor >= 1.5 ? "#00e5a0" : "#fb923c"}
              />
              <StatCard
                icon="⚡"
                label="Sharpe Ratio"
                value={Number(m.sharpe_ratio).toFixed(2)}
                color={m.sharpe_ratio >= 1 ? "#00e5a0" : "#fb923c"}
              />
              <StatCard
                icon="📉"
                label="Max Drawdown"
                value={`${m.max_drawdown}%`}
                color="#ff6b6b"
              />
              <StatCard
                icon="⏱️"
                label="Average Hold"
                value={avgHoldDays != null ? `${avgHoldDays.toFixed(1)}d` : "—"}
                color="#4f9eff"
              />
            </div>
          </section>
        )}

        {/* ══════════════════════════════════════════════════════════════════
            SECTION 5 — STRATEGY SCORE
        ══════════════════════════════════════════════════════════════════ */}
        {hasBacktest && m && m.total_trades > 0 && strategyScore != null && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Strategy Score</h2>
              <span className="an-section-meta">
                Composite rating from win rate, profit factor, Sharpe, drawdown &amp; return
              </span>
            </div>
            <div className="an-score-card">
              <div className="an-score-main">
                <span className="an-score-stars">{starString(strategyStars)}</span>
                <span className="an-score-value">
                  {strategyScore}<span className="an-score-max">/100</span>
                </span>
                <span className="an-score-tag">
                  {strategyScore >= 80 ? "Excellent" :
                   strategyScore >= 60 ? "Good" :
                   strategyScore >= 40 ? "Fair" : "Needs Work"}
                </span>
              </div>
              <div className="an-score-breakdown">
                <div className="an-score-row"><span>Win Rate</span><strong>{m.win_rate}%</strong></div>
                <div className="an-score-row">
                  <span>Profit Factor</span>
                  <strong>{Number.isFinite(profitFactor) ? profitFactor.toFixed(2) : "∞"}</strong>
                </div>
                <div className="an-score-row"><span>Sharpe Ratio</span><strong>{Number(m.sharpe_ratio).toFixed(2)}</strong></div>
                <div className="an-score-row"><span>Max Drawdown</span><strong>{m.max_drawdown}%</strong></div>
                <div className="an-score-row">
                  <span>Total Return</span>
                  <strong>{m.total_return >= 0 ? "+" : ""}{m.total_return}%</strong>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* ══════════════════════════════════════════════════════════════════
            SECTION 6 — TRADE DISTRIBUTION
        ══════════════════════════════════════════════════════════════════ */}
        {hasBacktest && m && m.total_trades > 0 && distributionData.some((d) => d.count > 0) && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Trade Distribution</h2>
              <span className="an-section-meta">Number of trades by P&amp;L range</span>
            </div>
            <div className="an-chart-card">
              <div className="an-chart-header">
                <h3>P&amp;L Histogram</h3>
                <span className="an-chart-sub">
                  How trade outcomes are spread across profit/loss ranges
                </span>
              </div>
              <ResponsiveContainer width="100%" height={240}>
                <BarChart
                  data={distributionData}
                  margin={{ top: 10, right: 20, left: 0, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.04)" />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "rgba(255,255,255,0.3)", fontSize: 10 }}
                    tickLine={false}
                    axisLine={{ stroke: "rgba(255,255,255,0.07)" }}
                  />
                  <YAxis
                    tick={{ fill: "rgba(255,255,255,0.25)", fontSize: 10 }}
                    tickLine={false}
                    axisLine={false}
                    allowDecimals={false}
                    width={30}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "#1a1d26",
                      border: "1px solid rgba(255,255,255,0.1)",
                      borderRadius: "8px", fontSize: "0.8rem",
                    }}
                    formatter={(v) => [`${v} trade${v === 1 ? "" : "s"}`, "Count"]}
                    labelFormatter={(l) => `${l}% P&L`}
                    labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                    itemStyle={{ color: "#f5f6fa" }}
                  />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {distributionData.map((entry, i) => (
                      <Cell key={i} fill={entry.min >= 0 ? "#00e5a0" : "#ff6b6b"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        )}

        {/* ══════════════════════════════════════════════════════════════════
            SECTION 7 — BEST / WORST TRADE
        ══════════════════════════════════════════════════════════════════ */}
        {hasBacktest && m && m.total_trades > 0 && bestWorst && (
          <section className="an-section">
            <div className="an-section-header">
              <h2>Best &amp; Worst Trade</h2>
              <span className="an-section-meta">Top and bottom outcomes this backtest</span>
            </div>
            <div className="an-highlight-card">
              <div className="an-highlight-side">
                <span className="an-highlight-label">🏆 Best Trade</span>
                <span className="an-highlight-value" style={{ color: "#00e5a0" }}>
                  {Number(bestWorst.best.profit_pct) >= 0 ? "+" : ""}
                  {bestWorst.best.profit_pct}%
                </span>
                <span className="an-highlight-meta">
                  {formatDateShort(bestWorst.best.exit_date || bestWorst.best.entry_date)}
                  {bt?.symbol ? ` · ${bt.symbol}` : ""}
                </span>
              </div>
              <div className="an-highlight-side">
                <span className="an-highlight-label">💀 Worst Trade</span>
                <span className="an-highlight-value" style={{ color: "#ff6b6b" }}>
                  {Number(bestWorst.worst.profit_pct) >= 0 ? "+" : ""}
                  {bestWorst.worst.profit_pct}%
                </span>
                <span className="an-highlight-meta">
                  {formatDateShort(bestWorst.worst.exit_date || bestWorst.worst.entry_date)}
                  {bt?.symbol ? ` · ${bt.symbol}` : ""}
                </span>
              </div>
            </div>
          </section>
        )}

        {/* Prompt to run backtest if strategy exists but no backtest yet */}
        {hasStrategy && !hasBacktest && (
          <div className="an-prompt-card">
            <span className="an-prompt-icon">📊</span>
            <div>
              <h3>Run a Backtest to see performance analytics</h3>
              <p>
                You have a strategy saved ({stg?.name || "Unnamed"}) but haven't
                run a backtest yet. Go to Backtesting and select a date range.
              </p>
            </div>
            <button
              className="an-cta-btn"
              onClick={() => navigate("/backtesting")}
            >
              Run Backtest →
            </button>
          </div>
        )}

      </div>
    </div>
  );
}