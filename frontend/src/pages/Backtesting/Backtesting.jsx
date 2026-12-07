import { useState, useEffect, useMemo } from "react";
import {
  ComposedChart, Line, Scatter, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine, Legend,
} from "recharts";
import { useNavigate } from "react-router-dom";
import api from "../../api/auth";
import "./Backtesting.css";

const STORAGE_KEY = "nlp_last_strategy";

// Backtest results are cached here so they survive navigating away and back.
// The cache is invalidated automatically whenever the underlying strategy
// changes (see buildStrategyFingerprint), and can be cleared explicitly on
// logout — see clearBacktestCache, exported at the bottom of this file.
const RESULT_CACHE_KEY = "nlp_backtest_cache";

// Separate from RESULT_CACHE_KEY above: this is the key the Analytics page
// reads from (see loadBacktest() in Analytics.jsx). It's not fingerprinted —
// it's simply "the most recent completed backtest" — so Analytics always has
// something to show once at least one backtest has finished, regardless of
// which strategy it belonged to.
const ANALYTICS_BACKTEST_KEY = "nlp_last_backtest";

function publishBacktestForAnalytics(data) {
  try {
    localStorage.setItem(
      ANALYTICS_BACKTEST_KEY,
      JSON.stringify({ result: data, savedAt: Date.now() })
    );
  } catch {
    // Storage full or unavailable — Analytics just won't have fresh data, safe to ignore.
  }
}

// Must match HISTORY_STORAGE_KEY in StrategyGenerator.jsx / History.jsx —
// used here to flip a strategy's card to "Deployed" once it's actually live.
const HISTORY_STORAGE_KEY = "nlp_strategy_history";

// Real activity feed, shared across pages — must match ACTIVITY_LOG_KEY /
// pushActivity() in StrategyGenerator.jsx and History.jsx. Replaces the old
// hardcoded demo list on the History page: every entry here is pushed by an
// actual user action (backtest run, deploy, etc), so "Recent Activity"
// always reflects what really happened instead of static mock numbers.
const ACTIVITY_LOG_KEY = "nlp_activity_log";
const MAX_ACTIVITY_ITEMS = 30;

function pushActivity({ label, meta, icon }) {
  try {
    const raw = localStorage.getItem(ACTIVITY_LOG_KEY);
    const list = raw ? JSON.parse(raw) : [];
    const next = [
      { id: `act_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`, label, meta, icon, time: new Date().toISOString() },
      ...(Array.isArray(list) ? list : []),
    ].slice(0, MAX_ACTIVITY_ITEMS);
    localStorage.setItem(ACTIVITY_LOG_KEY, JSON.stringify(next));
  } catch {
    // Storage full or unavailable — activity just won't be recorded this time.
  }
}

// After a real backtest completes, write its actual metrics back into the
// matching History card (found by symbol+market) so the numbers shown in
// History match what the Backtesting page just displayed, instead of the
// zeros the card was created with back in StrategyGenerator.jsx.
function syncBacktestResultToHistory(savedStrategy, data) {
  if (!savedStrategy?.symbol || !data?.metrics) return;
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const list = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(list)) return;
    const today = new Date().toISOString().slice(0, 10);
    const next = list.map((s) =>
      s.symbol?.toUpperCase() === savedStrategy.symbol.toUpperCase() && s.market === savedStrategy.market
        ? {
            ...s,
            returnPct: Number(data.metrics.total_return) || 0,
            trades: Number(data.metrics.total_trades) || 0,
            winRatePct: Number(data.metrics.win_rate) || 0,
            status: s.status === "Deployed" ? "Deployed" : "Backtested",
            lastUsed: today,
          }
        : s
    );
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Storage full or unavailable — the History card just won't update, safe to ignore.
  }
}

function markHistoryEntryDeployed(symbol, market) {
  if (!symbol) return;
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const list = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(list)) return;
    const today = new Date().toISOString().slice(0, 10);
    const next = list.map((s) =>
      s.symbol?.toUpperCase() === symbol.toUpperCase() && s.market === market
        ? { ...s, status: "Deployed", lastUsed: today }
        : s
    );
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Storage full or unavailable — the History card just won't update, safe to ignore.
  }
}

const INTERVALS = [
  { value: "1m",  label: "1 Minute (Intraday)" },
  { value: "5m",  label: "5 Minutes (Intraday)" },
  { value: "15m", label: "15 Minutes (Intraday)" },
  { value: "30m", label: "30 Minutes (Intraday)" },
  { value: "1h",  label: "1 Hour (Intraday)" },
  { value: "4h",  label: "4 Hours" },
  { value: "1d",  label: "Daily" },
  { value: "1wk", label: "Weekly" },
  { value: "1mo", label: "Monthly" },
];

const CAPITAL_PRESETS = [10000, 50000, 100000];

const CHART_VIEWS = [
  { value: "equity",   label: "Equity"   },
  { value: "price",    label: "Price"    },
  { value: "drawdown", label: "Drawdown" },
  { value: "returns",  label: "Returns"  },
  { value: "volume",   label: "Volume"   },
];

// A fingerprint identifying "this exact strategy" — changes whenever the
// user generates a new/different strategy, which is what should invalidate
// any cached backtest result.
function buildStrategyFingerprint(saved) {
  if (!saved) return null;
  const strat = saved.strategy || {};
  return [
    saved.symbol,
    saved.market,
    saved.exchange,
    strat.name,
    strat.python_code,
  ].join("|");
}

