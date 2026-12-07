import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./History.css";

// Must match STORAGE_KEY in Backtesting.jsx — this is how a strategy is
// handed off to the backtest page (it reads this on mount).
const BACKTEST_STORAGE_KEY = "nlp_last_strategy";

// Must match BACKTEST_KEY in Analytics.jsx — the most recently completed
// backtest result, used to check whether Analytics actually has fresh data
// for the strategy we're about to send the user to.
const LAST_BACKTEST_KEY = "nlp_last_backtest";

// Must match HISTORY_STORAGE_KEY in StrategyGenerator.jsx — every strategy
// the user actually generates is appended there in this exact shape.
const HISTORY_STORAGE_KEY = "nlp_strategy_history";

// The full list (both AI-generated strategies and, initially, the demo
// rows below) lives entirely in localStorage from here on — this is the
// single source of truth. On the very first visit ever we seed it with the
// demo rows once; after that we only ever read/write exactly what's there,
// so a deleted card (demo or real) never comes back on reload or restart.
function loadHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const list = raw ? JSON.parse(raw) : null;
    if (Array.isArray(list)) return list;
  } catch {
    // fall through to seeding below
  }

  const seeded = INITIAL_STRATEGIES.map((s) => ({ ...s, source: "demo" }));
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(seeded));
  } catch {
    // Storage full or unavailable — seeding just won't persist this time.
  }
  return seeded;
}

function persistHistory(list) {
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(list));
  } catch {
    // Storage full or unavailable — edits (favorite/delete/status) just won't persist.
  }
}

/* ---------------------------------------------------------
   Mock data — swap this for your real API / store data.
   Shape kept intentionally flat so it's easy to wire up.
--------------------------------------------------------- */
const MARKET_META = {
  Forex: { icon: "💱", color: "blue" },
  Stocks: { icon: "📈", color: "purple" },
  Crypto: { icon: "₿", color: "orange" },
  Indices: { icon: "📉", color: "pink" },
  Commodity: { icon: "🛢️", color: "teal" },
  // Strategy Generator also supports these two — added so real generated
  // strategies from those markets render correctly here.
  Futures: { icon: "📆", color: "pink" },
  Options: { icon: "🎯", color: "purple" },
};

// Safe accessor — falls back gracefully instead of crashing if a strategy
// ever carries a market string not covered above.
function getMarketMeta(market) {
  return MARKET_META[market] || { icon: "📊", color: "gray" };
}

const STATUS_META = {
  Generated: { color: "gray" },
  Backtested: { color: "blue" },
  Deployed: { color: "teal", live: true },
  Downloaded: { color: "purple" },
};

const INITIAL_STRATEGIES = [
  {
    id: "s1", name: "EMA 200 Trend Rider", market: "Forex", symbol: "XAUUSD",
    timeframe: "Daily", created: "2026-07-17", lastUsed: "2026-07-17",
    returnPct: 23, trades: 34, winRatePct: 68, status: "Backtested", favorite: true,
    prompt: "buy gold when price closes above the 200 EMA and momentum is rising",
    description: "A trend-following system that rides sustained moves above the long-term EMA, exiting on momentum decay.",
    rules: { buy: "Close > EMA200 and RSI(14) > 55", sell: "Close < EMA200" },
    risk: { riskPct: 1, sl: 4000, tp: 8000 },
    indicators: ["EMA 200", "ATR", "RSI 14"],
  },
  {
    id: "s2", name: "BTC Breakout Scalper", market: "Crypto", symbol: "BTCUSD",
    timeframe: "1H", created: "2026-07-15", lastUsed: "2026-07-16",
    returnPct: 41, trades: 112, winRatePct: 54, status: "Deployed", favorite: true,
    prompt: "scalp breakouts of the prior hour's high with tight stops on bitcoin",
    description: "Captures short-lived volatility expansions after consolidation ranges, sized for fast in-and-out trades.",
    rules: { buy: "Close > Prior 1H High and Volume > SMA(Volume,20)", sell: "Close < VWAP" },
    risk: { riskPct: 0.5, sl: 150, tp: 300 },
    indicators: ["VWAP", "Volume SMA", "ATR"],
  },
  {
    id: "s3", name: "Nifty Mean Reversion", market: "Indices", symbol: "NIFTY50",
    timeframe: "4H", created: "2026-07-10", lastUsed: "2026-07-14",
    returnPct: -6, trades: 21, winRatePct: 38, status: "Backtested", favorite: false,
    prompt: "fade overextended moves on the nifty when RSI is oversold",
    description: "Counter-trend entries on short-term overextension, designed for range-bound conditions.",
    rules: { buy: "RSI(14) < 25", sell: "RSI(14) > 55" },
    risk: { riskPct: 1.5, sl: 60, tp: 45 },
    indicators: ["RSI 14", "Bollinger Bands"],
  },
  {
    id: "s4", name: "AAPL Earnings Drift", market: "Stocks", symbol: "AAPL",
    timeframe: "Daily", created: "2026-07-08", lastUsed: "2026-07-08",
    returnPct: 12, trades: 8, winRatePct: 75, status: "Downloaded", favorite: false,
    prompt: "ride post-earnings drift on apple stock for a week after a beat",
    description: "Positions after positive earnings surprises to capture the well-documented post-earnings drift.",
    rules: { buy: "Earnings beat and Gap up > 2%", sell: "5 trading days elapsed" },
    risk: { riskPct: 2, sl: "6%", tp: "10%" },
    indicators: ["Gap %", "Volume"],
  },
  {
    id: "s5", name: "WTI Crude Range Break", market: "Commodity", symbol: "WTI",
    timeframe: "1H", created: "2026-07-05", lastUsed: "2026-07-12",
    returnPct: 9, trades: 47, winRatePct: 61, status: "Backtested", favorite: false,
    prompt: "break out of the asian session range on crude oil",
    description: "Trades directional breaks of the low-volatility Asian session range as London opens.",
    rules: { buy: "Close > Asia Session High", sell: "Close < Session Open" },
    risk: { riskPct: 1, sl: 0.6, tp: 1.2 },
    indicators: ["Session Range", "ATR"],
  },
  {
    id: "s6", name: "ETH Momentum Ignition", market: "Crypto", symbol: "ETHUSD",
    timeframe: "15M", created: "2026-06-29", lastUsed: "2026-07-01",
    returnPct: -14, trades: 63, winRatePct: 33, status: "Generated", favorite: false,
    prompt: "catch momentum ignition moves on ethereum using MACD crossovers",
    description: "Enters on fast MACD crossovers with volume confirmation; still awaiting a full backtest pass.",
    rules: { buy: "MACD cross up and Volume spike", sell: "MACD cross down" },
    risk: { riskPct: 1, sl: 25, tp: 40 },
    indicators: ["MACD", "Volume"],
  },
  {
    id: "s7", name: "GBPJPY Session Fade", market: "Forex", symbol: "GBPJPY",
    timeframe: "30M", created: "2026-06-22", lastUsed: "2026-06-30",
    returnPct: 17, trades: 29, winRatePct: 59, status: "Deployed", favorite: false,
    prompt: "fade the london open spike on gbpjpy back toward vwap",
    description: "Fades exaggerated London-open spikes back toward the session VWAP once momentum stalls.",
    rules: { buy: "Price < VWAP - 1 ATR", sell: "Price >= VWAP" },
    risk: { riskPct: 1, sl: 35, tp: 50 },
    indicators: ["VWAP", "ATR"],
  },
  {
    id: "s8", name: "S&P 500 Gap Fill", market: "Indices", symbol: "SPX500",
    timeframe: "Daily", created: "2026-06-18", lastUsed: "2026-06-19",
    returnPct: 5, trades: 15, winRatePct: 73, status: "Downloaded", favorite: true,
    prompt: "trade the statistical tendency for the sp500 to fill overnight gaps",
    description: "Fades unfilled overnight gaps back toward the prior close on statistical edge.",
    rules: { buy: "Gap down > 0.4% at open", sell: "Gap filled or session close" },
    risk: { riskPct: 1, sl: "0.6%", tp: "0.4%" },
    indicators: ["Gap %"],
  },
  {
    id: "s9", name: "Silver Volatility Squeeze", market: "Commodity", symbol: "XAGUSD",
    timeframe: "4H", created: "2026-06-10", lastUsed: "2026-06-11",
    returnPct: 28, trades: 19, winRatePct: 63, status: "Backtested", favorite: false,
    prompt: "trade bollinger band squeezes breaking out on silver",
    description: "Waits for volatility contraction (Bollinger squeeze) then rides the directional expansion.",
    rules: { buy: "BB Width < 20-period low and Close > Upper Band", sell: "Close < Middle Band" },
    risk: { riskPct: 1.5, sl: 0.3, tp: 0.7 },
    indicators: ["Bollinger Bands", "ATR"],
  },
];