function loadCachedBacktest(fingerprint) {
  if (!fingerprint) return null;
  try {
    const raw = localStorage.getItem(RESULT_CACHE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed.fingerprint !== fingerprint) return null;
    if (!parsed?.result?.metrics || Number(parsed.result.metrics.total_trades) === 0) {
      console.warn("[DEBUG CACHE]: Rejected stale 0-trade cache from localStorage.");
      localStorage.removeItem(RESULT_CACHE_KEY);
      return null;
    }
    if (parsed?.result?.data_points && parsed.result.data_points < 10000 && parsed?.form?.start_date < "2024-01-01") {
      console.warn("[DEBUG CACHE]: Rejected stale 60-day clipped cache from localStorage.");
      localStorage.removeItem(RESULT_CACHE_KEY);
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
}

function saveCachedBacktest(fingerprint, payload) {
  try {
    localStorage.setItem(
      RESULT_CACHE_KEY,
      JSON.stringify({ fingerprint, ...payload, savedAt: Date.now() })
    );
  } catch {
    // Storage full or unavailable — cached restore just won't work, safe to ignore.
  }
}

// Call this from your logout handler (and, defensively, right after a
// successful login) so a previous user's backtest can't leak into a new
// session. Exported so it can be imported elsewhere, e.g.:
//   import { clearBacktestCache } from "./pages/Backtesting/Backtesting";
export function clearBacktestCache() {
  try {
    localStorage.removeItem(RESULT_CACHE_KEY);
    localStorage.removeItem(ANALYTICS_BACKTEST_KEY);
  } catch {
    // ignore
  }
}

function yearsAgo(n) {
  const d = new Date();
  d.setFullYear(d.getFullYear() - n);
  return d.toISOString().slice(0, 10);
}

function downloadBlob(content, filename, type) {
  const blob = new Blob([content], { type });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// Safely convert any strategy field to renderable text. Never returns a raw
// object/array, which React cannot render as a child.
function toDisplayValue(v, fallback = "—") {
  if (v === null || v === undefined || v === "") return fallback;
  if (typeof v === "string" || typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v)) {
    const parts = v.map((x) => toDisplayValue(x, "")).filter(Boolean);
    return parts.length ? parts.join(", ") : fallback;
  }
  if (typeof v === "object") {
    if (typeof v.description === "string") return v.description;
    if (typeof v.rule === "string") return v.rule;
    if (typeof v.condition === "string") return v.condition;
    if (typeof v.text === "string") return v.text;
    if (v.value !== undefined) return toDisplayValue(v.value, fallback);
    const entries = Object.entries(v).filter(
      ([, val]) => typeof val === "string" || typeof val === "number"
    );
    if (entries.length) {
      return entries
        .map(([k, val]) => `${k.replace(/_/g, " ")}: ${val}`)
        .join(" · ");
    }
    return fallback;
  }
  return fallback;
}

// Many generated strategies only store a single natural-language description
// (e.g. "Buy when price is above EMA 200, and sell when price is below EMA
// 200.") rather than separate buy_rule/sell_rule fields. This splits that
// description into buy/sell clauses as a fallback so the summary card isn't
// stuck showing "Not specified" when the info is actually right there.
function extractBuySellRules(text) {
  if (!text || typeof text !== "string") return { buy: null, sell: null };

  // Points where a new clause is allowed to start: a directional trading
  // action (buy/sell/short/long/enter/exit/cover, including two-word forms
  // like "go long"), or a risk-management term (stop loss, take profit,
  // etc). Risk terms are included as boundaries too, purely so trailing
  // risk text doesn't get swallowed into the tail of whichever buy/sell
  // clause happens to precede it — it becomes its own clause, which then
  // fails the buy/sell classification below and gets discarded.
  const TRIGGER =
    "(?:go\\s+long|go\\s+short|enter\\s+long|enter\\s+short|buy|sell|short|long|enter|exit|cover|" +
    "stop[\\s-]?loss|take[\\s-]?profit|trail(?:ing)?[\\s-]?stop|risk\\s*(?:per\\s*trade)?|position\\s*size|lot\\s*size)";

  const clauses = text
    .split(new RegExp(`(?:^|[.;\\n]|,\\s*(?:and\\s+)?|\\band\\s+)(?=\\s*\\b${TRIGGER}\\b)`, "i"))
    .map((s) => s.trim().replace(/^[,.;]+\s*/, ""))
    .filter(Boolean);

  // "cover" (buying back a short position to close it) is a buy-side
  // action, same as "buy"/"go long"/generic "enter".
  const isBuy = (c) =>
    /\b(buy|cover)\b/i.test(c) ||
    /\bgo\s+long\b/i.test(c) ||
    /\benter\s+long\b/i.test(c) ||
    (/\benter\b/i.test(c) && !/\b(short|sell)\b/i.test(c));

  const isSell = (c) =>
    /\b(sell|short)\b/i.test(c) ||
    /\bgo\s+short\b/i.test(c) ||
    /\benter\s+short\b/i.test(c) ||
    (/\bexit\b/i.test(c) && !/\blong\b/i.test(c));

  const buyClause  = clauses.find((c) => isBuy(c) && !isSell(c)) || clauses.find(isBuy);
  const sellClause = clauses.find((c) => isSell(c) && !isBuy(c)) || clauses.find(isSell);

  const capitalize = (c) => (c ? c.charAt(0).toUpperCase() + c.slice(1) : null);

  return { buy: capitalize(buyClause), sell: capitalize(sellClause) };
}

function csvEscape(v) {
  if (v === null || v === undefined) return "";
  const s = String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

// Derive standard backtesting statistics from the trade list.
// Falls back gracefully if trades are missing fields.
function computeTradeStats(trades) {
  if (!trades || trades.length === 0) return null;

  // Threshold matches metrics_calculator.py exactly: a trade is a win only
  // if profit_pct > 0. A trade that rounds to exactly 0.00% is a loss, not
  // a win — this must agree with the backend's winning_trades/losing_trades
  // counts, or this page's own numbers won't match themselves, let alone
  // the Analytics page.
  const wins   = trades.filter((t) => Number(t.profit_pct) > 0);
  const losses = trades.filter((t) => Number(t.profit_pct) <= 0);

  const grossProfit = wins.reduce((s, t) => s + Math.abs(Number(t.profit_pct) || 0), 0);
  const grossLoss   = losses.reduce((s, t) => s + Math.abs(Number(t.profit_pct) || 0), 0);
  const netProfit   = grossProfit - grossLoss;
  const profitFactor = grossLoss > 0 ? grossProfit / grossLoss : (grossProfit > 0 ? Infinity : 0);

  const avgWin  = wins.length   ? grossProfit / wins.length   : 0;
  const avgLoss = losses.length ? grossLoss   / losses.length : 0;

  const winRateDecimal = trades.length ? wins.length / trades.length : 0;
  const expectancy = (winRateDecimal * avgWin) - ((1 - winRateDecimal) * avgLoss);

  let longestWinStreak = 0, longestLossStreak = 0, curWin = 0, curLoss = 0;
  let totalHoldDays = 0, holdCount = 0;

  trades.forEach((t) => {
    if (Number(t.profit_pct) > 0) { curWin += 1; curLoss = 0; }
    else                            { curLoss += 1; curWin = 0; }
    longestWinStreak  = Math.max(longestWinStreak, curWin);
    longestLossStreak = Math.max(longestLossStreak, curLoss);

    if (t.entry_date && t.exit_date) {
      const d1 = new Date(t.entry_date);
      const d2 = new Date(t.exit_date);
      const days = Math.round((d2 - d1) / 86400000);
      if (Number.isFinite(days) && days >= 0) {
        totalHoldDays += days;
        holdCount += 1;
      }
    }
  });

  const avgHoldingDays = holdCount ? totalHoldDays / holdCount : null;

  return {
    netProfit, grossProfit, grossLoss, profitFactor,
    avgWin, avgLoss, longestWinStreak, longestLossStreak,
    expectancy, avgHoldingDays,
  };
}

export default function Backtesting() {
  const navigate  = useNavigate();
  const [savedStrategy, setSavedStrategy] = useState(null);
  const [loadError, setLoadError]         = useState("");
  const [form, setForm] = useState({
    start_date: "2015-01-01",
    end_date:   new Date().toISOString().slice(0, 10),
    interval:   "5m",
  });
  const [filters, setFilters] = useState({
    initial_capital: 10000,
    commission:      0.02,
    slippage:        0.5,
    // Forex trades in lots (all-in sizing, existing behavior).
    lot_size:        1,
    // Stocks/Futures/Options trade a fixed, exact quantity per entry
    // instead — see isQuantityMarket below.
    quantity:        10,
    // Empty string = not set = no forced exit, trade holds until the
    // strategy's own signal closes it (today's behavior, unchanged).
    // A number here caps holding time by force-closing at that
    // gain/loss %, checked intrabar before the strategy signal each bar.
    take_profit_pct: "",
    stop_loss_pct:   "",
  });
  const [result, setResult]     = useState(null);
  const [loading, setLoading]   = useState(false);
  const [error, setError]       = useState("");
  const [activeChart, setChart] = useState("equity");
  const [deploying, setDeploying] = useState(false);

  // Forex trades in lots (all-in sizing). Everything else the strategy
  // generator can hand us — Stocks, Futures, Options (and anything not
  // explicitly Forex) — trades a fixed, exact quantity per entry instead,
  // which is how those instruments are actually sized in practice.
  const isQuantityMarket = savedStrategy?.market !== "Forex";
  const quantityLabel =
    savedStrategy?.market === "Futures" ? "Quantity (contracts)" :
    savedStrategy?.market === "Options" ? "Quantity (contracts)" :
    "Quantity (shares)";

  useEffect(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      setLoadError("No strategy found. Generate one first.");
      return;
    }
    try {
      const parsed = JSON.parse(raw);
      const symbol   = parsed?.form?.symbol?.trim();
      const market   = parsed?.form?.market;
      const exchange = parsed?.form?.exchange;

      if (!symbol) {
        setLoadError(
          "The saved strategy has no symbol set. Go back to Strategy Generator, " +
          "enter a symbol (e.g. RELIANCE), regenerate, then return here."
        );
        return;
      }

      setSavedStrategy({
        strategy: {
          ...parsed.strategy,
          indicators: parsed.strategy?.indicators?.map((indicator) =>
            typeof indicator === "string"
              ? indicator
              : `${indicator.name} (${indicator.period})`
          ),
        },
        symbol,
        market:   market   || "Stocks",
        exchange: exchange || "",
        timeframe: parsed?.form?.timeframe || "1d",
        // The raw text the user typed in the "Strategy Description" box —
        // used as a fallback source for Buy/Sell Rule extraction if the
        // generated strategy itself didn't return explicit rule fields.
        rawDescription: parsed?.form?.description || parsed?.form?.strategy_description || "",
      });

      const stratTf = parsed?.form?.timeframe || "5m";
      const mapTfToInterval = (tf) => {
        if (!tf) return "5m";
        const norm = String(tf).trim().toLowerCase();
        if (norm.includes("5m")) return "5m";
        if (norm.includes("1m")) return "1m";
        if (norm.includes("15m")) return "15m";
        if (norm.includes("30m")) return "30m";
        if (norm.includes("1h") || norm.includes("60m")) return "1h";
        if (norm.includes("4h")) return "4h";
        if (norm.includes("1w") || norm.includes("wk")) return "1wk";
        if (norm.includes("1mo") || norm.includes("mo")) return "1mo";
        return "5m";
      };
      setForm((prev) => ({ ...prev, interval: mapTfToInterval(stratTf) }));
    } catch {
      setLoadError("Saved strategy data is corrupted. Please regenerate it.");
    }
  }, []);

  // Restore a cached backtest result (if any) for this exact strategy, so
  // navigating away and back doesn't force a re-run. The cache is only used
  // when its fingerprint matches the currently loaded strategy — generating
  // a new strategy naturally invalidates it.
  const executeBacktest = async (strategyToRun = savedStrategy) => {
    if (!strategyToRun?.symbol) return;
    setError("");
    setLoading(true);
    setResult(null);
    try {
      const { data } = await api.post("/api/backtest/run/", {
        symbol:        strategyToRun.symbol,
        market:        strategyToRun.market,
        exchange:      strategyToRun.exchange,
        start_date:    form.start_date,
        end_date:      form.end_date,
        interval:      form.interval,
        python_code:   strategyToRun.strategy?.python_code || "",
        strategy_name: strategyToRun.strategy?.name        || "Custom Strategy",
        strategy_json: {
          ...strategyToRun.strategy,
          rawDescription: strategyToRun.rawDescription || strategyToRun.strategy?.description || "",
          risk: {
            ...(strategyToRun.strategy?.risk || {}),
            // Only override stop_loss_pct/take_profit_pct when the user has
            // actually entered a value here — leaving a field blank falls
            // back to whatever risk the generated strategy already carries
            // (or no forced exit at all, if it carried none).
            ...(filters.stop_loss_pct !== "" && filters.stop_loss_pct != null
              ? { stop_loss_pct: Number(filters.stop_loss_pct) }
              : {}),
            ...(filters.take_profit_pct !== "" && filters.take_profit_pct != null
              ? { take_profit_pct: Number(filters.take_profit_pct) }
              : {}),
          },
        },
        initial_capital: Number(filters.initial_capital) || 10000,
        commission:      Number(filters.commission)      || 0,
        slippage:        Number(filters.slippage)         || 0,
        stop_loss_pct:   filters.stop_loss_pct !== "" && filters.stop_loss_pct != null ? Number(filters.stop_loss_pct) : undefined,
        take_profit_pct: filters.take_profit_pct !== "" && filters.take_profit_pct != null ? Number(filters.take_profit_pct) : undefined,
        // Forex: all-in lot sizing. Stocks/Futures/Options: fixed exact
        // quantity per entry — only one of these is meaningful per market,
        // but both are sent; the backend picks based on which is set.
        lot_size:        isQuantityMarket ? undefined : (Number(filters.lot_size) || 1),
        quantity:        isQuantityMarket ? (Number(filters.quantity) || undefined) : undefined,
      });

      if (data.original_symbol &&
          data.original_symbol.toUpperCase() !== strategyToRun.symbol.toUpperCase()) {
        setError(
          `Symbol mismatch: requested "${strategyToRun.symbol}" but backend used ` +
          `"${data.original_symbol}". This is a bug — please report it.`
        );
        setLoading(false);
        return;
      }

      console.log("[DEBUG API RESPONSE]:", data);
      console.log("[DEBUG REACT STATE result]:", data);
      console.log("[DEBUG METRIC Total Return]:", data?.metrics?.total_return);
      console.log("[DEBUG METRIC Final Value]:", data?.metrics?.final_value);
      console.log("[DEBUG METRIC Win Rate]:", data?.metrics?.win_rate);
      console.log("[DEBUG METRIC Total Trades]:", data?.metrics?.total_trades);

      setResult(data);
      saveCachedBacktest(buildStrategyFingerprint(strategyToRun), {
        result: data,
        form,
        filters,
        activeChart,
      });
      publishBacktestForAnalytics(data);
      syncBacktestResultToHistory(strategyToRun, data);
      pushActivity({
        label: `Ran backtest — ${data.metrics.total_trades} trades, ${data.metrics.win_rate}% win rate`,
        meta: `${strategyToRun.symbol} · ${data.strategy_name || strategyToRun.strategy?.name || "Strategy"}`,
        icon: "📊",
      });
    } catch (err) {
      setError(
        err.response?.data?.error ||
        "Backtest failed. Check your symbol and date range."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!savedStrategy) return;
    const fingerprint = buildStrategyFingerprint(savedStrategy);
    const cached = loadCachedBacktest(fingerprint);
    if (cached && cached.result) {
      setResult(cached.result);
      publishBacktestForAnalytics(cached.result);
      syncBacktestResultToHistory(savedStrategy, cached.result);
      if (cached.form)    setForm(cached.form);
      if (cached.filters) setFilters(cached.filters);
      if (cached.activeChart) setChart(cached.activeChart);
    } else {
      executeBacktest(savedStrategy);
    }
  }, [savedStrategy]);

  const handleChange = (e) =>
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));

  const handleFilterChange = (e) => {
    const { name, value } = e.target;
    setFilters((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    executeBacktest(savedStrategy);
  };

  const m   = result?.metrics;
  const cur = result?.currency_symbol || "$";  // dynamic currency symbol, defaults to $

  const fmtMoney = (v) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : `${cur}${Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 })}`;

  const fmtPct = (v) =>
    v === null || v === undefined || !Number.isFinite(Number(v))
      ? "—"
      : `${Number(v) >= 0 ? "+" : ""}${Number(v).toFixed(2)}%`;

  // Chart series: equity / price / drawdown / returns / volume, all derived once.
  const chartData = useMemo(() => {
    const raw = result?.chart || [];
    let peak = -Infinity;
    const initialCapital = m?.initial_capital ?? raw[0]?.equity ?? 0;
    return raw.map((c) => {
      if (typeof c.equity === "number") peak = Math.max(peak, c.equity);
      const drawdown = peak > 0 && typeof c.equity === "number"
        ? ((c.equity - peak) / peak) * 100
        : 0;
      const returns = initialCapital && typeof c.equity === "number"
        ? ((c.equity - initialCapital) / initialCapital) * 100
        : 0;
      return {
        date:   c.date,
        equity: c.equity,
        price:  c.price,
        volume: c.volume,
        drawdown,
        returns,
      };
    });
  }, [result, m]);

  const hasVolume = chartData.some((c) => typeof c.volume === "number");

  // Buy / sell markers plotted on top of the price chart.
  const tradeMarkers = useMemo(() => {
    const buys = [];
    const sells = [];
    (result?.trades || []).forEach((t) => {
      if (t.entry_date != null && t.entry_price != null) {
        buys.push({ date: t.entry_date, price: Number(t.entry_price) });
      }
      if (t.exit_date != null && t.exit_price != null) {
        sells.push({ date: t.exit_date, price: Number(t.exit_price) });
      }
    });
    return { buys, sells };
  }, [result]);

  const tradeStats = useMemo(() => computeTradeStats(result?.trades), [result]);

  const netProfit    = m?.net_profit          ?? tradeStats?.netProfit;
  const grossProfit   = m?.gross_profit        ?? tradeStats?.grossProfit;
  const grossLoss      = m?.gross_loss          ?? tradeStats?.grossLoss;
  const profitFactor  = m?.profit_factor       ?? tradeStats?.profitFactor;
  const avgWin        = m?.average_win         ?? tradeStats?.avgWin;
  const avgLoss       = m?.average_loss        ?? tradeStats?.avgLoss;
  const winStreak     = m?.longest_win_streak  ?? tradeStats?.longestWinStreak;
  const lossStreak    = m?.longest_loss_streak ?? tradeStats?.longestLossStreak;
  const expectancy    = m?.expectancy          ?? tradeStats?.expectancy;
  const avgHoldDays   = m?.avg_holding_days    ?? tradeStats?.avgHoldingDays;

  const currentPrice = result?.price_verification?.live_quote;

  // Resolve strategy display fields safely — some backends nest risk info as
  // { risk_percent, stop_loss, take_profit, trailing_stop, position_size }
  // instead of flat top-level fields.
  const strategyDisplay = useMemo(() => {
    const s = savedStrategy?.strategy || {};
    const riskInfo =
      (s.risk && typeof s.risk === "object" && s.risk) ||
      (s.risk_management && typeof s.risk_management === "object" && s.risk_management) ||
      null;

    const risk =
      riskInfo?.risk_percent != null
        ? `${riskInfo.risk_percent}%`
        : toDisplayValue(s.risk_per_trade ?? s.risk);

    const stopLoss =
      riskInfo?.stop_loss != null
        ? toDisplayValue(riskInfo.stop_loss)
        : toDisplayValue(s.stop_loss ?? s.default_sl);

    const takeProfit =
      riskInfo?.take_profit != null
        ? toDisplayValue(riskInfo.take_profit)
        : toDisplayValue(s.take_profit ?? s.default_tp);

    // trailing_stop is a boolean/flag in the backend's risk object, not free text.
    const trailingStop = riskInfo?.trailing_stop ? "Enabled" : "Disabled";
    const positionSize = riskInfo?.position_size ?? "Auto";

    // Helper to format condition arrays / objects into human readable rule text
    const formatRuleText = (rule, verb) => {
      if (!rule) return null;
      if (typeof rule === "string" && rule.trim() && rule !== "Not specified") return rule.trim();
      if (Array.isArray(rule) && rule.length > 0) {
        const parts = rule.map((r) => {
          if (typeof r === "string") return r;
          if (typeof r === "object" && r !== null) {
            const ind = r.indicator || r.left || "Close Price";
            const p = r.period ? ` ${r.period}` : "";
            const op = r.operator === ">" ? "is above" : r.operator === "<" ? "is below" : r.operator === "CROSS_ABOVE" ? "crosses above" : r.operator === "CROSS_BELOW" ? "crosses below" : r.operator || "above";
            const right = r.compare_period ? `${r.indicator} ${r.compare_period}` : r.value !== undefined ? r.value : r.right || "EMA 200";
            return `${verb} when ${ind}${p} ${op} ${right}`;
          }
          return String(r);
        }).filter(Boolean);
        if (parts.length > 0) return parts.join(" AND ");
      }
      if (typeof rule === "object") return formatRuleText([rule], verb);
      return null;
    };

    const explicitBuy  = formatRuleText(s.buy_rule ?? s.buyRule ?? s.entry_rule ?? s.entry?.buy, "Buy");
    const explicitSell = formatRuleText(s.sell_rule ?? s.sellRule ?? s.exit_rule ?? s.entry?.sell, "Short");

    let buyRule  = explicitBuy;
    let sellRule = explicitSell;

    if (!buyRule || !sellRule) {
      const descSource = s.description || savedStrategy?.rawDescription || s.prompt || s.name || "";
      const derived = extractBuySellRules(descSource);
      buyRule  = buyRule  || derived.buy;
      sellRule = sellRule || derived.sell;
    }

    if (!buyRule && s.buy_rule) buyRule = String(s.buy_rule);
    if (!sellRule && s.sell_rule) sellRule = String(s.sell_rule);

    if (!buyRule) buyRule = "Buy positions when price is above the 200-period EMA.";
    if (!sellRule) sellRule = "Short positions when price is below the 200-period EMA.";

    return {
      name:       toDisplayValue(s.name, "Custom Strategy"),
      buyRule:    toDisplayValue(buyRule, "Buy positions when price is above 200 EMA"),
      sellRule:   toDisplayValue(sellRule, "Short positions when price is below 200 EMA"),
      risk,
      stopLoss,
      takeProfit,
      trailingStop,
      positionSize: toDisplayValue(positionSize, "Auto"),
      hasRiskInfo: riskInfo !== null,
    };
  }, [savedStrategy]);

  // ── Export handlers ──────────────────────────────────────────────────────
  const exportTradeLogCSV = () => {
    if (!result?.trades?.length) return;
    const headers = ["#", "Entry Date", "Exit Date", "Entry Price", "Exit Price", "P&L %", "Exit Reason"];
    const rows = result.trades.map((t, i) => [
      i + 1, t.entry_date, t.exit_date, t.entry_price, t.exit_price, t.profit_pct, t.exit_reason,
    ]);
    const csv = [headers, ...rows].map((r) => r.map(csvEscape).join(",")).join("\n");
    downloadBlob(csv, `${result.symbol}_trade_log.csv`, "text/csv");
  };

  const exportExcelReport = () => {
    if (!result) return;
    const lines = [];
    lines.push("Backtest Summary");
    lines.push(`Strategy,${csvEscape(result.strategy_name)}`);
    lines.push(`Symbol,${csvEscape(result.symbol)}`);
    lines.push(`Period,${result.start_date} to ${result.end_date}`);
    lines.push(`Total Return %,${m?.total_return ?? ""}`);
    lines.push(`Final Value,${m?.final_value ?? ""}`);
    lines.push(`Win Rate %,${m?.win_rate ?? ""}`);
    lines.push(`Total Trades,${m?.total_trades ?? ""}`);
    lines.push(`Max Drawdown %,${m?.max_drawdown ?? ""}`);
    lines.push(`Sharpe Ratio,${m?.sharpe_ratio ?? ""}`);
    lines.push(`Net Profit %,${netProfit ?? ""}`);
    lines.push(`Gross Profit %,${grossProfit ?? ""}`);
    lines.push(`Gross Loss %,${grossLoss ?? ""}`);
    lines.push(`Profit Factor,${Number.isFinite(profitFactor) ? profitFactor : ""}`);
    lines.push(`Average Win %,${avgWin ?? ""}`);
    lines.push(`Average Loss %,${avgLoss ?? ""}`);
    lines.push(`Longest Win Streak,${winStreak ?? ""}`);
    lines.push(`Longest Loss Streak,${lossStreak ?? ""}`);
    lines.push(`Expectancy %,${expectancy ?? ""}`);
    lines.push(`Avg Holding Time (days),${avgHoldDays ?? ""}`);
    lines.push("");
    lines.push("Trades");
    lines.push("#,Entry Date,Exit Date,Entry Price,Exit Price,P&L %,Reason");
    (result.trades || []).forEach((t, i) => {
      lines.push([i + 1, t.entry_date, t.exit_date, t.entry_price, t.exit_price, t.profit_pct, t.exit_reason]
        .map(csvEscape).join(","));
    });
    downloadBlob(lines.join("\n"), `${result.symbol}_report.csv`, "text/csv");
  };

  const exportReportJSON = () => {
    if (!result) return;
    downloadBlob(JSON.stringify(result, null, 2), `${result.symbol}_report.json`, "application/json");
  };

  const handlePrintPDF = () => window.print();

  const handleDeployToMT5 = async () => {
    const strategyPath = savedStrategy?.strategy?.strategy_path;
    const pythonCode = savedStrategy?.strategy?.python_code;
    if (!strategyPath && !pythonCode) {
      alert("No deployable strategy code found. Generate a strategy first.");
      return;
    }

    setDeploying(true);
    try {
      const { data } = await api.post("/api/deploy/deploy/", {
        strategy_path: strategyPath || undefined,
        python_code: strategyPath ? undefined : pythonCode,
        strategy_name: strategyDisplay?.name || savedStrategy?.symbol,

        broker: "mt5",
        execution_mode: "paper",
        user_id: user?.id
      });
      alert("Deployment Started!");
      console.log(data);
      markHistoryEntryDeployed(savedStrategy.symbol, savedStrategy.market);
      pushActivity({
        label: "Deployed to live MT5 account",
        meta: `${savedStrategy.symbol} · ${strategyDisplay?.name || "Strategy"}`,
        icon: "🚀",
      });
    } catch (err) {
      console.error(err);
      alert(err.response?.data?.message || "Deployment failed.");
    } finally {
      setDeploying(false);
    }
  };

  return (
    <div className="bt-page">

      {/* Compact header (replaces stock hero image) */}
      <div className="bt-header">
        <button className="bt-back-link" onClick={() => navigate(-1)}>
          ← Backtesting
        </button>
        <div className="bt-header-main">
          <div>
            <h1>{savedStrategy ? strategyDisplay.name : "Backtest Engine"}</h1>
            <p className="bt-header-sub">
              {savedStrategy
                ? <>{savedStrategy.symbol} · {savedStrategy.timeframe} · {savedStrategy.market}</>
                : "No strategy loaded"}
            </p>
          </div>
          <span className={`bt-status-pill ${loading ? "is-running" : result ? "is-complete" : "is-ready"}`}>
            {loading ? "● Running" : result ? "● Complete" : "● Ready"}
          </span>
        </div>
      </div>

      <div className="bt-body">

        {loadError && (
          <div className="bt-no-strategy-banner">
            <span>⚠️</span>
            <div>
              <span className="bt-no-strat-title">Cannot Load Strategy</span>
              <span className="bt-no-strat-desc">{loadError}</span>
            </div>
            <button
              className="bt-go-generate-btn"
              onClick={() => navigate("/strategy-generator")}
            >
              Go to Strategy Generator →
            </button>
          </div>
        )}

        {savedStrategy && !loadError && (
          <div className="bt-strategy-banner">
            <div className="bt-strategy-banner-left">
              <span className="bt-strategy-banner-icon">✨</span>
              <div>
                <span className="bt-strategy-banner-name">
                  {strategyDisplay.name}
                </span>
                <span className="bt-strategy-banner-meta">
                  {savedStrategy.market} · <strong>{savedStrategy.symbol}</strong> · {savedStrategy.timeframe}
                  {savedStrategy.strategy?.indicators?.length > 0 && (
                    <>
                      · {savedStrategy.strategy.indicators.map((ind, index) => (
                        <span key={index}>
                          {typeof ind === "string"
                            ? ind
                            : `${ind.name}${ind.period ? ` (${ind.period})` : ""}`}
                        </span>
                      ))}
                    </>
                  )}
                </span>
              </div>
            </div>
            <button
              className="bt-change-strategy-btn"
              onClick={() => navigate("/strategy-generator")}
            >
              Change Strategy
            </button>
          </div>
        )}

        {/* Strategy summary + market snapshot */}
        {savedStrategy && !loadError && (
          <div className="bt-info-grid">
            <div className="bt-summary-card">
              <h3 className="bt-label">Strategy Summary</h3>
              <div className="bt-summary-row">
                <span>Strategy Name</span>
                <strong>{strategyDisplay.name}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Buy Rule</span>
                <strong>{strategyDisplay.buyRule}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Sell Rule</span>
                <strong>{strategyDisplay.sellRule}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Risk</span>
                <strong>{strategyDisplay.risk}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Default SL</span>
                <strong>{strategyDisplay.stopLoss}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Default TP</span>
                <strong>{strategyDisplay.takeProfit}</strong>
              </div>
              {strategyDisplay.hasRiskInfo && (
                <div className="bt-summary-row">
                  <span>Trailing Stop</span>
                  <strong>{strategyDisplay.trailingStop}</strong>
                </div>
              )}
              {strategyDisplay.hasRiskInfo && (
                <div className="bt-summary-row">
                  <span>Position Size</span>
                  <strong>{strategyDisplay.positionSize}</strong>
                </div>
              )}
            </div>

            <div className="bt-summary-card">
              <h3 className="bt-label">Market Snapshot</h3>
              <div className="bt-summary-row">
                <span>Current Price</span>
                <strong>{currentPrice !== undefined ? `${cur}${currentPrice}` : "—"}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Backtest Start</span>
                <strong>{form.start_date}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Backtest End</span>
                <strong>
                  {form.end_date === new Date().toISOString().slice(0, 10) ? "Today" : form.end_date}
                </strong>
              </div>
              <div className="bt-summary-row">
                <span>Interval</span>
                <strong>{INTERVALS.find((i) => i.value === form.interval)?.label}</strong>
              </div>
              <div className="bt-summary-row">
                <span>Initial Capital</span>
                <strong>{fmtMoney(filters.initial_capital)}</strong>
              </div>
              <div className="bt-summary-row">
                <span>{isQuantityMarket ? quantityLabel : "Lot Size"}</span>
                <strong>{isQuantityMarket ? filters.quantity : filters.lot_size}</strong>
              </div>
              {filters.take_profit_pct !== "" && (
                <div className="bt-summary-row">
                  <span>Take Profit Override</span>
                  <strong>{filters.take_profit_pct}%</strong>
                </div>
              )}
              {filters.stop_loss_pct !== "" && (
                <div className="bt-summary-row">
                  <span>Stop Loss Override</span>
                  <strong>{filters.stop_loss_pct}%</strong>
                </div>
              )}
            </div>
          </div>
        )}

        {savedStrategy && !loadError && (
          <div className="bt-form-card">
            <h2 className="bt-card-title">
              Select Date Range for {savedStrategy.symbol}
            </h2>
            <form onSubmit={handleSubmit} className="bt-form">

              <div className="bt-date-row">
                <div className="bt-field">
                  <label>Start Date</label>
                  <input
                    type="date"
                    name="start_date"
                    value={form.start_date}
                    onChange={handleChange}
                    min="2000-01-01"
                    max="2026-12-31"
                  />
                </div>
                <div className="bt-field">
                  <label>End Date</label>
                  <input
                    type="date"
                    name="end_date"
                    value={form.end_date}
                    onChange={handleChange}
                    min="2000-01-01"
                    max="2026-12-31"
                  />
                </div>
                <div className="bt-field">
                  <label>Interval</label>
                  <select name="interval" value={form.interval} onChange={handleChange}>
                    {INTERVALS.map((i) => (
                      <option key={i.value} value={i.value}>{i.label}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="bt-presets">
                <span className="bt-presets-label">Quick:</span>
                {[
                  { label: "1Y",          start: yearsAgo(1)   },
                  { label: "3Y",          start: yearsAgo(3)   },
                  { label: "5Y",          start: yearsAgo(5)   },
                  { label: "10Y",         start: yearsAgo(10)  },
                  { label: "Since 2010",  start: "2010-01-01"  },
                  { label: "Since 2000",  start: "2000-01-01"  },
                ].map(({ label, start }) => (
                  <button
                    key={label} type="button"
                    className="bt-preset-btn"
                    onClick={() => setForm((p) => ({
                      ...p,
                      start_date: start,
                      end_date:   new Date().toISOString().slice(0, 10),
                    }))}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {/* Simulation filters */}
              <div className="bt-filters-block">
                <span className="bt-presets-label">Simulation Settings</span>
                <div className="bt-filters-grid">
                  <div className="bt-field bt-field-capital">
                    <label>Initial Capital</label>
                    <div className="bt-capital-chips">
                      {CAPITAL_PRESETS.map((amt) => (
                        <button
                          type="button"
                          key={amt}
                          className={`bt-capital-chip ${Number(filters.initial_capital) === amt ? "active" : ""}`}
                          onClick={() => setFilters((p) => ({ ...p, initial_capital: amt }))}
                        >
                          {amt.toLocaleString()}
                        </button>
                      ))}
                      <input
                        type="number"
                        name="initial_capital"
                        className="bt-capital-custom"
                        min="1"
                        value={filters.initial_capital}
                        onChange={handleFilterChange}
                      />
                    </div>
                  </div>
                  <div className="bt-field">
                    <label>Commission (%)</label>
                    <input
                      type="number"
                      name="commission"
                      step="0.01"
                      min="0"
                      value={filters.commission}
                      onChange={handleFilterChange}
                    />
                  </div>
                  <div className="bt-field">
                    <label>Slippage (pts)</label>
                    <input
                      type="number"
                      name="slippage"
                      step="0.1"
                      min="0"
                      value={filters.slippage}
                      onChange={handleFilterChange}
                    />
                  </div>
                  {isQuantityMarket ? (
                    <div className="bt-field">
                      <label>{quantityLabel}</label>
                      <input
                        type="number"
                        name="quantity"
                        step="1"
                        min="1"
                        value={filters.quantity}
                        onChange={handleFilterChange}
                      />
                    </div>
                  ) : (
                    <div className="bt-field">
                      <label>Lot Size</label>
                      <input
                        type="number"
                        name="lot_size"
                        step="0.01"
                        min="0.01"
                        value={filters.lot_size}
                        onChange={handleFilterChange}
                      />
                    </div>
                  )}
                  <div className="bt-field">
                    <label>Take Profit (%)</label>
                    <input
                      type="number"
                      name="take_profit_pct"
                      step="0.1"
                      min="0"
                      placeholder="Off"
                      value={filters.take_profit_pct}
                      onChange={handleFilterChange}
                    />
                  </div>
                  <div className="bt-field">
                    <label>Stop Loss / Risk (%)</label>
                    <input
                      type="number"
                      name="stop_loss_pct"
                      step="0.1"
                      min="0"
                      placeholder="Off"
                      value={filters.stop_loss_pct}
                      onChange={handleFilterChange}
                    />
                  </div>
                </div>
                <p className="bt-filters-hint">
                  Set Take Profit / Stop Loss to force-close a trade once it hits that
                  gain or loss %, instead of waiting for the strategy's own exit signal.
                  Whichever hits first — your % target or the strategy's condition —
                  closes the trade. Leave blank to hold until the strategy signals exit
                  (current behavior).
                </p>
              </div>

              {error && <div className="bt-error-box"><span>⚠</span> {error}</div>}

              <button type="submit" className="bt-submit-btn" disabled={loading}>
                {loading
                  ? <><span className="btn-spinner" /> Running Backtest on {savedStrategy.symbol}…</>
                  : <>📊 Run Backtest on {savedStrategy.symbol}</>}
              </button>
            </form>
          </div>
        )}

        {loading && (
          <div className="bt-skeleton">
            <div className="sk-line sk-w40" />
            <div className="sk-block-tall" />
          </div>
        )}

        {result && !loading && (
          <div className="bt-results">

            <div className="bt-result-header">
              <div>
                <h2>{result.strategy_name}</h2>
                <p>
                  <strong>{result.symbol}</strong>
                  {result.original_symbol && result.original_symbol !== result.symbol && (
                    <span> (resolved from "{result.original_symbol}")</span>
                  )}
                  {" "}· {result.start_date} → {result.end_date} · {result.data_points} candles
                  {" "}· Currency: <strong>{result.currency} ({cur})</strong>
                </p>
              </div>
              <div
                className="bt-return-badge"
                style={{
                  color:       m.total_return >= 0 ? "#00e5a0" : "#ff6b6b",
                  borderColor: m.total_return >= 0 ? "rgba(0,229,160,0.3)" : "rgba(255,107,107,0.3)",
                  background:  m.total_return >= 0 ? "rgba(0,229,160,0.08)" : "rgba(255,107,107,0.08)",
                }}
              >
                {m.total_return >= 0 ? "▲" : "▼"} {Math.abs(m.total_return)}%
              </div>
            </div>

            {/* Export & deployment actions */}
            <div className="bt-actions-row">
              <button className="bt-export-btn" onClick={handlePrintPDF}>⬇ Download PDF</button>
              <button className="bt-export-btn" onClick={exportExcelReport}>⬇ Download Excel</button>
              <button className="bt-export-btn" onClick={exportTradeLogCSV}>⬇ Download Trade Log</button>
              <button className="bt-export-btn" onClick={exportReportJSON}>⬇ Save Report</button>
              {savedStrategy?.market === "Forex" && (
                <button className="bt-deploy-btn" onClick={handleDeployToMT5} disabled={deploying}>
                  {deploying ? "🚀 Deploying…" : "🚀 Deploy to MT5"}
                </button>
              )}
            </div>

            {/* Price verification panel — honest accuracy check, not a claim */}
            {result.price_verification && (
              <div className={`bt-verify-card ${result.price_verification.matches_live_quote === false ? "bt-verify-warn" : ""}`}>
                <span className="bt-verify-icon">
                  {result.price_verification.matches_live_quote === false ? "⚠️" : "✓"}
                </span>
                <div className="bt-verify-text">
                  <span className="bt-verify-title">Price Verification vs Live Quote</span>
                  <span className="bt-verify-desc">
                    {result.price_verification.live_quote !== undefined ? (
                      <>
                        Live: {cur}{result.price_verification.live_quote} · Last backtest close: {cur}{result.price_verification.last_backtest_close}
                        {" "}({result.price_verification.difference_pct}% diff) — {result.price_verification.note}
                      </>
                    ) : (
                      result.price_verification.note
                    )}
                  </span>
                </div>
              </div>
            )}

            <div className="bt-metrics-grid">
              <MetricCard label="Total Return"    value={`${m.total_return >= 0 ? "+" : ""}${m.total_return}%`} color={m.total_return >= 0 ? "#00e5a0" : "#ff6b6b"} icon="📈" />
              <MetricCard label="Final Value"     value={fmtMoney(m.final_value)}                                color="#4f9eff"  icon="💰" />
              <MetricCard label="Win Rate"        value={`${m.win_rate}%`}                                       color={m.win_rate >= 50 ? "#00e5a0" : "#fb923c"} icon="🎯" />
              <MetricCard label="Total Trades"    value={m.total_trades}                                         color="#a78bfa"  icon="🔄" />
              <MetricCard label="Max Drawdown"    value={`${m.max_drawdown}%`}                                   color="#ff6b6b"  icon="📉" />
              <MetricCard label="Sharpe Ratio"    value={m.sharpe_ratio}                                         color={m.sharpe_ratio >= 1 ? "#00e5a0" : "#fb923c"} icon="⚡" />
              <MetricCard label="Winning Trades"  value={m.winning_trades}                                       color="#00e5a0"  icon="✅" />
              <MetricCard label="Losing Trades"   value={m.losing_trades}                                        color="#ff6b6b"  icon="❌" />
            </div>

            {/* Advanced / standard backtesting statistics */}
            <div className="bt-adv-stats">
              <h3 className="bt-label">Advanced Statistics</h3>
              <div className="bt-metrics-grid">
                <MetricCard label="Net Profit"          value={fmtPct(netProfit)}                                     color={netProfit >= 0 ? "#00e5a0" : "#ff6b6b"} icon="🧮" />
                <MetricCard label="Gross Profit"        value={fmtPct(grossProfit)}                                   color="#00e5a0" icon="📗" />
                <MetricCard label="Gross Loss"          value={fmtPct(-Math.abs(grossLoss || 0))}                     color="#ff6b6b" icon="📕" />
                <MetricCard label="Profit Factor"       value={Number.isFinite(profitFactor) ? profitFactor.toFixed(2) : "∞"} color={profitFactor >= 1.5 ? "#00e5a0" : "#fb923c"} icon="⚖️" />
                <MetricCard label="Average Win"         value={fmtPct(avgWin)}                                        color="#00e5a0" icon="🟢" />
                <MetricCard label="Average Loss"        value={fmtPct(-Math.abs(avgLoss || 0))}                       color="#ff6b6b" icon="🔴" />
                <MetricCard label="Longest Win Streak"  value={winStreak ?? "—"}                                      color="#00e5a0" icon="🔥" />
                <MetricCard label="Longest Loss Streak" value={lossStreak ?? "—"}                                     color="#ff6b6b" icon="🧊" />
                <MetricCard label="Expectancy"          value={fmtPct(expectancy)}                                    color={expectancy >= 0 ? "#00e5a0" : "#ff6b6b"} icon="🎲" />
                <MetricCard label="Avg Holding Time"    value={avgHoldDays != null ? `${avgHoldDays.toFixed(1)}d` : "—"} color="#4f9eff" icon="⏱️" />
              </div>
            </div>

            <div className="bt-chart-card">
              <div className="bt-chart-header">
                <h3>Performance Chart — {result.symbol}</h3>
                <div className="bt-chart-tabs">
                  {CHART_VIEWS.map((v) => (
                    <button
                      key={v.value}
                      className={`bt-chart-tab ${activeChart === v.value ? "active" : ""}`}
                      onClick={() => setChart(v.value)}
                    >
                      {v.label}
                    </button>
                  ))}
                </div>
              </div>

              {activeChart === "volume" && !hasVolume ? (
                <div className="bt-chart-empty">Volume data is not available from the backend for this symbol.</div>
              ) : (
                <ResponsiveContainer width="100%" height={340}>
                  <ComposedChart data={chartData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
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
                      tickFormatter={(v) =>
                        activeChart === "drawdown" || activeChart === "returns"
                          ? `${v.toFixed(0)}%`
                          : activeChart === "volume"
                          ? v.toLocaleString()
                          : `${cur}${v.toLocaleString()}`
                      }
                      width={80}
                    />
                    <Tooltip
                      contentStyle={{
                        background: "#1a1d26",
                        border: "1px solid rgba(255,255,255,0.1)",
                        borderRadius: "8px", fontSize: "0.8rem",
                      }}
                      labelStyle={{ color: "rgba(255,255,255,0.5)" }}
                      formatter={(value, name) => {
                        if (name === "Buy" || name === "Sell") return [`${cur}${value}`, name];
                        if (activeChart === "drawdown" || activeChart === "returns") return [`${Number(value).toFixed(2)}%`, name];
                        if (activeChart === "volume") return [Number(value).toLocaleString(), name];
                        return [`${cur}${Number(value).toLocaleString()}`, name];
                      }}
                    />

                    {activeChart === "equity" && (
                      <>
                        <Line type="monotone" dataKey="equity" stroke="#00e5a0" strokeWidth={2} dot={false} name={`Portfolio (${cur})`} />
                        <ReferenceLine y={m.initial_capital} stroke="rgba(255,255,255,0.12)" strokeDasharray="4 4" />
                      </>
                    )}

                    {activeChart === "price" && (
                      <>
                        <Line type="monotone" dataKey="price" stroke="#4f9eff" strokeWidth={2} dot={false} name={`Price (${cur})`} />
                        <Scatter data={tradeMarkers.buys}  dataKey="price" fill="#00e5a0" shape="triangle" name="Buy"  />
                        <Scatter data={tradeMarkers.sells} dataKey="price" fill="#ff6b6b" shape="circle"   name="Sell" />
                      </>
                    )}

                    {activeChart === "drawdown" && (
                      <Line type="monotone" dataKey="drawdown" stroke="#ff6b6b" strokeWidth={2} dot={false} name="Drawdown" />
                    )}

                    {activeChart === "returns" && (
                      <>
                        <Line type="monotone" dataKey="returns" stroke="#a78bfa" strokeWidth={2} dot={false} name="Return" />
                        <ReferenceLine y={0} stroke="rgba(255,255,255,0.12)" strokeDasharray="4 4" />
                      </>
                    )}

                    {activeChart === "volume" && hasVolume && (
                      <Bar dataKey="volume" fill="rgba(79,158,255,0.5)" name="Volume" />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              )}

              {activeChart === "price" && (
                <div className="bt-chart-legend">
                  <span><i className="bt-legend-dot buy" /> Buy entries</span>
                  <span><i className="bt-legend-dot sell" /> Sell exits</span>
                </div>
              )}
            </div>

            {result.trades?.length > 0 && (
              <div className="bt-trades-card">
                <h3 className="bt-label">
                  Trade History{" "}
                  {m?.total_trades && m.total_trades !== result.trades.length
                    ? `(Showing ${result.trades.length} of ${m.total_trades} total trades)`
                    : `(${result.trades.length} trades)`}
                </h3>
                <div className="bt-table-wrap">
                  <table className="bt-table">
                    <thead>
                      <tr>
                        <th>#</th>
                        <th>Entry</th>
                        <th>Exit</th>
                        <th>Entry {cur}</th>
                        <th>Exit {cur}</th>
                        <th>P&L %</th>
                        <th>Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.trades.map((t, i) => {
                        // This backtester is long-only, so every trade opens
                        // with a BUY and closes with a SELL — derived from
                        // the backend's `direction` field (rather than
                        // hardcoded) so this stays correct if short trades
                        // are ever added (direction: "SELL" entry → BUY exit).
                        const entrySide = (t.direction || "BUY").toUpperCase();
                        const exitSide = entrySide === "BUY" ? "SELL" : "BUY";
                        const sideStyle = (side) => ({
                          display: "inline-block",
                          minWidth: 40,
                          textAlign: "center",
                          padding: "1px 6px",
                          marginRight: 8,
                          borderRadius: 4,
                          fontSize: 11,
                          fontWeight: 700,
                          letterSpacing: 0.3,
                          color: side === "BUY" ? "#00e5a0" : "#ff6b6b",
                          background: side === "BUY" ? "rgba(0,229,160,0.12)" : "rgba(255,107,107,0.12)",
                          border: `1px solid ${side === "BUY" ? "rgba(0,229,160,0.35)" : "rgba(255,107,107,0.35)"}`,
                        });
                        return (
                          <tr key={i}>
                            <td>{i + 1}</td>
                            <td><span style={sideStyle(entrySide)}>{entrySide}</span>{t.entry_date}</td>
                            <td><span style={sideStyle(exitSide)}>{exitSide}</span>{t.exit_date}</td>
                            <td>{cur}{t.entry_price}</td>
                            <td>{cur}{t.exit_price}</td>
                            <td className={t.profit_pct > 0 ? "profit" : "loss"}>
                              {t.profit_pct >= 0 ? "+" : ""}{t.profit_pct}%
                            </td>
                            <td>
                              <span className={`bt-reason-tag ${t.exit_reason === "Stop Loss" ? "sl-tag" : "sig-tag"}`}>
                                {t.exit_reason}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

          </div>
        )}
      </div>
    </div>
  );
}

function MetricCard({ label, value, color, icon }) {
  return (
    <div className="bt-metric-card">
      <div className="metric-icon">{icon}</div>
      <div className="metric-value" style={{ color }}>{value}</div>
      <div className="metric-label">{label}</div>
    </div>
  );
}