// Real activity feed, shared across pages — must match ACTIVITY_LOG_KEY /
// pushActivity() in Backtesting.jsx and StrategyGenerator.jsx. Those pages
// push a real entry every time the user actually generates, backtests,
// deploys, downloads, or favorites something; this page (and toggleFavorite
// / downloadStrategy below) reads and appends to that same list instead of
// showing the old static demo entries forever.
const ACTIVITY_LOG_KEY = "nlp_activity_log";
const MAX_ACTIVITY_ITEMS = 30;

function daysAgoIso(days) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString();
}

// Same demo seed as before, just expressed as real ISO timestamps (relative
// to "now") instead of fixed strings, so it renders through the same
// formatRelativeTime() pipeline as genuine activity entries and ages
// naturally instead of permanently saying "Yesterday".
const DEMO_ACTIVITY_LOG = [
  { id: "a1", label: "Generated EMA 200 Trend Rider", meta: "XAUUSD · Forex", time: daysAgoIso(1), icon: "✨" },
  { id: "a2", label: "Ran backtest — 34 trades, 68% win rate", meta: "XAUUSD · EMA 200 Trend Rider", time: daysAgoIso(1), icon: "📊" },
  { id: "a3", label: "Downloaded MT5 export", meta: "SPX500 · S&P 500 Gap Fill", time: daysAgoIso(2), icon: "⬇️" },
  { id: "a4", label: "Deployed to live paper account", meta: "BTCUSD · BTC Breakout Scalper", time: daysAgoIso(2), icon: "🚀" },
  { id: "a5", label: "Marked as favorite", meta: "BTCUSD · BTC Breakout Scalper", time: daysAgoIso(3), icon: "⭐" },
];

function loadActivityLog() {
  try {
    const raw = localStorage.getItem(ACTIVITY_LOG_KEY);
    const list = raw ? JSON.parse(raw) : null;
    if (Array.isArray(list)) return list;
  } catch {
    // fall through to seeding below
  }
  try {
    localStorage.setItem(ACTIVITY_LOG_KEY, JSON.stringify(DEMO_ACTIVITY_LOG));
  } catch {
    // Storage full or unavailable — seeding just won't persist this time.
  }
  return DEMO_ACTIVITY_LOG;
}

// Writes a new entry to the shared activity log and returns the updated
// list, so the caller can push it straight into local state too.
function pushActivity({ label, meta, icon }) {
  try {
    const raw = localStorage.getItem(ACTIVITY_LOG_KEY);
    const list = raw ? JSON.parse(raw) : [];
    const next = [
      { id: `act_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`, label, meta, icon, time: new Date().toISOString() },
      ...(Array.isArray(list) ? list : []),
    ].slice(0, MAX_ACTIVITY_ITEMS);
    localStorage.setItem(ACTIVITY_LOG_KEY, JSON.stringify(next));
    return next;
  } catch {
    return null;
  }
}

// Turns an ISO timestamp into the same kind of relative label the old demo
// data used ("Yesterday, 6:40 PM", "2 days ago"), so real entries render
// consistently with how the feed always looked.
function formatRelativeTime(iso) {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return iso; // legacy/plain-string entries, just show as-is
  const now = new Date();
  const diffMin = Math.floor((now - then) / 60000);
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin} minute${diffMin === 1 ? "" : "s"} ago`;

  const timeStr = then.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  const isSameDay = now.toDateString() === then.toDateString();
  if (isSameDay) return `Today, ${timeStr}`;

  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (yesterday.toDateString() === then.toDateString()) return `Yesterday, ${timeStr}`;

  const diffDays = Math.floor(diffMin / 1440);
  if (diffDays < 7) return `${diffDays} day${diffDays === 1 ? "" : "s"} ago`;
  return then.toLocaleDateString("en-US", { day: "2-digit", month: "short" });
}

const SORT_OPTIONS = [
  { value: "newest", label: "Newest" },
  { value: "oldest", label: "Oldest" },
  { value: "return", label: "Highest Return" },
  { value: "winrate", label: "Best Win Rate" },
  { value: "recent", label: "Recently Used" },
];

const MARKETS = ["All", "Forex", "Stocks", "Crypto", "Indices", "Commodity", "Futures", "Options"];
const STATUSES = ["All", "Generated", "Backtested", "Deployed", "Downloaded"];

function formatDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-US", { day: "2-digit", month: "short" });
}

export default function History() {
  const navigate = useNavigate();
  // Single source of truth: localStorage, seeded with the demo rows exactly
  // once on first-ever visit — see loadHistory() above.
  const [strategies, setStrategies] = useState(loadHistory);

  // Persist every change (favorite, status update, delete) so nothing —
  // demo or real — ever silently comes back after a reload/restart.
  useEffect(() => {
    persistHistory(strategies);
  }, [strategies]);

  // Real activity feed — see loadActivityLog()/pushActivity() above.
  const [activity, setActivity] = useState(loadActivityLog);

  function logActivity(entry) {
    const next = pushActivity(entry);
    if (next) setActivity(next);
  }

  const [search, setSearch] = useState("");
  const [market, setMarket] = useState("All");
  const [status, setStatus] = useState("All");
  const [sortBy, setSortBy] = useState("newest");
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [previewId, setPreviewId] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState(() => new Set());

  function pushToast(message, type = "info") {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3200);
  }

  const previewStrategy = useMemo(
    () => strategies.find((s) => s.id === previewId) || null,
    [strategies, previewId]
  );

  // close modal on Escape
  useEffect(() => {
    if (!previewId) return;
    const onKey = (e) => e.key === "Escape" && setPreviewId(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [previewId]);

  const summary = useMemo(() => {
    const total = strategies.length;
    const backtested = strategies.filter((s) => s.status !== "Generated").length;
    const deployed = strategies.filter((s) => s.status === "Deployed").length;
    const avgReturn = total
      ? Math.round(strategies.reduce((sum, s) => sum + s.returnPct, 0) / total)
      : 0;
    const avgWinRate = total
      ? Math.round(strategies.reduce((sum, s) => sum + s.winRatePct, 0) / total)
      : 0;
    return { total, backtested, deployed, avgReturn, avgWinRate };
  }, [strategies]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = strategies.filter((s) => {
      if (market !== "All" && s.market !== market) return false;
      if (status !== "All" && s.status !== status) return false;
      if (favoritesOnly && !s.favorite) return false;
      if (!q) return true;
      return (
        s.name.toLowerCase().includes(q) ||
        s.symbol.toLowerCase().includes(q) ||
        s.market.toLowerCase().includes(q) ||
        s.prompt.toLowerCase().includes(q)
      );
    });

    list = [...list].sort((a, b) => {
      switch (sortBy) {
        case "oldest":
          return new Date(a.created) - new Date(b.created);
        case "return":
          return b.returnPct - a.returnPct;
        case "winrate":
          return b.winRatePct - a.winRatePct;
        case "recent":
          return new Date(b.lastUsed) - new Date(a.lastUsed);
        case "newest":
        default:
          return new Date(b.created) - new Date(a.created);
      }
    });

    // favorites always float to the top, order preserved otherwise
    return list.sort((a, b) => (b.favorite === a.favorite ? 0 : b.favorite ? 1 : -1));
  }, [strategies, search, market, status, favoritesOnly, sortBy]);

  function toggleFavorite(id) {
    const target = strategies.find((s) => s.id === id);
    setStrategies((prev) =>
      prev.map((s) => (s.id === id ? { ...s, favorite: !s.favorite } : s))
    );
    if (target) {
      const nowFavorited = !target.favorite;
      pushToast(
        nowFavorited
          ? `Added "${target.name}" (${target.symbol}) to favorites`
          : `Removed "${target.name}" (${target.symbol}) from favorites`,
        "info"
      );
      logActivity({
        label: nowFavorited ? "Marked as favorite" : "Removed from favorites",
        meta: `${target.symbol} · ${target.name}`,
        icon: "⭐",
      });
    }
  }

  function deleteStrategy(id) {
    const target = strategies.find((s) => s.id === id);
    if (target && !window.confirm(`Delete "${target.name}" (${target.symbol})? This can't be undone.`)) return;
    setStrategies((prev) => prev.filter((s) => s.id !== id));
    if (previewId === id) setPreviewId(null);
    if (target) pushToast(`Deleted "${target.name}" (${target.symbol})`, "danger");
  }

  function toggleSelectMode() {
    setSelectMode((v) => !v);
    setSelectedIds(new Set());
  }

  function toggleSelected(id) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }

  function selectAllVisible() {
    setSelectedIds(new Set(filtered.map((s) => s.id)));
  }

  function clearSelection() {
    setSelectedIds(new Set());
  }

  function deleteSelected() {
    const count = selectedIds.size;
    if (count === 0) return;
    if (!window.confirm(`Delete ${count} selected strateg${count === 1 ? "y" : "ies"}? This can't be undone.`)) return;
    setStrategies((prev) => prev.filter((s) => !selectedIds.has(s.id)));
    if (previewId && selectedIds.has(previewId)) setPreviewId(null);
    pushToast(`Deleted ${count} strateg${count === 1 ? "y" : "ies"}`, "danger");
    setSelectedIds(new Set());
    setSelectMode(false);
  }

  function deleteAll() {
    if (strategies.length === 0) return;
    if (!window.confirm(`Delete all ${strategies.length} strategies? This can't be undone.`)) return;
    setStrategies([]);
    setPreviewId(null);
    setSelectedIds(new Set());
    setSelectMode(false);
    pushToast("Deleted all strategies", "danger");
  }

  function todayIso() {
    return new Date().toISOString().slice(0, 10);
  }

  // Shared with runBacktest() and openAnalytics() below — both hand the
  // strategy off via the same localStorage contract Backtesting.jsx and
  // Analytics.jsx already read on mount.
  function buildStrategyPayload(target) {
    return {
      form: {
        symbol: target.symbol,
        market: target.market,
        exchange: target.exchange || "",
        timeframe: target.timeframe,
        description: target.prompt,
        strategy_description: target.prompt,
      },
      strategy: {
        name: target.name,
        // No compiled code for these demo/history entries — strategies saved
        // from the real Strategy Generator will already carry real
        // python_code here, and the backtest will run normally for those.
        python_code: target.pythonCode || "",
        strategy_path: target.strategyPath || "",
        indicators: target.indicators,
        buy_rule: target.rules?.buy,
        sell_rule: target.rules?.sell,
        risk: {
          risk_percent: target.risk?.riskPct,
          stop_loss: target.risk?.sl,
          take_profit: target.risk?.tp,
        },
      },
    };
  }

  function saveStrategyForHandoff(target) {
    try {
      localStorage.setItem(BACKTEST_STORAGE_KEY, JSON.stringify(buildStrategyPayload(target)));
      return true;
    } catch {
      return false;
    }
  }

  // Hands the strategy off to the real Backtesting page (same localStorage
  // contract it already reads on mount) and navigates there so the user can
  // review the setup and run it for real.
  function runBacktest(id) {
    const target = strategies.find((s) => s.id === id);
    if (!target) return;

    if (!saveStrategyForHandoff(target)) {
      pushToast("Couldn't prepare the strategy for backtesting — storage unavailable.", "danger");
      return;
    }

    pushToast(`Opening backtest for "${target.name}" (${target.symbol})...`, "info");
    navigate("/backtesting");
  }

  // Analytics reads two things from localStorage: the strategy
  // ("nlp_last_strategy") and the most recently *completed* backtest
  // ("nlp_last_backtest") — the latter isn't tied to a strategy id, it's
  // just "whatever ran last". So before sending the user to Analytics, we
  // check whether that cached backtest actually belongs to this symbol —
  // otherwise they'd land on stale numbers from a different strategy.
  function openAnalytics(id) {
    const target = strategies.find((s) => s.id === id);
    if (!target) return;

    if (!saveStrategyForHandoff(target)) {
      pushToast("Couldn't prepare the strategy for analytics — storage unavailable.", "danger");
      return;
    }

    let cachedSymbol = null;
    try {
      const raw = localStorage.getItem(LAST_BACKTEST_KEY);
      if (raw) cachedSymbol = JSON.parse(raw)?.result?.symbol || null;
    } catch {
      cachedSymbol = null;
    }

    if (cachedSymbol && cachedSymbol.toUpperCase() === target.symbol.toUpperCase()) {
      navigate("/analytics");
    } else {
      pushToast(`No backtest yet for "${target.name}" (${target.symbol}) — running one first.`, "info");
      navigate("/backtesting");
    }
  }

  // Exports the strategy definition as a downloadable JSON file.
  function downloadStrategy(id) {
    const target = strategies.find((s) => s.id === id);
    if (!target) return;

    const payload = {
      name: target.name,
      market: target.market,
      symbol: target.symbol,
      timeframe: target.timeframe,
      rules: target.rules,
      risk: target.risk,
      indicators: target.indicators,
      performance: {
        returnPct: target.returnPct,
        trades: target.trades,
        winRatePct: target.winRatePct,
      },
    };

    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const baseName = `${target.name}-${target.symbol}`.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
    const fileName = `${baseName}.json`;

    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);

    setStrategies((prev) =>
      prev.map((s) =>
        s.id === id
          ? { ...s, status: s.status === "Generated" ? "Downloaded" : s.status, lastUsed: todayIso() }
          : s
      )
    );
    pushToast(`Downloaded ${fileName}`, "success");
    logActivity({
      label: "Downloaded strategy export",
      meta: `${target.symbol} · ${target.name}`,
      icon: "⬇️",
    });
  }

  return (
    <div className="history-page">
      <header className="history-header">
        <h1>History</h1>
        <p>Browse, reload, and manage every strategy you've generated.</p>
      </header>

      {/* Performance summary */}
      <section className="perf-summary" aria-label="Performance summary">
        <div className="perf-card">
          <span className="perf-value">{summary.total}</span>
          <span className="perf-label">Total Strategies</span>
        </div>
        <div className="perf-card">
          <span className="perf-value">{summary.backtested}</span>
          <span className="perf-label">Backtested</span>
        </div>
        <div className="perf-card">
          <span className="perf-value">{summary.deployed}</span>
          <span className="perf-label">Deployed</span>
        </div>
        <div className="perf-card">
          <span className={`perf-value ${summary.avgReturn >= 0 ? "pos" : "neg"}`}>
            {summary.avgReturn >= 0 ? "+" : ""}{summary.avgReturn}%
          </span>
          <span className="perf-label">Average Return</span>
        </div>
        <div className="perf-card">
          <span className="perf-value">{summary.avgWinRate}%</span>
          <span className="perf-label">Average Win Rate</span>
        </div>
      </section>

      <div className="history-body">
        <main className="history-main">
          {/* Toolbar: search, filters, sort */}
          <div className="history-toolbar">
            <div className="search-box">
              <span className="search-icon" aria-hidden="true">🔍</span>
              <input
                type="text"
                placeholder="Search by name, symbol, market, or prompt..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Search strategies"
              />
            </div>

            <select
              className="filter-select"
              value={market}
              onChange={(e) => setMarket(e.target.value)}
              aria-label="Filter by market"
            >
              {MARKETS.map((m) => (
                <option key={m} value={m}>{m === "All" ? "Market: All" : m}</option>
              ))}
            </select>

            <select
              className="filter-select"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              aria-label="Filter by status"
            >
              {STATUSES.map((s) => (
                <option key={s} value={s}>{s === "All" ? "Status: All" : s}</option>
              ))}
            </select>

            <select
              className="filter-select"
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              aria-label="Sort strategies"
            >
              {SORT_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>Sort: {opt.label}</option>
              ))}
            </select>

            <button
              type="button"
              className={`fav-toggle-btn ${favoritesOnly ? "active" : ""}`}
              onClick={() => setFavoritesOnly((v) => !v)}
              aria-pressed={favoritesOnly}
            >
              ⭐ Favorites
            </button>

            <button
              type="button"
              className={`fav-toggle-btn ${selectMode ? "active" : ""}`}
              onClick={toggleSelectMode}
              aria-pressed={selectMode}
            >
              {selectMode ? "✕ Cancel" : "☑ Select"}
            </button>

            <button
              type="button"
              className="danger"
              onClick={deleteAll}
              disabled={strategies.length === 0}
              title="Delete every strategy in History"
            >
              🗑 Delete All
            </button>
          </div>

          {/* Bulk selection bar — only shown while selecting */}
          {selectMode && (
            <div className="history-toolbar" style={{ marginTop: "-0.5rem" }}>
              <span style={{ opacity: 0.75, fontSize: "0.9rem" }}>
                {selectedIds.size} selected
              </span>
              <button type="button" className="fav-toggle-btn" onClick={selectAllVisible}>
                Select All ({filtered.length})
              </button>
              <button type="button" className="fav-toggle-btn" onClick={clearSelection} disabled={selectedIds.size === 0}>
                Clear
              </button>
              <button
                type="button"
                className="danger"
                onClick={deleteSelected}
                disabled={selectedIds.size === 0}
              >
                🗑 Delete Selected ({selectedIds.size})
              </button>
            </div>
          )}

          {/* Strategy grid */}
          {filtered.length === 0 ? (
            <div className="empty-state">
              <span className="empty-icon" aria-hidden="true">🗂️</span>
              <h3>No strategies match your filters</h3>
              <p>Try a different search term, or clear filters to see everything you've generated.</p>
              <button
                type="button"
                className="empty-reset-btn"
                onClick={() => { setSearch(""); setMarket("All"); setStatus("All"); setFavoritesOnly(false); }}
              >
                Clear filters
              </button>
            </div>
          ) : (
            <div className="strategy-grid">
              {filtered.map((s) => {
                const marketMeta = getMarketMeta(s.market);
                const statusMeta = STATUS_META[s.status];
                const isPositive = s.returnPct >= 0;
                return (
                  <article
                    key={s.id}
                    className={`strategy-card ${s.favorite ? "favorited" : ""}`}
                    style={{
                      position: "relative",
                      ...(selectedIds.has(s.id) ? { outline: "2px solid #4f9eff", outlineOffset: "-2px" } : {}),
                    }}
                  >
                    {selectMode && (
                      <label
                        style={{
                          position: "absolute",
                          top: "0.75rem",
                          left: "0.75rem",
                          zIndex: 2,
                          width: "1.15rem",
                          height: "1.15rem",
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={selectedIds.has(s.id)}
                          onChange={() => toggleSelected(s.id)}
                          aria-label={`Select ${s.name}`}
                          style={{ width: "1.15rem", height: "1.15rem", cursor: "pointer" }}
                        />
                      </label>
                    )}
                    <div className={`ticket-strip badge-${marketMeta.color}`}>
                      <span>{marketMeta.icon} {s.symbol}</span>
                      <span>{s.timeframe}</span>
                    </div>

                    <div className="card-header">
                      <h3>{s.name}</h3>
                      <button
                        type="button"
                        className={`star-btn ${s.favorite ? "active" : ""}`}
                        onClick={() => toggleFavorite(s.id)}
                        aria-pressed={s.favorite}
                        aria-label={s.favorite ? "Remove from favorites" : "Add to favorites"}
                      >
                        {s.favorite ? "★" : "☆"}
                      </button>
                    </div>

                    <div className="card-badges">
                      <span className={`badge badge-${marketMeta.color}`}>{s.market}</span>
                      <span className={`badge badge-${statusMeta.color}`}>
                        {statusMeta.live && <span className="pulse-dot" aria-hidden="true" />}
                        {s.status}
                      </span>
                    </div>

                    <div className="card-stats">
                      <div className="stat">
                        <span className={`stat-value ${isPositive ? "pos" : "neg"}`}>
                          {isPositive ? "+" : ""}{s.returnPct}%
                        </span>
                        <span className="stat-label">Return</span>
                      </div>
                      <div className="stat">
                        <span className="stat-value">{s.trades}</span>
                        <span className="stat-label">Trades</span>
                      </div>
                      <div className="stat">
                        <span className="stat-value">{s.winRatePct}%</span>
                        <span className="stat-label">Win Rate</span>
                      </div>
                    </div>

                    <p className="card-meta">Created {formatDate(s.created)}</p>

                    <div className="card-actions">
                      <button type="button" onClick={() => setPreviewId(s.id)}>👁 View</button>
                      <button type="button" onClick={() => runBacktest(s.id)}>▶ Backtest</button>
                      <button type="button" onClick={() => openAnalytics(s.id)}>📊 Analytics</button>
                      <button type="button" onClick={() => downloadStrategy(s.id)}>⬇ Download</button>
                      <button type="button" className="danger" onClick={() => deleteStrategy(s.id)}>🗑 Delete</button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </main>

        {/* Recent activity */}
        <aside className="history-aside" aria-label="Recent activity">
          <h2>Recent Activity</h2>
          {activity.length === 0 ? (
            <p style={{ opacity: 0.6, fontSize: "0.9rem" }}>
              Nothing yet — generate, backtest, or deploy a strategy to see it here.
            </p>
          ) : (
            <ol className="activity-timeline">
              {activity.map((item) => (
                <li key={item.id} className="activity-item">
                  <span className="activity-dot" aria-hidden="true">{item.icon}</span>
                  <div className="activity-content">
                    <p className="activity-label">{item.label}</p>
                    <p className="activity-meta">{item.meta}</p>
                    <p className="activity-time">{formatRelativeTime(item.time)}</p>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </aside>
      </div>

      {/* Strategy preview modal */}
      {previewStrategy && (
        <div className="modal-overlay" onClick={() => setPreviewId(null)}>
          <div
            className="modal-box"
            role="dialog"
            aria-modal="true"
            aria-labelledby="modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              className="modal-close"
              onClick={() => setPreviewId(null)}
              aria-label="Close preview"
            >
              ✕
            </button>

            <p className="modal-eyebrow">
              {getMarketMeta(previewStrategy.market).icon} {previewStrategy.symbol} · {previewStrategy.timeframe}
            </p>
            <h2 id="modal-title">{previewStrategy.name}</h2>
            <p className="modal-description">{previewStrategy.description}</p>

            <div className="modal-grid">
              <div className="modal-section">
                <h4>Buy</h4>
                <p>{previewStrategy.rules.buy}</p>
              </div>
              <div className="modal-section">
                <h4>Sell</h4>
                <p>{previewStrategy.rules.sell}</p>
              </div>
              <div className="modal-section">
                <h4>Risk</h4>
                <p>{previewStrategy.risk.riskPct}%</p>
              </div>
              <div className="modal-section">
                <h4>Stop Loss</h4>
                <p>{previewStrategy.risk.sl}</p>
              </div>
              <div className="modal-section">
                <h4>Take Profit</h4>
                <p>{previewStrategy.risk.tp}</p>
              </div>
              <div className="modal-section">
                <h4>Indicators</h4>
                <div className="chip-row">
                  {previewStrategy.indicators.map((ind) => (
                    <span key={ind} className="chip">{ind}</span>
                  ))}
                </div>
              </div>
            </div>

            <div className="modal-actions">
              <button type="button" onClick={() => runBacktest(previewStrategy.id)}>▶ Backtest</button>
              <button type="button" onClick={() => downloadStrategy(previewStrategy.id)}>⬇ Download</button>
            </div>
          </div>
        </div>
      )}

      {/* Toast notifications */}
      {toasts.length > 0 && (
        <div className="toast-stack" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className={`toast toast-${t.type}`} onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}>
              {t.message}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}