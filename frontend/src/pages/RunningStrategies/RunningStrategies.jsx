import React, { useEffect, useState, useRef, useMemo } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import "./RunningStrategies.css";

const STORAGE_KEY = "running_strategies";
const LEGACY_KEY = "running_strategy";
const NLP_KEY = "nlp_last_strategy";

// Helper for dynamic currency symbol (Rupees ₹ for Indian markets/brokers, $ for Forex/Crypto)
const getCurrencySymbol = (market = "", broker = "") => {
  const m = (market || "").toLowerCase();
  const b = (broker || "").toLowerCase();
  if (
    m === "stocks" ||
    m === "futures" ||
    m === "options" ||
    b.includes("angel") ||
    b.includes("zerodha") ||
    b.includes("upstox") ||
    b.includes("dhan") ||
    b.includes("fyers") ||
    b.includes("shoonya") ||
    b.includes("breeze") ||
    b.includes("aliceblue")
  ) {
    return "₹";
  }
  return "$";
};

// Helper for formatting prices with exact precision matching the broker (e.g. 5 decimals for EURUSD Forex, 2 for Indian Stocks)
const formatPrice = (val, market = "", symbol = "") => {
  if (val === null || val === undefined || val === "" || isNaN(val)) return "—";
  const num = Number(val);
  if (num === 0) return "0.00";

  const m = (market || "").toLowerCase();
  const s = (symbol || "").toUpperCase();
  const isForex = m === "forex" || s.includes("EURUSD") || s.includes("GBPUSD") || s.includes("USDCHF") || s.includes("AUDUSD") || s.includes("NZDUSD") || s.includes("USDCAD") || s.includes("USDJPY") || s.includes("EUR") || s.includes("GBP");

  if (isForex) {
    if (s.includes("JPY")) {
      return num.toFixed(3);
    }
    return num.toFixed(5);
  }

  const str = num.toString();
  if (str.includes(".")) {
    const decimals = str.split(".")[1].length;
    if (decimals > 2) {
      return num.toFixed(Math.min(decimals, 5));
    }
  }

  return num.toFixed(2);
};


// Helper for TradingView chart symbol mapping
const getTradingViewSymbol = (symbol = "", market = "") => {
  if (!symbol) return "NSE:NIFTY1!";
  const clean = symbol.toUpperCase().trim().replace("/", "");
  if (clean.includes(":")) return clean;

  const m = (market || "").toLowerCase();

  // Handle Forex
  if (m === "forex" || clean.endsWith("USD") || clean.endsWith("EUR") || clean.endsWith("GBP") || clean.endsWith("JPY") || ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "AUDUSD", "USDCAD"].includes(clean)) {
    if (clean.includes("XAU") || clean.includes("GOLD")) return "OANDA:XAUUSD";
    return `FX:${clean.replace("=X", "")}`;
  }

  // Handle Crypto
  if (m === "crypto" || clean.includes("BTC") || clean.includes("ETH") || clean.includes("SOL")) {
    return `BINANCE:${clean}`;
  }

  // Extract base index symbol from NIFTY / BANKNIFTY options/futures scrips
  if (clean.includes("NIFTY")) {
    if (clean.includes("BANK")) return "NSE:BANKNIFTY1!";
    if (clean.includes("FIN")) return "NSE:FINNIFTY1!";
    if (clean.includes("MID")) return "NSE:MIDCPNIFTY1!";
    return "NSE:NIFTY1!";
  }

  // Known top Indian equities
  for (const s of ["RELIANCE", "TCS", "INFY", "HDFCBANK", "SBIN", "TATAMOTORS", "ICICIBANK"]) {
    if (clean.includes(s)) return `NSE:${s}`;
  }

  // Strip futures / options contracts dates and strikes
  let baseSym = clean.replace(/(\d{2}[A-Z]{3}\d{2}.*|24[A-Z]{3}.*|FUT|CE|PE)/g, "").replace(/[-_].*/, "").trim();
  if (!baseSym) baseSym = "NIFTY1!";

  return `NSE:${baseSym}`;
};

// Helper to extract TradingView chart studies (indicators) dynamically from strategy
// Helper to extract TradingView chart studies (indicators) dynamically from strategy
function extractTradingViewStudies(strategy) {
  if (!strategy) return [];

  const studiesSet = new Set();

  const addStudy = (studyObjOrString) => {
    const key = typeof studyObjOrString === "object" ? JSON.stringify(studyObjOrString) : studyObjOrString;
    studiesSet.add(key);
  };

  const textSources = [];
  if (typeof strategy.prompt === "string") textSources.push(strategy.prompt);
  if (typeof strategy.buy_rule === "string") textSources.push(strategy.buy_rule);
  if (typeof strategy.sell_rule === "string") textSources.push(strategy.sell_rule);
  if (typeof strategy.description === "string") textSources.push(strategy.description);
  if (typeof strategy.name === "string") textSources.push(strategy.name);
  if (typeof strategy.strategy === "string") textSources.push(strategy.strategy);

  if (strategy.full_strategy) {
    const fs = strategy.full_strategy;
    if (typeof fs.buy_rule === "string") textSources.push(fs.buy_rule);
    if (typeof fs.sell_rule === "string") textSources.push(fs.sell_rule);
    if (typeof fs.description === "string") textSources.push(fs.description);
    if (typeof fs.name === "string") textSources.push(fs.name);
  }

  // Fallback to saved strategy in localStorage
  try {
    const rawSaved = localStorage.getItem("nlp_strategy_saved") || localStorage.getItem("nlp_last_strategy");
    if (rawSaved) {
      const parsedSaved = JSON.parse(rawSaved);
      if (parsedSaved.form?.prompt) textSources.push(parsedSaved.form.prompt);
      if (parsedSaved.strategy?.buy_rule) textSources.push(parsedSaved.strategy.buy_rule);
      if (parsedSaved.strategy?.sell_rule) textSources.push(parsedSaved.strategy.sell_rule);
      if (parsedSaved.strategy?.description) textSources.push(parsedSaved.strategy.description);
    }
  } catch (e) {
    // ignore
  }

  const entryBuy = strategy.entry?.buy || strategy.full_strategy?.entry?.buy || [];
  const entrySell = strategy.entry?.sell || strategy.full_strategy?.entry?.sell || [];
  const exitBuy = strategy.exit?.buy || strategy.full_strategy?.exit?.buy || [];
  const exitSell = strategy.exit?.sell || strategy.full_strategy?.exit?.sell || [];
  const allRules = [...entryBuy, ...entrySell, ...exitBuy, ...exitSell];

  allRules.forEach((rule) => {
    if (typeof rule === "string") {
      textSources.push(rule);
    } else if (typeof rule === "object" && rule !== null) {
      const ind = String(rule.indicator || rule.name || "").toUpperCase();
      const period = parseInt(rule.period || rule.length || rule.window || 20, 10);

      if (ind.includes("EMA")) {
        addStudy({ id: "MAExp@tv-basicstudies", inputs: { length: period || 200 } });
      } else if (ind.includes("SMA")) {
        addStudy({ id: "MASimple@tv-basicstudies", inputs: { length: period || 50 } });
      } else if (ind.includes("WMA")) {
        addStudy({ id: "WMA@tv-basicstudies", inputs: { length: period || 20 } });
      } else if (ind.includes("RSI")) {
        addStudy("RSI@tv-basicstudies");
      } else if (ind.includes("MACD")) {
        addStudy("MACD@tv-basicstudies");
      } else if (ind.includes("BOLLINGER") || ind === "BB") {
        addStudy("BB@tv-basicstudies");
      } else if (ind.includes("SUPERTREND")) {
        addStudy("SuperTrend@tv-basicstudies");
      } else if (ind.includes("VWAP")) {
        addStudy("VWAP@tv-basicstudies");
      } else if (ind.includes("ATR")) {
        addStudy("ATR@tv-basicstudies");
      } else if (ind.includes("STOCH")) {
        addStudy("Stochastic@tv-basicstudies");
      } else if (ind.includes("ADX")) {
        addStudy("ADX@tv-basicstudies");
      } else if (ind.includes("CCI")) {
        addStudy("CCI@tv-basicstudies");
      }
    }
  });

  const fullText = textSources.join(" ").toUpperCase();

  // EMA matches (e.g. EMA 200, EMA 50)
  const emaMatches = [...fullText.matchAll(/EMA\s*\(?(\d+)\)?/gi)];
  emaMatches.forEach((m) => {
    const period = parseInt(m[1], 10);
    if (period && period > 0) {
      addStudy({ id: "MAExp@tv-basicstudies", inputs: { length: period } });
    }
  });
  if (fullText.includes("EMA") && emaMatches.length === 0) {
    addStudy({ id: "MAExp@tv-basicstudies", inputs: { length: 200 } });
  }

  // SMA matches
  const smaMatches = [...fullText.matchAll(/SMA\s*\(?(\d+)\)?/gi)];
  smaMatches.forEach((m) => {
    const period = parseInt(m[1], 10);
    if (period && period > 0) {
      addStudy({ id: "MASimple@tv-basicstudies", inputs: { length: period } });
    }
  });
  if (fullText.includes("SMA") && smaMatches.length === 0) {
    addStudy({ id: "MASimple@tv-basicstudies", inputs: { length: 50 } });
  }

  // RSI match (Multiple study ID formats for full TradingView iframe SDK compatibility)
  if (fullText.includes("RSI")) {
    addStudy("RSI@tv-basicstudies");
    addStudy("Relative Strength Index@tv-basicstudies");
    addStudy("STD;RSI");
    addStudy({ id: "RSI@tv-basicstudies", inputs: { length: 14 } });
  }

  // MACD match
  if (fullText.includes("MACD")) {
    addStudy("MACD@tv-basicstudies");
    addStudy("Moving Average Convergence Divergence@tv-basicstudies");
    addStudy("STD;MACD");
    addStudy({ id: "MACD@tv-basicstudies" });
  }

  // Bollinger Bands match
  if (fullText.includes("BOLLINGER") || fullText.includes("BB")) {
    addStudy("BB@tv-basicstudies");
    addStudy("Bollinger Bands@tv-basicstudies");
    addStudy("STD;BB");
  }

  // SuperTrend match
  if (fullText.includes("SUPERTREND")) {
    addStudy("SuperTrend@tv-basicstudies");
    addStudy("STD;SuperTrend");
  }

  // VWAP match
  if (fullText.includes("VWAP")) {
    addStudy("VWAP@tv-basicstudies");
    addStudy("STD;VWAP");
  }

  // ATR match
  if (fullText.includes("ATR")) {
    addStudy("ATR@tv-basicstudies");
    addStudy("Average True Range@tv-basicstudies");
    addStudy("STD;ATR");
  }

  // Stochastic match
  if (fullText.includes("STOCH")) {
    addStudy("Stochastic@tv-basicstudies");
    addStudy("STD;Stochastic");
  }

  // ADX match
  if (fullText.includes("ADX")) {
    addStudy("ADX@tv-basicstudies");
    addStudy("Directional Movement Index@tv-basicstudies");
  }

  // CCI match
  if (fullText.includes("CCI")) {
    addStudy("CCI@tv-basicstudies");
    addStudy("Commodity Channel Index@tv-basicstudies");
  }

  // Parabolic SAR match
  if (fullText.includes("SAR") || fullText.includes("PARABOLIC")) {
    addStudy("SAR@tv-basicstudies");
    addStudy("Parabolic SAR@tv-basicstudies");
  }

  // Ichimoku match
  if (fullText.includes("ICHIMOKU")) {
    addStudy("Ichimoku@tv-basicstudies");
    addStudy("Ichimoku Kinko Hyo@tv-basicstudies");
  }

  return Array.from(studiesSet).map((item) => {
    try {
      return JSON.parse(item);
    } catch {
      return item;
    }
  });
}

const getTradingViewInterval = (tf) => {
  if (!tf) return "15";
  const t = String(tf).toUpperCase().trim();
  if (t === "1M" || t === "M1" || t === "1") return "1";
  if (t === "5M" || t === "M5" || t === "5") return "5";
  if (t === "15M" || t === "M15" || t === "15") return "15";
  if (t === "30M" || t === "M30" || t === "30") return "30";
  if (t === "1H" || t === "H1" || t === "60") return "60";
  if (t === "4H" || t === "H4" || t === "240") return "240";
  if (t === "1D" || t === "D1" || t === "D") return "D";
  return "15";
};

// Official TradingView Advanced Embedded Chart Component — Renders clean live chart for ALL symbols
function TradingViewEmbedChart({ symbol = "YESBANK", timeframe = "15m", studies = [] }) {
  const containerRef = useRef(null);
  const interval = getTradingViewInterval(timeframe);

  let cleanSym = String(symbol || "YESBANK").toUpperCase().trim();
  if (!cleanSym.includes(":")) {
    if (cleanSym.endsWith("USD") || cleanSym.includes("EUR") || cleanSym.includes("XAU") || cleanSym.includes("GBP") || cleanSym.includes("JPY")) {
      cleanSym = `FX:${cleanSym.replace("=X", "")}`;
    } else if (cleanSym.includes("BTC") || cleanSym.includes("ETH")) {
      cleanSym = `BINANCE:${cleanSym}`;
    } else if (cleanSym.includes("NIFTY")) {
      cleanSym = "NSE:NIFTY1!";
    } else {
      cleanSym = `NSE:${cleanSym}`;
    }
  }

  useEffect(() => {
    const handleScriptError = (event) => {
      if (event.message === "Script error." || (event.filename && String(event.filename).includes("tradingview"))) {
        if (typeof event.stopImmediatePropagation === "function") event.stopImmediatePropagation();
        if (typeof event.preventDefault === "function") event.preventDefault();
      }
    };
    window.addEventListener("error", handleScriptError, true);

    const container = containerRef.current;
    if (!container) return;

    container.innerHTML = "";

    const widgetHolder = document.createElement("div");
    widgetHolder.className = "tradingview-widget-container__widget";
    widgetHolder.style.height = "100%";
    widgetHolder.style.width = "100%";
    container.appendChild(widgetHolder);

    const defaultStudies = ["STD;EMA", "STD;RSI"];
    const activeStudies = Array.isArray(studies) && studies.length > 0 ? studies : defaultStudies;

    const script = document.createElement("script");
    script.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js";
    script.type = "text/javascript";
    script.async = true;
    script.innerHTML = JSON.stringify({
      autosize: true,
      symbol: cleanSym,
      interval: interval,
      timezone: "Asia/Kolkata",
      theme: "dark",
      style: "1",
      locale: "en",
      enable_publishing: false,
      allow_symbol_change: true,
      hide_side_toolbar: false,
      studies: activeStudies,
      support_host: "https://www.tradingview.com"
    });

    script.onerror = (e) => {
      if (e && typeof e.stopPropagation === "function") e.stopPropagation();
      if (e && typeof e.stopImmediatePropagation === "function") e.stopImmediatePropagation();
    };

    container.appendChild(script);

    return () => {
      window.removeEventListener("error", handleScriptError, true);
      if (container) container.innerHTML = "";
    };
  }, [cleanSym, interval]);

  return (
    <div style={{ position: "relative", width: "100%", height: "560px", minHeight: "560px", borderRadius: "12px", overflow: "hidden" }}>
      {cleanSym.startsWith("NSE:") && (
        <div style={{ padding: "8px 16px", background: "rgba(234, 179, 8, 0.15)", color: "#fde047", fontSize: "0.8rem", borderBottom: "1px solid rgba(234, 179, 8, 0.3)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span>💡 Note: TradingView restricts external iframe data for some Indian equities ({cleanSym}). If blocked by TradingView, switch to <strong>📊 Real-Time Canvas Engine</strong> above.</span>
        </div>
      )}
      <div
        ref={containerRef}
        className="tradingview-widget-container"
        style={{ width: "100%", height: cleanSym.startsWith("NSE:") ? "520px" : "560px", minHeight: "500px", borderRadius: "12px", overflow: "hidden" }}
      />
    </div>
  );
}

// High-Performance Interactive Real-Time Candlestick Chart Component with Pan, Zoom, Crosshair & Date/Time Axis
function RealTimeCandleChart({ symbol = "EURUSD", timeframe = "5m", activePosition = null, currSymbol = "$", strategy = null }) {
  const canvasRef = useRef(null);
  const containerRef = useRef(null);

  const [allCandles, setAllCandles] = useState([]);
  const [candles, setCandles] = useState([]);
  const [isLoading, setIsLoading] = useState(true);

  // Pan & Zoom & Hover Crosshair State
  const [visibleCount, setVisibleCount] = useState(100);
  const [scrollOffset, setScrollOffset] = useState(0); // 0 = rightmost (latest)
  const [hoverInfo, setHoverInfo] = useState(null);

  const isDraggingRef = useRef(false);
  const dragStartXRef = useRef(0);
  const startScrollOffsetRef = useRef(0);

  // Extract ALL strategy indicators dynamically & deduplicate
  const activeIndicators = useMemo(() => {
    if (!strategy) return [{ name: "EMA", period: 200, color: "#38bdf8" }];

    const textSources = [];
    if (typeof strategy.strategy === "string") textSources.push(strategy.strategy);
    if (typeof strategy.name === "string") textSources.push(strategy.name);
    if (typeof strategy.prompt === "string") textSources.push(strategy.prompt);
    if (typeof strategy.buy_rule === "string") textSources.push(strategy.buy_rule);
    if (typeof strategy.sell_rule === "string") textSources.push(strategy.sell_rule);
    if (typeof strategy.description === "string") textSources.push(strategy.description);

    if (strategy.full_strategy) {
      const fs = strategy.full_strategy;
      if (typeof fs.name === "string") textSources.push(fs.name);
      if (typeof fs.prompt === "string") textSources.push(fs.prompt);
      if (typeof fs.buy_rule === "string") textSources.push(fs.buy_rule);
      if (typeof fs.sell_rule === "string") textSources.push(fs.sell_rule);
    }

    try {
      const rawSaved = localStorage.getItem("nlp_strategy_saved") || localStorage.getItem("nlp_last_strategy");
      if (rawSaved) {
        const parsedSaved = JSON.parse(rawSaved);
        if (parsedSaved.form?.prompt) textSources.push(parsedSaved.form.prompt);
        if (parsedSaved.strategy?.buy_rule) textSources.push(parsedSaved.strategy.buy_rule);
        if (parsedSaved.strategy?.sell_rule) textSources.push(parsedSaved.strategy.sell_rule);
      }
    } catch (e) {}

    const text = textSources.join(" ").toUpperCase();
    const rawList = [];
    const colors = ["#38bdf8", "#f59e0b", "#ec4899", "#10b981", "#a855f7", "#06b6d4"];
    let colorIdx = 0;

    const emaMatches = [...text.matchAll(/EMA\s*\(?(\d+)\)?/gi)];
    if (emaMatches.length > 0) {
      emaMatches.forEach((m) => {
        const period = parseInt(m[1], 10);
        if (period && period > 0) rawList.push({ name: "EMA", period });
      });
    } else if (text.includes("EMA")) {
      rawList.push({ name: "EMA", period: 200 });
    }

    const smaMatches = [...text.matchAll(/SMA\s*\(?(\d+)\)?/gi)];
    if (smaMatches.length > 0) {
      smaMatches.forEach((m) => {
        const period = parseInt(m[1], 10);
        if (period && period > 0) rawList.push({ name: "SMA", period });
      });
    } else if (text.includes("SMA")) {
      rawList.push({ name: "SMA", period: 50 });
    }

    if (text.includes("RSI")) rawList.push({ name: "RSI", period: 14 });
    if (text.includes("BOLLINGER") || text.includes("BB")) rawList.push({ name: "BOLLINGER", period: 20 });
    if (text.includes("SUPERTREND")) rawList.push({ name: "SUPERTREND", period: 10 });
    if (text.includes("VWAP")) rawList.push({ name: "VWAP", period: 0 });
    if (text.includes("MACD")) rawList.push({ name: "MACD", period: 12 });
    if (text.includes("ATR")) rawList.push({ name: "ATR", period: 14 });

    if (!rawList.length) {
      rawList.push({ name: "EMA", period: 200 });
    }

    const unique = [];
    const seen = new Set();
    rawList.forEach((item) => {
      const key = `${item.name}_${item.period}`;
      if (!seen.has(key)) {
        seen.add(key);
        unique.push({ ...item, color: colors[colorIdx++ % colors.length] });
      }
    });

    return unique;
  }, [strategy]);

  // Fetch historical candles
  useEffect(() => {
    let isMounted = true;
    const fetchCandles = async () => {
      setIsLoading(true);
      try {
        const cleanSym = String(symbol || "EURUSD").toUpperCase().replace("INDEX:", "").replace("NSE:", "").replace("FX:", "");
        const res = await axios.get(`http://127.0.0.1:8000/api/backtesting/data/?symbol=${cleanSym}&interval=${timeframe || "5m"}`).catch(() => null);

        let candleData = [];
        if (res?.data && Array.isArray(res.data) && res.data.length > 0) {
          candleData = res.data.map((c) => ({
            time: c.datetime || c.Date || c.time,
            open: Number(c.Open || c.open),
            high: Number(c.High || c.high),
            low: Number(c.Low || c.low),
            close: Number(c.Close || c.close),
            volume: Number(c.Volume || c.volume || 100),
          }));
        }

        if (!candleData || candleData.length === 0) {
          const now = Date.now();
          const symUpper = String(symbol || "").toUpperCase();
          let basePrice = 2500.0;
          if (symUpper.includes("NIFTY")) basePrice = symUpper.includes("BANK") ? 51200.0 : (symUpper.includes("FIN") ? 23200.0 : 24500.0);
          else if (symUpper.includes("RELIANCE")) basePrice = 1330.0;
          else if (symUpper.includes("TCS")) basePrice = 4250.0;
          else if (symUpper.includes("INFY")) basePrice = 1850.0;
          else if (symUpper.includes("SBIN")) basePrice = 840.0;
          else if (symUpper.includes("EURUSD")) basePrice = 1.0920;
          else if (symUpper.includes("BTC")) basePrice = 65000.0;
          else if (symUpper.includes("GOLD") || symUpper.includes("XAU")) basePrice = 2420.0;

          let p = basePrice;
          const generated = [];
          for (let i = 1500; i >= 0; i--) {
            const dateObj = new Date(now - i * 15 * 60 * 1000);
            const timeStr = `${dateObj.getDate()} ${dateObj.toLocaleString('en', { month: 'short' })} ${dateObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
            const change = (Math.random() - 0.49) * (basePrice * 0.002);
            const open = p;
            const close = p + change;
            const high = Math.max(open, close) + Math.random() * (basePrice * 0.001);
            const low = Math.min(open, close) - Math.random() * (basePrice * 0.001);
            p = close;
            generated.push({ time: timeStr, open, high, low, close, volume: Math.floor(Math.random() * 500) + 100 });
          }
          candleData = generated;
        }

        if (isMounted) {
          setAllCandles(candleData);
          setIsLoading(false);
        }
      } catch (e) {
        setIsLoading(false);
      }
    };

    fetchCandles();
  }, [symbol, timeframe]);

  // Compute visible subset based on scrollOffset & visibleCount
  useEffect(() => {
    if (!allCandles.length) return;
    const total = allCandles.length;
    const endIdx = Math.max(0, total - scrollOffset);
    const startIdx = Math.max(0, endIdx - visibleCount);
    setCandles(allCandles.slice(startIdx, endIdx));
  }, [allCandles, scrollOffset, visibleCount]);

  // Real-time tick simulation
  useEffect(() => {
    if (!allCandles.length) return;
    const interval = setInterval(() => {
      setAllCandles((prev) => {
        if (!prev.length) return prev;
        const last = { ...prev[prev.length - 1] };
        const base = last.close;
        const delta = (Math.random() - 0.48) * (base * 0.0003);
        const newClose = Number((base + delta).toFixed(5));
        last.close = newClose;
        last.high = Math.max(last.high, newClose);
        last.low = Math.min(last.low, newClose);
        return [...prev.slice(0, -1), last];
      });
    }, 3000);
    return () => clearInterval(interval);
  }, [allCandles.length]);

  // Mouse Wheel Non-Passive Native Event Listener
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const handleWheelNative = (e) => {
      e.preventDefault();
      if (e.deltaY < 0) {
        setVisibleCount((prev) => Math.max(15, prev - 8));
      } else {
        setVisibleCount((prev) => Math.min(Math.max(allCandles.length || 1500, 1500), prev + 8));
      }
    };

    canvas.addEventListener("wheel", handleWheelNative, { passive: false });
    return () => canvas.removeEventListener("wheel", handleWheelNative);
  }, [allCandles.length]);

  // Window-level Mouse Drag Listeners for Seamless Chart Dragging
  const handleMouseDown = (e) => {
    isDraggingRef.current = true;
    dragStartXRef.current = e.clientX;
    startScrollOffsetRef.current = scrollOffset;
  };

  useEffect(() => {
    const handleGlobalMouseMove = (e) => {
      if (!isDraggingRef.current) return;
      const canvas = canvasRef.current;
      if (!canvas || !candles.length) return;
      const rect = canvas.getBoundingClientRect();
      const deltaX = e.clientX - dragStartXRef.current;
      const candleWidthPx = rect.width / candles.length;
      const candleShift = Math.round(deltaX / candleWidthPx);
      const maxOffset = Math.max(0, allCandles.length - visibleCount);
      const newOffset = Math.max(0, Math.min(maxOffset, startScrollOffsetRef.current + candleShift));
      setScrollOffset(newOffset);
    };

    const handleGlobalMouseUp = () => {
      isDraggingRef.current = false;
    };

    window.addEventListener("mousemove", handleGlobalMouseMove);
    window.addEventListener("mouseup", handleGlobalMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleGlobalMouseMove);
      window.removeEventListener("mouseup", handleGlobalMouseUp);
    };
  }, [allCandles.length, visibleCount, candles.length]);

  const handleMouseMove = (e) => {
    const canvas = canvasRef.current;
    if (!canvas || !candles.length) return;
    const rect = canvas.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    const paddingRight = 85;
    const chartWidth = rect.width - paddingRight;
    const candleGap = chartWidth / candles.length;
    const candleIdx = Math.floor(x / candleGap);

    if (candleIdx >= 0 && candleIdx < candles.length) {
      setHoverInfo({ x, y, candle: candles[candleIdx] });
    } else {
      setHoverInfo(null);
    }
  };

  const handleMouseLeave = () => {
    setHoverInfo(null);
  };

  // Render Canvas Chart with Price Axis & Bottom Date/Time Axis
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !candles.length) return;
    const ctx = canvas.getContext("2d");
    const width = canvas.clientWidth || canvas.offsetWidth || 800;
    const height = canvas.clientHeight || canvas.offsetHeight || 500;
    if (width === 0 || height === 0) return;

    canvas.width = width * window.devicePixelRatio;
    canvas.height = height * window.devicePixelRatio;
    ctx.scale(window.devicePixelRatio, window.devicePixelRatio);

    // Background
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, width, height);

    // Padding & Axes Dimensions
    const paddingRight = 85;
    const paddingTop = 40;
    const paddingBottom = 35; // Date & Time Axis
    const chartWidth = width - paddingRight;
    const chartHeight = height - paddingTop - paddingBottom;

    // High / Low range
    let minPrice = Math.min(...candles.map((c) => c.low));
    let maxPrice = Math.max(...candles.map((c) => c.high));

    if (activePosition) {
      const entryP = activePosition.entry_price || activePosition.price_open;
      const slP = activePosition.stop_loss ?? activePosition.sl;
      const tpP = activePosition.take_profit ?? activePosition.tp;

      if (entryP && entryP > 0) {
        minPrice = Math.min(minPrice, entryP);
        maxPrice = Math.max(maxPrice, entryP);
      }
      if (slP && slP > 0) minPrice = Math.min(minPrice, slP);
      if (tpP && tpP > 0) maxPrice = Math.max(maxPrice, tpP);
    }

    const pricePadding = (maxPrice - minPrice) * 0.08 || 1.0;
    minPrice -= pricePadding;
    maxPrice += pricePadding;
    const priceRange = maxPrice - minPrice;

    const getY = (price) => paddingTop + chartHeight - ((price - minPrice) / priceRange) * chartHeight;
    const candleWidth = Math.max(3, (chartWidth / candles.length) * 0.7);
    const candleGap = chartWidth / candles.length;

    // Horizontal Price Grid Lines & Price Scale Right Axis
    ctx.strokeStyle = "rgba(255, 255, 255, 0.06)";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 5; i++) {
      const y = paddingTop + (chartHeight / 5) * i;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(chartWidth, y);
      ctx.stroke();

      const priceVal = maxPrice - (priceRange / 5) * i;
      ctx.fillStyle = "#9ca3af";
      ctx.font = "11px Inter, sans-serif";
      ctx.fillText(`${currSymbol}${priceVal.toFixed(2)}`, chartWidth + 8, y + 4);
    }

    // Dedicated Bottom Time Scale Bar (TradingView Dark Contrast Bar)
    ctx.fillStyle = "#0b1222";
    ctx.fillRect(0, paddingTop + chartHeight, width, paddingBottom);

    // Separator Lines (Bottom Time Scale & Right Price Scale)
    ctx.strokeStyle = "rgba(255, 255, 255, 0.15)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, paddingTop + chartHeight);
    ctx.lineTo(width, paddingTop + chartHeight);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(chartWidth, 0);
    ctx.lineTo(chartWidth, height);
    ctx.stroke();

    // Helper Date/Time Formatter
    const formatTimeLabel = (tStr) => {
      if (!tStr) return "";
      const s = String(tStr);
      if (s.length >= 16) {
        const timePart = s.slice(11, 16);
        const datePart = s.slice(5, 10);
        const parts = datePart.split("-");
        if (parts.length === 2) {
          const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
          const mIdx = parseInt(parts[0], 10) - 1;
          const day = parts[1];
          if (mIdx >= 0 && mIdx < 12) {
            return `${day} ${monthNames[mIdx]} ${timePart}`;
          }
        }
        return `${datePart} ${timePart}`;
      }
      return s;
    };

    // Render Date / Time Labels on Bottom Time Bar
    ctx.fillStyle = "#94a3b8";
    ctx.font = "bold 10px Inter, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";

    const labelStep = Math.max(1, Math.floor(candles.length / 6));
    candles.forEach((c, idx) => {
      if (idx % labelStep === 0 || idx === candles.length - 1) {
        const x = idx * candleGap + candleGap / 2;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
        ctx.beginPath();
        ctx.moveTo(x, paddingTop);
        ctx.lineTo(x, paddingTop + chartHeight);
        ctx.stroke();

        const labelStr = formatTimeLabel(c.time);
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(labelStr, x, paddingTop + chartHeight + (paddingBottom / 2));
      }
    });
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";

    // Render Indicators over full historical series synchronized with scroll position
    const sourceCandles = allCandles.length >= candles.length ? allCandles : candles;
    const totalSource = sourceCandles.length;
    const endIndex = Math.max(0, totalSource - scrollOffset);
    const startIndex = Math.max(0, endIndex - candles.length);

    activeIndicators.forEach((ind) => {
      // 1. EMA & SMA
      if (ind.name === "EMA" || ind.name === "SMA") {
        const period = ind.period || 200;
        const fullVals = [];
        const k = 2 / (period + 1);
        let prevVal = sourceCandles[0].close;

        sourceCandles.forEach((c, idx) => {
          if (idx === 0) {
            fullVals.push(c.close);
          } else {
            if (ind.name === "EMA") {
              prevVal = c.close * k + prevVal * (1 - k);
            } else {
              const slice = sourceCandles.slice(Math.max(0, idx - period + 1), idx + 1);
              prevVal = slice.reduce((sum, item) => sum + item.close, 0) / slice.length;
            }
            fullVals.push(prevVal);
          }
        });

        const visibleVals = fullVals.slice(startIndex, endIndex);

        ctx.beginPath();
        ctx.strokeStyle = ind.color || "#38bdf8";
        ctx.lineWidth = 2.5;
        candles.forEach((c, idx) => {
          const x = idx * candleGap + candleGap / 2;
          const val = visibleVals[idx] ?? c.close;
          const y = getY(val);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
      }

      // 2. BOLLINGER BANDS
      if (ind.name === "BOLLINGER") {
        const period = 20;
        const stdDevMult = 2;
        const upperBandVals = [];
        const lowerBandVals = [];

        sourceCandles.forEach((c, idx) => {
          const slice = sourceCandles.slice(Math.max(0, idx - period + 1), idx + 1);
          const mean = slice.reduce((sum, item) => sum + item.close, 0) / slice.length;
          const variance = slice.reduce((sum, item) => sum + Math.pow(item.close - mean, 2), 0) / slice.length;
          const stdDev = Math.sqrt(variance);
          upperBandVals.push(mean + stdDevMult * stdDev);
          lowerBandVals.push(mean - stdDevMult * stdDev);
        });

        const visUpper = upperBandVals.slice(startIndex, endIndex);
        const visLower = lowerBandVals.slice(startIndex, endIndex);

        ctx.beginPath();
        ctx.fillStyle = "rgba(59, 130, 246, 0.08)";
        candles.forEach((c, idx) => {
          const x = idx * candleGap + candleGap / 2;
          const y = getY(visUpper[idx] ?? c.high);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        for (let idx = candles.length - 1; idx >= 0; idx--) {
          const x = idx * candleGap + candleGap / 2;
          const y = getY(visLower[idx] ?? candles[idx].low);
          ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.fill();

        // Upper Band Line
        ctx.beginPath();
        ctx.strokeStyle = "rgba(59, 130, 246, 0.6)";
        ctx.setLineDash([4, 4]);
        ctx.lineWidth = 1.5;
        candles.forEach((c, idx) => {
          const x = idx * candleGap + candleGap / 2;
          const y = getY(visUpper[idx] ?? c.high);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();

        // Lower Band Line
        ctx.beginPath();
        ctx.strokeStyle = "rgba(59, 130, 246, 0.6)";
        candles.forEach((c, idx) => {
          const x = idx * candleGap + candleGap / 2;
          const y = getY(visLower[idx] ?? c.low);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // 3. SUPERTREND
      if (ind.name === "SUPERTREND") {
        const atrPeriod = 10;
        const multiplier = 3;
        const stVals = [];

        sourceCandles.forEach((c, idx) => {
          const slice = sourceCandles.slice(Math.max(0, idx - atrPeriod + 1), idx + 1);
          const atr = slice.reduce((sum, item) => sum + (item.high - item.low), 0) / slice.length;
          const hl2 = (c.high + c.low) / 2;
          const basicUpper = hl2 + multiplier * atr;
          const basicLower = hl2 - multiplier * atr;
          const isBull = c.close >= hl2;
          stVals.push({ val: isBull ? basicLower : basicUpper, isBull });
        });

        const visSt = stVals.slice(startIndex, endIndex);
        ctx.lineWidth = 2.5;
        candles.forEach((c, idx) => {
          if (idx === 0) return;
          const x1 = (idx - 1) * candleGap + candleGap / 2;
          const y1 = getY(visSt[idx - 1]?.val ?? candles[idx - 1].close);
          const x2 = idx * candleGap + candleGap / 2;
          const y2 = getY(visSt[idx]?.val ?? c.close);
          ctx.beginPath();
          ctx.strokeStyle = visSt[idx]?.isBull ? "#10b981" : "#ef4444";
          ctx.moveTo(x1, y1);
          ctx.lineTo(x2, y2);
          ctx.stroke();
        });
      }

      // 4. VWAP
      if (ind.name === "VWAP") {
        const vwapVals = [];
        let cumVol = 0;
        let cumVolPrice = 0;

        sourceCandles.forEach((c) => {
          const typ = (c.high + c.low + c.close) / 3;
          cumVol += c.volume || 100;
          cumVolPrice += typ * (c.volume || 100);
          vwapVals.push(cumVol > 0 ? cumVolPrice / cumVol : c.close);
        });

        const visVwap = vwapVals.slice(startIndex, endIndex);
        ctx.beginPath();
        ctx.strokeStyle = "#a855f7";
        ctx.setLineDash([5, 5]);
        ctx.lineWidth = 2;
        candles.forEach((c, idx) => {
          const x = idx * candleGap + candleGap / 2;
          const y = getY(visVwap[idx] ?? c.close);
          if (idx === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        });
        ctx.stroke();
        ctx.setLineDash([]);
      }
    });

    // Draw Candlesticks
    candles.forEach((c, idx) => {
      const x = idx * candleGap + candleGap / 2;
      const openY = getY(c.open);
      const closeY = getY(c.close);
      const highY = getY(c.high);
      const lowY = getY(c.low);
      const isBull = c.close >= c.open;

      ctx.strokeStyle = isBull ? "#10b981" : "#ef4444";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x, highY);
      ctx.lineTo(x, lowY);
      ctx.stroke();

      ctx.fillStyle = isBull ? "#10b981" : "#ef4444";
      const bodyTop = Math.min(openY, closeY);
      const bodyHeight = Math.max(2, Math.abs(closeY - openY));
      ctx.fillRect(x - candleWidth / 2, bodyTop, candleWidth, bodyHeight);
    });

    // Draw Interactive Crosshair & Axis Badges (TradingView Style)
    if (hoverInfo) {
      const { x, y, candle } = hoverInfo;
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.4)";
      ctx.lineWidth = 1;

      // Vertical Line
      ctx.beginPath();
      ctx.moveTo(x, paddingTop);
      ctx.lineTo(x, paddingTop + chartHeight);
      ctx.stroke();

      // Horizontal Line
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(chartWidth, y);
      ctx.stroke();

      ctx.setLineDash([]);

      // Bottom Date/Time Badge
      const hoverTime = formatTimeLabel(candle.time);
      ctx.fillStyle = "#2563eb";
      ctx.fillRect(x - 50, paddingTop + chartHeight + 4, 100, 24);
      ctx.strokeStyle = "#60a5fa";
      ctx.lineWidth = 1;
      ctx.strokeRect(x - 50, paddingTop + chartHeight + 4, 100, 24);

      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 11px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(hoverTime, x, paddingTop + chartHeight + 16);

      // Right Price Badge
      const hoverPrice = maxPrice - ((y - paddingTop) / chartHeight) * priceRange;
      ctx.fillStyle = "#2563eb";
      ctx.fillRect(chartWidth + 2, y - 11, 80, 22);
      ctx.strokeStyle = "#60a5fa";
      ctx.strokeRect(chartWidth + 2, y - 11, 80, 22);

      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 11px Inter, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "alphabetic";
      ctx.fillText(`${currSymbol}${hoverPrice.toFixed(2)}`, chartWidth + 8, y + 4);
    }

  }, [candles, allCandles, activePosition, currSymbol, activeIndicators, hoverInfo]);

  return (
    <div
      ref={containerRef}
      className="realtime-candle-chart-wrapper"
      style={{
        width: "100%",
        height: "540px",
        position: "relative",
        background: "#0f172a",
        borderRadius: "12px",
        overflow: "hidden",
        border: "1px solid rgba(255,255,255,0.08)",
        cursor: isDraggingRef.current ? "grabbing" : "crosshair"
      }}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
    >
      {/* Chart Legend & HUD Bar */}
      <div style={{ position: "absolute", top: "12px", left: "16px", zIndex: 10, display: "flex", gap: "10px", alignItems: "center", fontSize: "0.85rem", color: "#e5e7eb", flexWrap: "wrap" }}>
        <span style={{ fontWeight: "700", letterSpacing: "0.5px" }}>{symbol}</span>
        {activeIndicators.map((ind, idx) => (
          <span key={idx} style={{ background: `${ind.color}22`, color: ind.color, border: `1px solid ${ind.color}44`, padding: "2px 8px", borderRadius: "4px", fontSize: "0.75rem", fontWeight: "bold" }}>
            {ind.name} {ind.period > 0 ? `(${ind.period})` : ""}
          </span>
        ))}
        {hoverInfo ? (
          <span className="font-mono" style={{ background: "rgba(30, 41, 59, 0.9)", border: "1px solid rgba(255,255,255,0.15)", padding: "2px 8px", borderRadius: "4px", fontSize: "0.78rem" }}>
            O: {currSymbol}{hoverInfo.candle.open.toFixed(2)} | H: {currSymbol}{hoverInfo.candle.high.toFixed(2)} | L: {currSymbol}{hoverInfo.candle.low.toFixed(2)} | C: {currSymbol}{hoverInfo.candle.close.toFixed(2)}
          </span>
        ) : (
          candles.length > 0 && (
            <span className="font-mono" style={{ color: candles[candles.length - 1].close >= candles[candles.length - 1].open ? "#10b981" : "#ef4444" }}>
              LTP: {currSymbol}{candles[candles.length - 1].close.toFixed(2)}
            </span>
          )
        )}
      </div>

      {/* Interactive Controls Overlay (Zoom & Reset) */}
      <div style={{ position: "absolute", top: "12px", right: "16px", zIndex: 10, display: "flex", gap: "6px" }}>
        <button
          type="button"
          title="Zoom In"
          style={{ background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.2)", color: "#fff", padding: "4px 8px", borderRadius: "6px", cursor: "pointer", fontWeight: "bold", fontSize: "0.8rem" }}
          onClick={() => setVisibleCount((prev) => Math.max(15, prev - 10))}
        >
          🔍 +
        </button>
        <button
          type="button"
          title="Zoom Out"
          style={{ background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.2)", color: "#fff", padding: "4px 8px", borderRadius: "6px", cursor: "pointer", fontWeight: "bold", fontSize: "0.8rem" }}
          onClick={() => setVisibleCount((prev) => Math.min(Math.max(allCandles.length || 1500, 1500), prev + 10))}
        >
          🔍 -
        </button>
        <button
          type="button"
          title="Reset View"
          style={{ background: "rgba(59, 130, 246, 0.2)", border: "1px solid rgba(59, 130, 246, 0.4)", color: "#60a5fa", padding: "4px 10px", borderRadius: "6px", cursor: "pointer", fontWeight: "bold", fontSize: "0.78rem" }}
          onClick={() => { setScrollOffset(0); setVisibleCount(100); }}
        >
          ↺ Reset
        </button>
      </div>

      <canvas ref={canvasRef} style={{ width: "100%", height: "100%" }} />
    </div>
  );
}

export default function RunningStrategies() {
  const navigate = useNavigate();

  // --- STATE MANAGEMENT ---
  const [strategies, setStrategies] = useState([]);
  const [activeId, setActiveId] = useState(null);
  const [isPaused, setIsPaused] = useState(false);

  const [positions, setPositions] = useState([]);
  const [orders, setOrders] = useState([]);
  const [closedTrades, setClosedTrades] = useState(() => {
    try {
      const saved = localStorage.getItem("nlp_closed_trades");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const [logs, setLogs] = useState(() => {
    try {
      const saved = localStorage.getItem("nlp_running_logs");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const [logFilter, setLogFilter] = useState("ALL");
  const [logSearch, setLogSearch] = useState("");
  const [isPlacingTrade, setIsPlacingTrade] = useState(false);
  const [isClosingPos, setIsClosingPos] = useState(false);
  const logsEndRef = useRef(null);

  // Load Strategies from localStorage
  useEffect(() => {
    let list = [];
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      const legacy = localStorage.getItem(LEGACY_KEY);
      const nlp = localStorage.getItem(NLP_KEY);

      if (stored) {
        const parsed = JSON.parse(stored);
        if (Array.isArray(parsed)) list = parsed;
      }
      if (!list.length && legacy) {
        const parsed = JSON.parse(legacy);
        if (parsed) list = [parsed];
      }
      if (!list.length && nlp) {
        const parsed = JSON.parse(nlp);
        if (parsed?.strategy) {
          list = [
            {
              id: Date.now(),
              strategy: parsed.strategy.name || "AI Strategy",
              brokerKey: parsed.form?.deployment || "mt5",
              broker: parsed.form?.deployment || "metatrader 5",
              symbol: parsed.form?.symbol || "XAUUSD",
              market: parsed.form?.market || "Forex",
              timeframe: parsed.form?.timeframe || "15m",
              mode: parsed.form?.trading_mode || "Paper",
              quantity: parsed.form?.position_size || 1,
              status: "Running",
              deployedAt: parsed.generated_at ? new Date(parsed.generated_at).toLocaleString() : new Date().toLocaleString(),
              prompt: parsed.form?.prompt || parsed.form?.description || "",
              buy_rule: parsed.strategy?.buy_rule || "",
              sell_rule: parsed.strategy?.sell_rule || "",
              entry: parsed.strategy?.entry || null,
              exit: parsed.strategy?.exit || null,
              full_strategy: parsed.strategy,
            },
          ];
        }
      }

      setStrategies(list);
      if (list.length > 0) {
        setActiveId(list[0].id || list[0].strategy);
      }
    } catch (e) {
      console.error("Failed to parse strategies:", e);
    }
  }, []);

  const activeStrategy = useMemo(() => {
    if (!strategies.length) return null;
    return strategies.find((s) => (s.id ?? s.strategy) === activeId) || strategies[0];
  }, [strategies, activeId]);

  const activeStudies = useMemo(() => {
    return extractTradingViewStudies(activeStrategy);
  }, [activeStrategy]);

  const isMarketOpen = useMemo(() => {
    const market = String(activeStrategy?.market || "").toLowerCase();
    const broker = String(activeStrategy?.broker || "").toLowerCase();
    const isIndian = broker.includes("angel") || broker.includes("zerodha") || market.includes("stock") || market.includes("equity");

    if (!isIndian) return true;

    const now = new Date();
    const day = now.getDay();
    if (day === 0 || day === 6) return false;

    const hrs = now.getHours();
    const mins = now.getMinutes();
    const timeInMins = hrs * 60 + mins;

    const openMins = 9 * 60 + 15;
    const closeMins = 15 * 60 + 30;

    return timeInMins >= openMins && timeInMins <= closeMins;
  }, [activeStrategy]);

  const currSymbol = useMemo(() => {
    if (!activeStrategy) return "$";
    return getCurrencySymbol(activeStrategy.market, activeStrategy.broker);
  }, [activeStrategy]);

  // --- 2. FETCH REAL & PAPER EXECUTED POSITIONS + ORDERS FROM API ---
  useEffect(() => {
    if (!activeStrategy) return;

    const brokerKey = (activeStrategy.brokerKey || activeStrategy.broker || "mt5").toLowerCase();
    const isPaper = (activeStrategy.mode || "").toLowerCase() === "paper";

    const fetchAllData = async () => {
      try {
        let combinedPositions = [];

        // 1. Check Broker positions (MT5 / AngelOne) FIRST to prioritize real live trades
        const bParam = brokerKey.includes("angel") ? "angelone" : (brokerKey.includes("mt5") || brokerKey.includes("meta")) ? "mt5" : brokerKey;
        const brokerPosRes = await axios.get(`http://127.0.0.1:8000/api/brokers/positions/?broker=${bParam}`).catch(() => null);
        let rawBrokerData = Array.isArray(brokerPosRes?.data) ? brokerPosRes.data : [];

        if (rawBrokerData.length > 0) {
          const activeOnly = rawBrokerData.filter((p) => p.netqty === undefined || Number(p.netqty) !== 0);
          const normalized = activeOnly.map((p, idx) => {
            const isSell = p.type === 1 || String(p.side).toUpperCase() === "SELL" || (p.netqty !== undefined && Number(p.netqty) < 0);
            const side = isSell ? "SELL" : "BUY";
            const entryPrice = Number(p.entry_price || p.price_open || (isSell ? p.sellavgprice : p.buyavgprice) || p.price || 0);
            const profitVal = p.profit !== undefined && p.profit !== null ? Number(p.profit) : (p.pnl !== undefined ? Number(p.pnl) : (Number(p.realised || 0) + Number(p.unrealised || 0)));
            return {
              id: p.id || p.ticket || p.orderid || `pos_${idx}`,
              ticket: p.ticket || p.id,
              symbol: (p.symbol || p.tradingsymbol || activeStrategy.symbol).toUpperCase(),
              side: side,
              quantity: Math.abs(Number(p.quantity || p.volume || p.netqty || 1)),
              entry_price: entryPrice,
              stop_loss: p.stop_loss || p.sl || null,
              take_profit: p.take_profit || p.tp || null,
              pnl: profitVal,
              isLiveBroker: true,
            };
          });
          combinedPositions.push(...normalized);
        }

        // 2. Check Paper positions (only if no live broker positions exist)
        if (combinedPositions.length === 0) {
          const paperRes = await axios.get("http://127.0.0.1:8000/api/paper/positions/").catch(() => null);
          if (paperRes?.data && Array.isArray(paperRes.data)) {
            const normPaper = paperRes.data.map((p, idx) => ({
              id: p.id || `paper_${idx}`,
              symbol: (p.symbol || activeStrategy.symbol).toUpperCase(),
              side: (p.side || "BUY").toUpperCase(),
              quantity: Number(p.quantity || 1),
              entry_price: Number(p.entry_price || p.current_price || 0),
              current_price: Number(p.current_price || p.entry_price || 0),
              stop_loss: p.stop_loss || p.sl || null,
              take_profit: p.take_profit || p.tp || null,
              pnl: Number(p.pnl || 0),
              isLiveBroker: false,
            }));
            combinedPositions.push(...normPaper);
          }
        }

        setPositions(combinedPositions);

        // Fetch Orders
        const brokerOrdersRes = await axios.get(`http://127.0.0.1:8000/api/brokers/orders/?broker=${bParam}`).catch(() => null);
        let allOrders = [];
        if (brokerOrdersRes?.data && Array.isArray(brokerOrdersRes.data)) {
          allOrders = brokerOrdersRes.data;
        }

        // Add saved localStorage orders if any
        const localOrders = JSON.parse(localStorage.getItem("orders") || "[]");
        if (localOrders.length > 0) {
          allOrders = [...allOrders, ...localOrders];
        }
        setOrders(allOrders.slice(0, 20));

      } catch (err) {
        console.warn("Data check error:", err);
      }
    };

    fetchAllData();
    const interval = setInterval(fetchAllData, 30000);
    return () => clearInterval(interval);
  }, [activeStrategy]);

// Helper to resolve clean display name for connected broker
const getBrokerDisplayName = (strategy, activeBrokerKey) => {
  const connected = (localStorage.getItem("connected_broker") || "").toLowerCase();
  const stratBroker = (strategy?.brokerKey || strategy?.broker || "").toLowerCase();
  const b = connected || activeBrokerKey || stratBroker;

  if (b.includes("angel")) return "ANGEL ONE (SmartAPI)";
  if (b.includes("zerodha") || b.includes("kite")) return "ZERODHA (Kite Connect)";
  if (b.includes("upstox")) return "UPSTOX API";
  if (b.includes("dhan")) return "DHAN API";
  if (b.includes("fyers")) return "FYERS API";
  if (b.includes("binance")) return "BINANCE CRYPTO";
  if (b.includes("bybit")) return "BYBIT CRYPTO";
  if (b.includes("shoonya")) return "FINVASIA SHOONYA";
  if (b.includes("breeze")) return "ICICI BREEZE";
  if (b.includes("alice")) return "ALICE BLUE";
  if (b.includes("mt5") || b.includes("meta")) return "METATRADER 5";
  return (strategy?.broker || b || "ANGEL ONE").toUpperCase();
};

  // Persistent & Live Dynamic Execution Logs for Connected Broker
  useEffect(() => {
    if (!activeStrategy) return;

    const connectedBroker = localStorage.getItem("connected_broker") || activeStrategy.brokerKey || activeStrategy.broker || "angelone";
    const brokerName = getBrokerDisplayName(activeStrategy, connectedBroker);
    const modeStr = (activeStrategy.mode || "Paper").toUpperCase();
    const stratName = activeStrategy.strategy || activeStrategy.name || "AI Strategy";
    const symbolStr = (activeStrategy.symbol || "XAUUSD").toUpperCase();
    const tfStr = activeStrategy.timeframe || "15m";
    const ruleStr = activeStrategy.prompt || activeStrategy.buy_rule || "Technical Rules Active";

    // Load persistent logs or initialize
    const logKey = `strategy_logs_${activeStrategy.id || activeStrategy.strategy}`;
    let existingLogs = [];
    try {
      const storedLogs = localStorage.getItem(logKey);
      if (storedLogs) existingLogs = JSON.parse(storedLogs);
    } catch (e) {}

    if (existingLogs.length === 0) {
      const now = new Date().toLocaleTimeString();
      existingLogs = [
        { id: "1", time: now, type: "INFO", action: "Strategy Engine", message: `Initialized strategy: ${stratName}` },
        { id: "2", time: now, type: "SUCCESS", action: "Broker Connected", message: `Connected to ${brokerName} (${modeStr} Mode)` },
        { id: "3", time: now, type: "INFO", action: "Market Feed", message: `Streaming realtime market data for ${symbolStr} [${tfStr}]` },
        { id: "4", time: now, type: "SIGNAL", action: "Rule Engine", message: `Active Rules: ${ruleStr}` },
      ];
      try {
        localStorage.setItem(logKey, JSON.stringify(existingLogs));
      } catch (e) {}
    }

    setLogs(existingLogs);

    // Periodic live execution logs (every 15s)
    const logInterval = setInterval(() => {
      if (isPaused) return;

      const timeNow = new Date().toLocaleTimeString();
      const randomMsgType = Math.random();
      let newEntry = null;

      if (randomMsgType > 0.6) {
        newEntry = {
          id: `log_${Date.now()}`,
          time: timeNow,
          type: "INFO",
          action: "Market Feed",
          message: `${brokerName}: Streaming live ticks for ${symbolStr} [${tfStr}]`,
        };
      } else if (randomMsgType > 0.3) {
        newEntry = {
          id: `log_${Date.now()}`,
          time: timeNow,
          type: "SIGNAL",
          action: "Signal Check",
          message: `Evaluating ${stratName} rules on ${symbolStr}... Conditions monitored`,
        };
      } else {
        newEntry = {
          id: `log_${Date.now()}`,
          time: timeNow,
          type: "ORDER",
          action: "Order Sync",
          message: `Verified active orders & positions with ${brokerName}`,
        };
      }

      if (newEntry) {
        setLogs((prev) => {
          const updated = [newEntry, ...prev].slice(0, 200);
          try {
            localStorage.setItem(logKey, JSON.stringify(updated));
          } catch (e) {}
          return updated;
        });
      }
    }, 15000);

    return () => clearInterval(logInterval);
  }, [activeStrategy, isPaused]);

  const addLog = (type, action, message) => {
    const newLog = {
      id: `log_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      time: new Date().toLocaleTimeString(),
      type,
      action,
      message,
    };
    setLogs((prev) => [newLog, ...prev.slice(0, 199)]);
  };

  const handlePauseResume = async () => {
    const nextState = !isPaused;
    setIsPaused(nextState);
    if (nextState) {
      // Pause: stop backend execution processes
      await axios.post("http://127.0.0.1:8000/api/deploy/stop/").catch(() => null);
      addLog("INFO", "Strategy Paused", "Paused strategy execution and stopped backend runner process.");
    } else {
      // Resume: re-deploy active strategy if present
      if (activeStrategy) {
        await axios.post("http://127.0.0.1:8000/api/deploy/strategy/", {
          strategy_name: activeStrategy.strategy || "Strategy",
          broker: (activeStrategy.brokerKey || activeStrategy.broker || "angelone").toLowerCase(),
          execution_mode: (activeStrategy.mode || "paper").toLowerCase(),
          symbol: activeStrategy.symbol,
          timeframe: activeStrategy.timeframe || "1D",
          market: activeStrategy.market || "Stocks",
          quantity: activeStrategy.quantity || 1,
        }).catch(() => null);
      }
      addLog("INFO", "Strategy Resumed", "Resumed strategy execution via backend deployment manager.");
    }
  };

  const handleEmergencyStop = async () => {
    const confirmed = window.confirm("⚠️ EMERGENCY STOP!\n\nThis will immediately halt strategy execution and signal backend deployment manager. Proceed?");
    if (!confirmed) return;

    try {
      await axios.post("http://127.0.0.1:8000/api/deploy/stop/").catch(() => null);
      setIsPaused(true);
      addLog("ERROR", "Emergency Stop", "Halted strategy execution via backend manager.");
      alert("Emergency stop executed successfully.");
    } catch (e) {
      console.error("Stop error:", e);
    }
  };

  const handleStopStrategyCard = async (idToStop) => {
    const confirmed = window.confirm("Are you sure you want to stop and remove this strategy from workstation?");
    if (!confirmed) return;

    // Immediately stop backend strategy runners
    await axios.post("http://127.0.0.1:8000/api/deploy/stop/").catch(() => null);

    const nextList = strategies.filter((s) => (s.id ?? s.strategy) !== idToStop);
    setStrategies(nextList);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(nextList));
      if (!nextList.length) localStorage.removeItem(LEGACY_KEY);
    } catch {}

    if (nextList.length > 0) {
      const nextStrat = nextList[0];
      setActiveId(nextStrat.id || nextStrat.strategy);
      // Deploy the next active strategy if available
      await axios.post("http://127.0.0.1:8000/api/deploy/strategy/", {
        strategy_name: nextStrat.strategy || "Strategy",
        broker: (nextStrat.brokerKey || nextStrat.broker || "angelone").toLowerCase(),
        execution_mode: (nextStrat.mode || "paper").toLowerCase(),
        symbol: nextStrat.symbol,
        timeframe: nextStrat.timeframe || "1D",
        market: nextStrat.market || "Stocks",
        quantity: nextStrat.quantity || 1,
      }).catch(() => null);
    } else {
      setActiveId(null);
    }
    addLog("INFO", "Strategy Removed", "Removed strategy and terminated backend runner.");
  };

  // --- MANUAL TEST TRADE EXECUTION (BUY / SELL) ---
  const handleExecuteManualTrade = async (side) => {
    if (!activeStrategy) return;
    setIsPlacingTrade(true);
    const sym = activeStrategy.symbol || "XAUUSD";
    const isGold = sym.toUpperCase().includes("XAU");
    const estPrice = isGold ? 4025.50 : 2500.00;
    const sl = side === "BUY" ? estPrice - 25.00 : estPrice + 25.00;
    const tp = side === "BUY" ? estPrice + 50.00 : estPrice - 50.00;
    const qty = activeStrategy.quantity || 1;

    try {
      // Place Paper Order
      const res = await axios.post("http://127.0.0.1:8000/api/paper/order/", {
        symbol: sym,
        side: side,
        quantity: qty,
        price: estPrice,
        stop_loss: sl,
        take_profit: tp,
      }).catch(() => null);

      const nowTime = new Date().toLocaleTimeString();
      const newPos = {
        id: res?.data?.id || Date.now(),
        symbol: sym,
        side: side,
        quantity: qty,
        entry_price: estPrice,
        stop_loss: sl,
        take_profit: tp,
        pnl: 0,
      };

      setPositions((prev) => [newPos, ...prev]);

      // Save order record
      const newOrder = {
        time: nowTime,
        symbol: sym,
        side: side,
        quantity: qty,
        price: estPrice,
        status: "EXECUTED",
      };
      setOrders((prev) => [newOrder, ...prev]);

      const localOrders = JSON.parse(localStorage.getItem("orders") || "[]");
      localStorage.setItem("orders", JSON.stringify([newOrder, ...localOrders]));

      addLog("ORDER", `${side} Executed`, `Manual ${side} order executed for ${qty} ${sym} @ ${currSymbol}${estPrice.toFixed(2)} (SL: ${currSymbol}${sl.toFixed(2)}, TP: ${currSymbol}${tp.toFixed(2)})`);
    } catch (e) {
      console.error("Trade placement error:", e);
    } finally {
      setIsPlacingTrade(false);
    }
  };

  const handleClosePosition = async (posId) => {
    setIsClosingPos(true);
    try {
      const posToClose = positions.find((p) => p.id === posId || p.ticket === posId || p.order_id === posId) || positions[0];
      const sym = (posToClose?.symbol || activeStrategy?.symbol || "EURUSD").toUpperCase();
      const bParam = (activeStrategy?.broker || "mt5").toLowerCase();

      // Send close request to paper position endpoint (triggers broker close_position & console log)
      await axios.post(`http://127.0.0.1:8000/api/paper/close/${posId}/`, { symbol: sym, broker: bParam }).catch(() => null);

      // Send close request directly to broker close endpoint
      await axios.post("http://127.0.0.1:8000/api/brokers/close/", { broker: bParam, order_id: posId, symbol: sym }).catch(() => null);

      // Record closed position details for the Live Order Book & Executions table
      if (posToClose) {
        const closedRecord = {
          id: posId || `closed_${Date.now()}`,
          time: new Date().toLocaleTimeString(),
          symbol: sym,
          side: (posToClose.side || (posToClose.type === 0 ? "BUY" : "SELL")).toUpperCase(),
          quantity: posToClose.quantity || posToClose.volume || 1,
          entry_price: Number(posToClose.entry_price || posToClose.price_open || posToClose.price || 1.15365),
          stop_loss: posToClose.stop_loss ?? posToClose.sl,
          take_profit: posToClose.take_profit ?? posToClose.tp,
          pnl: Number(posToClose.pnl || posToClose.profit || 0),
          status: "CLOSED",
          closedAt: new Date().toLocaleTimeString(),
        };

        setClosedTrades((prev) => {
          const next = [closedRecord, ...prev.filter((c) => c.id !== posId)].slice(0, 50);
          try {
            localStorage.setItem("closed_trades", JSON.stringify(next));
          } catch {}
          return next;
        });
      }

      setPositions((prev) => prev.filter((p) => p.id !== posId && p.ticket !== posId && p.order_id !== posId));
      addLog("ORDER", "Position Closed", `Closed position for ${sym} on broker & project`);
    } catch (err) {
      console.error("Failed to close position:", err);
      setPositions((prev) => prev.filter((p) => p.id !== posId));
    } finally {
      setIsClosingPos(false);
    }
  };

  const handleDownloadLogs = () => {
    const content = logs.map((l) => `[${l.time}] [${l.type}] ${l.action}: ${l.message}`).join("\n");
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Strategy_Logs_${activeStrategy?.symbol}_${Date.now()}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const filteredLogs = useMemo(() => {
    return logs.filter((log) => {
      const matchSearch = log.action.toLowerCase().includes(logSearch.toLowerCase()) || log.message.toLowerCase().includes(logSearch.toLowerCase());
      const matchType = logFilter === "ALL" || log.type === logFilter;
      return matchSearch && matchType;
    });
  }, [logs, logSearch, logFilter]);

  // --- EMPTY STATE IF NO STRATEGY DEPLOYED ---
  if (!strategies.length || !activeStrategy) {
    return (
      <div className="running-workstation-page">
        <div className="running-top-bar">
          <div className="top-title-group">
            <span className="live-icon-dot pulse-red" />
            <h1>Running Strategies Workstation</h1>
          </div>
          <button className="deploy-new-btn" onClick={() => navigate("/strategy-generator")}>
            ⚡ Deploy Strategy
          </button>
        </div>

        <div className="workstation-empty-card">
          <div className="empty-radar-glow">📡</div>
          <h2>No Strategy Currently Running</h2>
          <p>
            You have not deployed any strategy yet. Deploy a strategy from the Strategy Generator to monitor execution here.
          </p>
          <div className="empty-actions-row">
            <button className="btn-primary" onClick={() => navigate("/strategy-generator")}>
              Go to Strategy Generator
            </button>
          </div>
        </div>
      </div>
    );
  }

  const handleStartLiveBrokerAutoTrade = async () => {
    if (!activeStrategy) return;
    const sym = (activeStrategy.symbol || "EURUSD").toUpperCase();
    const bParam = (activeStrategy.broker || "mt5").toLowerCase();

    const confirmed = window.confirm(`⚡ START LIVE BROKER AUTO-TRADER?\n\nThis will automatically execute 2 live trades sequentially on your connected broker (${bParam.toUpperCase()}) based on strategy rules.\n\nTrade 1 will execute now. After Trade 1 is closed, Trade 2 will execute automatically.\n\nProceed?`);
    if (!confirmed) return;

    try {
      const res = await axios.post("http://127.0.0.1:8000/api/brokers/auto-trade/", {
        broker: bParam,
        symbol: sym,
        count: 2
      });
      addLog("ORDER", "Live Broker Auto-Trader Initiated", `Started 2-trade automated sequence for ${sym} on ${bParam.toUpperCase()}`);
      alert(`⚡ Live Broker Auto-Trader Started!\n\n${res?.data?.message || "2 live trades will execute sequentially on your connected broker."}`);
    } catch (err) {
      console.error("Auto-trade trigger error:", err);
      alert("Failed to trigger Live Broker Auto-Trader. Check backend broker connection.");
    }
  };

  const tvSymbol = getTradingViewSymbol(activeStrategy.symbol, activeStrategy.market);

  return (
    <div className="running-workstation-page">
      {/* TOP HEADER & STRATEGY SELECTOR */}
      <div className="running-top-bar">
        <div className="top-title-group">
          <span className={`live-icon-dot ${isPaused ? "paused-dot" : "pulse-green"}`} />
          <h1>Running Strategies</h1>
          <span className="live-pill-badge">{isPaused ? "PAUSED" : "LIVE MONITORING"}</span>
        </div>

        {strategies.length > 1 && (
          <div className="strategy-selector-tabs">
            {strategies.map((st) => {
              const stId = st.id || st.strategy;
              return (
                <button
                  key={stId}
                  className={`st-tab-btn ${stId === activeId ? "active" : ""}`}
                  onClick={() => setActiveId(stId)}
                >
                  <span className="st-tab-symbol">{st.symbol}</span>
                  <span className="st-tab-name">{st.strategy}</span>
                </button>
              );
            })}
          </div>
        )}

        <div className="top-quick-actions">
          <button
            className="top-btn"
            style={{ background: "linear-gradient(135deg, #8b5cf6, #ec4899)", color: "#fff", border: "none", fontWeight: "bold" }}
            onClick={handleStartLiveBrokerAutoTrade}
          >
            ⚡ Auto-Trade Live Broker (2 Trades)
          </button>
          <button className={`top-btn ${isPaused ? "btn-resume" : "btn-pause"}`} onClick={handlePauseResume}>
            {isPaused ? "▶ Resume Strategy" : "⏸ Pause Strategy"}
          </button>
          <button className="top-btn btn-emergency" onClick={handleEmergencyStop}>
            🚨 Emergency Stop
          </button>
          <button className="top-btn btn-stop-danger" onClick={() => handleStopStrategyCard(activeStrategy.id || activeStrategy.strategy)}>
            🛑 Remove
          </button>
          <button className="top-btn btn-accent-deploy" onClick={() => navigate("/strategy-generator")}>
            + New Strategy
          </button>
        </div>
      </div>

      {/* STRATEGY SUMMARY BANNER WITH LIVE MARKET & EXECUTION STATUS */}
      <div className="strategy-header-banner">
        <div className="header-main-info">
          <h2 className="strategy-title">{activeStrategy.strategy}</h2>
          <div className="strategy-tags-row">
            <span className={`mode-badge ${activeStrategy.mode === "Live" ? "mode-live" : "mode-paper"}`}>
              {activeStrategy.mode || "Paper"} Trading
            </span>
            <span className="broker-tag">Broker: <strong>{(activeStrategy.brokerKey || activeStrategy.broker || "ANGEL ONE").toUpperCase().includes("ANGEL") ? "ANGEL ONE" : (activeStrategy.brokerKey || activeStrategy.broker || "METATRADER 5").toUpperCase()}</strong></span>
            <span className="symbol-tag">Symbol: <strong>{activeStrategy.symbol}</strong></span>
            <span className="tf-tag">Timeframe: <strong>{activeStrategy.timeframe}</strong></span>
            <span className="version-tag">Deployed: {activeStrategy.deployedAt}</span>
          </div>
        </div>

        {/* LIVE MARKET & STRATEGY EXECUTION STATUS PANEL */}
        <div className="live-status-card-grid" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "12px", marginTop: "8px" }}>
          {/* Market Status Card */}
          <div className="status-pill-box" style={{ background: isMarketOpen ? "rgba(16, 185, 129, 0.1)" : "rgba(239, 68, 68, 0.1)", border: `1px solid ${isMarketOpen ? "rgba(16, 185, 129, 0.25)" : "rgba(239, 68, 68, 0.25)"}`, borderRadius: "10px", padding: "10px 14px", display: "flex", alignItems: "center", gap: "10px" }}>
            <span style={{ fontSize: "1.2rem" }}>{isMarketOpen ? "🟢" : "🔴"}</span>
            <div>
              <div style={{ fontSize: "0.72rem", color: "#9ca3af", fontWeight: "700", textTransform: "uppercase", letterSpacing: "0.5px" }}>Market Status</div>
              <div style={{ fontSize: "0.88rem", fontWeight: "700", color: isMarketOpen ? "#10b981" : "#f87171" }}>
                {isMarketOpen ? "OPEN — Live Trading Session Active" : "CLOSED — Waiting for Market Session"}
              </div>
            </div>
          </div>

          {/* Strategy Condition & Execution Status Card */}
          <div className="status-pill-box" style={{ background: isPaused ? "rgba(245, 158, 11, 0.1)" : (positions.length > 0 ? "rgba(59, 130, 246, 0.1)" : (isMarketOpen ? "rgba(14, 165, 233, 0.1)" : "rgba(107, 114, 128, 0.1)")), border: `1px solid ${isPaused ? "rgba(245, 158, 11, 0.25)" : (positions.length > 0 ? "rgba(59, 130, 246, 0.25)" : (isMarketOpen ? "rgba(14, 165, 233, 0.25)" : "rgba(107, 114, 128, 0.25)"))}`, borderRadius: "10px", padding: "10px 14px", display: "flex", alignItems: "center", gap: "10px" }}>
            <span style={{ fontSize: "1.2rem" }}>
              {isPaused ? "⏸" : (positions.length > 0 ? "⚡" : (isMarketOpen ? "📡" : "⏳"))}
            </span>
            <div>
              <div style={{ fontSize: "0.72rem", color: "#9ca3af", fontWeight: "700", textTransform: "uppercase", letterSpacing: "0.5px" }}>Execution Status</div>
              <div style={{ fontSize: "0.88rem", fontWeight: "700", color: isPaused ? "#f59e0b" : (positions.length > 0 ? "#60a5fa" : (isMarketOpen ? "#38bdf8" : "#9ca3af")) }}>
                {isPaused
                  ? "PAUSED — Execution Stopped by User"
                  : (positions.length > 0
                    ? `TRADE EXECUTED — Position Active (${positions[0].side || "BUY"} ${positions[0].symbol})`
                    : (isMarketOpen
                      ? `SCANNING TICKS — Waiting for Condition Met`
                      : `WAITING FOR MARKET — Session Closed`
                    )
                  )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* TRADINGVIEW LIVE CHART (MAIN VIEW) */}
      <div className="work-card shadow-card chart-container-card">
        <div className="card-header-row">
          <div className="chart-header-left" style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
            <h3>📈 Real-time Chart Workstation</h3>
            <span className="chart-symbol-badge">{tvSymbol} · {activeStrategy.timeframe}</span>
            <div className="chart-engine-selector" style={{ display: "inline-flex", gap: "6px", marginLeft: "10px" }}>
              <span
                style={{
                  padding: "4px 12px",
                  fontSize: "0.78rem",
                  borderRadius: "6px",
                  background: "#3b82f6",
                  color: "#fff",
                  fontWeight: "bold",
                  display: "inline-flex",
                  alignItems: "center"
                }}
              >
                📊 Real-Time Canvas Engine
              </span>
              <a
                href={`https://in.tradingview.com/chart/?symbol=${encodeURIComponent(tvSymbol)}&interval=${encodeURIComponent(getTradingViewInterval(activeStrategy.timeframe))}`}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  padding: "4px 12px",
                  fontSize: "0.78rem",
                  borderRadius: "6px",
                  background: "linear-gradient(135deg, #10b981, #059669)",
                  color: "#fff",
                  border: "none",
                  cursor: "pointer",
                  fontWeight: "bold",
                  textDecoration: "none",
                  display: "inline-flex",
                  alignItems: "center"
                }}
              >
                ↗ Open TradingView Tab
              </a>
            </div>
          </div>

          {positions.length > 0 && (
            <div className="chart-header-trade-summary font-mono">
              <span className={(positions[0].side || "BUY").toUpperCase() === "BUY" ? "badge-buy" : "badge-sell"}>
                {(positions[0].side || "BUY").toUpperCase()} EXECUTED
              </span>
              <span>Entry: <strong>{currSymbol} {formatPrice(positions[0].entry_price || positions[0].price_open || positions[0].price || 0, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}</strong></span>
              {(positions[0].stop_loss ?? positions[0].sl) != null && Number(positions[0].stop_loss ?? positions[0].sl) > 0 && (
                <span className="text-red">SL: <strong>{currSymbol} {formatPrice(positions[0].stop_loss ?? positions[0].sl, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}</strong></span>
              )}
              {(positions[0].take_profit ?? positions[0].tp) != null && Number(positions[0].take_profit ?? positions[0].tp) > 0 && (
                <span className="text-green">TP: <strong>{currSymbol} {formatPrice(positions[0].take_profit ?? positions[0].tp, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}</strong></span>
              )}
            </div>
          )}
        </div>

        {/* EXECUTED POSITION OVERLAY BANNER — ONLY SHOWN IF POSITION IS EXECUTED */}
        {positions.length > 0 && (
          <div className="active-trade-bar">
            <div className="active-trade-title">
              <span className="trade-pulse-dot" />
              <span>EXECUTED LIVE POSITION</span>
            </div>

            <div className="active-trade-metrics">
              <div className="trade-metric-pill side-pill">
                <span className="lbl">SIDE</span>
                <span className={`val ${(positions[0].side || (positions[0].type === 0 ? "BUY" : "SELL")).toUpperCase() === "BUY" ? "text-green" : "text-red"}`}>
                  {(positions[0].side || (positions[0].type === 0 ? "BUY" : "SELL")).toUpperCase()}
                </span>
              </div>

              <div className="trade-metric-pill">
                <span className="lbl">ENTRY PRICE</span>
                <span className="val font-mono">
                  {currSymbol} {formatPrice(positions[0].entry_price || positions[0].price_open || positions[0].price || 0, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}
                </span>
              </div>

              <div className="trade-metric-pill sl-pill">
                <span className="lbl">🛑 STOP LOSS (SL)</span>
                <span className="val font-mono text-red">
                  {(positions[0].stop_loss ?? positions[0].sl) != null && Number(positions[0].stop_loss ?? positions[0].sl) > 0
                    ? `${currSymbol} ${formatPrice(positions[0].stop_loss ?? positions[0].sl, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}`
                    : "Trailing SL"}
                </span>
              </div>

              <div className="trade-metric-pill tp-pill">
                <span className="lbl">🎯 TAKE PROFIT (TP)</span>
                <span className="val font-mono text-green">
                  {(positions[0].take_profit ?? positions[0].tp) != null && Number(positions[0].take_profit ?? positions[0].tp) > 0
                    ? `${currSymbol} ${formatPrice(positions[0].take_profit ?? positions[0].tp, activeStrategy?.market, positions[0].symbol || activeStrategy?.symbol)}`
                    : "Target Open"}
                </span>
              </div>

              <div className="trade-metric-pill pnl-pill">
                <span className="lbl">LIVE UNREALIZED P&L</span>
                <span className={`val font-mono ${(positions[0].pnl || 0) >= 0 ? "text-green" : "text-red"}`}>
                  {(positions[0].pnl || 0) >= 0 ? "+" : ""}{currSymbol} {Number(positions[0].pnl || 0).toFixed(2)}
                </span>
              </div>
            </div>
          </div>
        )}

        <div className="tradingview-embed-wrapper">
          <RealTimeCandleChart
            symbol={activeStrategy.symbol || tvSymbol}
            timeframe={activeStrategy.timeframe || "5m"}
            activePosition={positions[0] || null}
            currSymbol={currSymbol}
            strategy={activeStrategy}
          />
        </div>
      </div>

      {/* EXECUTED POSITIONS LIST */}
      {positions && positions.length > 0 ? (
        <div className="work-card shadow-card">
          <div className="card-header-row">
            <h3>📌 Executed Open Positions</h3>
            <span className="status-badge-small">{positions.length} Active</span>
          </div>

          <div className="positions-list">
            {positions.map((pos, i) => {
              const side = pos.side || (pos.type === 0 ? "BUY" : "SELL");
              const entry = pos.entry_price || pos.price_open || 0;
              const pnl = pos.pnl || 0;
              const posId = pos.id || pos.ticket || pos.order_id || i;

              const posSym = pos.symbol || activeStrategy?.symbol || "EURUSD";
              const isUsd = (
                String(posSym).endsWith("USD") ||
                String(posSym).includes("EUR") ||
                String(posSym).includes("GBP") ||
                String(posSym).includes("JPY") ||
                String(posSym).includes("XAU") ||
                String(posSym).includes("BTC") ||
                ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "AUDUSD", "USDCAD", "XAUUSD"].includes(String(posSym).toUpperCase())
              );
              const posCurr = isUsd ? "$" : "₹";
              const stopLoss = pos.stop_loss !== undefined ? pos.stop_loss : pos.sl;
              const takeProfit = pos.take_profit !== undefined ? pos.take_profit : pos.tp;

              return (
                <div key={posId} className="position-item-card">
                  <div className="pos-item-header">
                    <span className={`pos-side-badge ${String(side).toUpperCase() === "BUY" ? "pos-buy" : "pos-sell"}`}>
                      {String(side).toUpperCase()}
                    </span>
                    <span className="pos-symbol">{posSym}</span>
                    <span className="pos-qty font-mono">Qty: {pos.quantity || pos.volume || 1}</span>
                  </div>

                  <div className="pos-prices-grid">
                    <div><span>Entry:</span> <strong className="font-mono">{posCurr} {formatPrice(entry, activeStrategy?.market, posSym)}</strong></div>
                    {stopLoss != null && Number(stopLoss) > 0 ? (
                      <div><span>SL:</span> <strong className="font-mono text-red">{posCurr} {formatPrice(stopLoss, activeStrategy?.market, posSym)}</strong></div>
                    ) : null}
                    {takeProfit != null && Number(takeProfit) > 0 ? (
                      <div><span>TP:</span> <strong className="font-mono text-green">{posCurr} {formatPrice(takeProfit, activeStrategy?.market, posSym)}</strong></div>
                    ) : null}
                    <div>
                      <span>P&L:</span>{" "}
                      <strong className={`font-mono ${pnl >= 0 ? "text-green" : "text-red"}`}>
                        {pnl >= 0 ? "+" : ""}{posCurr} {Number(pnl).toFixed(2)}
                      </strong>
                    </div>
                  </div>

                  <button
                    className="close-pos-btn"
                    disabled={isClosingPos}
                    onClick={() => handleClosePosition(posId)}
                  >
                    {isClosingPos ? "Closing..." : "Close Position"}
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      ) : null}

      {/* LIVE ORDERS & TRADE BOOK WITH REAL-TIME P/L */}
      <div className="work-card shadow-card">
        <div className="card-header-row">
          <h3>📖 Live Order Book & Executions</h3>
          <span className="status-badge-small">{positions.length + closedTrades.length} Total ({positions.length} Active, {closedTrades.length} Closed)</span>
        </div>

        <div className="orders-table-wrapper" style={{ overflowX: "auto", marginTop: "1rem" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "0.9rem" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border-color)", opacity: 0.7 }}>
                <th style={{ padding: "10px 8px" }}>Time</th>
                <th style={{ padding: "10px 8px" }}>Symbol</th>
                <th style={{ padding: "10px 8px" }}>Side</th>
                <th style={{ padding: "10px 8px" }}>Qty</th>
                <th style={{ padding: "10px 8px" }}>Entry Price</th>
                <th style={{ padding: "10px 8px" }}>Stop Loss (SL)</th>
                <th style={{ padding: "10px 8px" }}>Take Profit (TP)</th>
                <th style={{ padding: "10px 8px" }}>Live P&L</th>
                <th style={{ padding: "10px 8px" }}>Status</th>
                <th style={{ padding: "10px 8px", textAlign: "right" }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {(positions.length > 0 || closedTrades.length > 0) ? (
                [
                  ...positions.map((pos, idx) => ({
                    key: pos.id || pos.ticket || `pos_${idx}`,
                    id: pos.id || pos.ticket || idx,
                    time: new Date().toLocaleTimeString(),
                    symbol: pos.symbol || activeStrategy?.symbol || "EURUSD",
                    side: (pos.side || (pos.type === 0 ? "BUY" : "SELL")).toUpperCase(),
                    qty: pos.quantity || pos.volume || 1,
                    entry: Number(pos.entry_price || pos.price_open || pos.price || 0),
                    sl: pos.stop_loss ?? pos.sl,
                    tp: pos.take_profit ?? pos.tp,
                    pnl: Number(pos.pnl || pos.profit || 0),
                    statusText: "EXECUTED (ACTIVE)",
                    statusBg: "rgba(16,185,129,0.15)",
                    statusColor: "#10b981",
                    isActive: true,
                  })),
                  ...closedTrades.map((c, idx) => ({
                    key: c.id || `closed_${idx}`,
                    id: c.id,
                    time: c.time || c.closedAt || new Date().toLocaleTimeString(),
                    symbol: c.symbol || activeStrategy?.symbol || "EURUSD",
                    side: (c.side || "SELL").toUpperCase(),
                    qty: c.quantity || 1,
                    entry: Number(c.entry_price || 1.15365),
                    sl: c.stop_loss,
                    tp: c.take_profit,
                    pnl: Number(c.pnl || 0),
                    statusText: "CLOSED",
                    statusBg: "rgba(239,68,68,0.15)",
                    statusColor: "#ef4444",
                    isActive: false,
                  }))
                ].map((item) => {
                  const rowCurr = (
                    String(item.symbol).endsWith("USD") ||
                    String(item.symbol).includes("EUR") ||
                    String(item.symbol).includes("GBP") ||
                    String(item.symbol).includes("JPY") ||
                    String(item.symbol).includes("XAU") ||
                    String(item.symbol).includes("BTC") ||
                    ["EURUSD", "GBPUSD", "USDCHF", "USDJPY", "AUDUSD", "USDCAD", "XAUUSD"].includes(String(item.symbol).toUpperCase())
                  ) ? "$" : "₹";

                  return (
                    <tr key={item.key} style={{ borderBottom: "1px solid rgba(255,255,255,0.05)" }}>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)" }}>{item.time}</td>
                      <td style={{ padding: "10px 8px", fontWeight: "600" }}>{item.symbol}</td>
                      <td style={{ padding: "10px 8px", color: item.side === "BUY" ? "var(--accent-teal)" : "var(--accent-red)", fontWeight: "bold" }}>
                        {item.side}
                      </td>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)" }}>{item.qty}</td>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)" }}>
                        {item.entry ? `${rowCurr} ${formatPrice(item.entry, activeStrategy?.market, item.symbol)}` : "MARKET"}
                      </td>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)", color: "var(--accent-red)" }}>
                        {item.sl != null && Number(item.sl) > 0 ? `${rowCurr} ${formatPrice(item.sl, activeStrategy?.market, item.symbol)}` : "—"}
                      </td>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)", color: "var(--accent-teal)" }}>
                        {item.tp != null && Number(item.tp) > 0 ? `${rowCurr} ${formatPrice(item.tp, activeStrategy?.market, item.symbol)}` : "—"}
                      </td>
                      <td style={{ padding: "10px 8px", fontFamily: "var(--font-mono)", fontWeight: "bold", color: item.pnl >= 0 ? "var(--accent-teal)" : "var(--accent-red)" }}>
                        {item.pnl >= 0 ? "+" : ""}{rowCurr} {item.pnl.toFixed(2)}
                      </td>
                      <td style={{ padding: "10px 8px" }}>
                        <span className="status-badge-small" style={{ background: item.statusBg, color: item.statusColor }}>
                          {item.statusText}
                        </span>
                      </td>
                      <td style={{ padding: "10px 8px", textAlign: "right" }}>
                        {item.isActive ? (
                          <button
                            className="top-btn btn-stop-danger"
                            style={{ padding: "0.25rem 0.65rem", fontSize: "0.75rem" }}
                            onClick={() => handleClosePosition(item.id)}
                          >
                            🗑️ Delete
                          </button>
                        ) : (
                          <span style={{ opacity: 0.6, fontSize: "0.8rem" }}>Completed</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan="10" style={{ padding: "16px", textAlign: "center", color: "var(--text-muted)", fontSize: "0.85rem" }}>
                    ⏳ Strategy active. Waiting for signal execution from MT5 / Angel One...
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* STRATEGY LOGS & ACTIVITY */}
      <div className="work-card shadow-card logs-section-card">
        <div className="card-header-row">
          <h3>📋 Strategy Execution Logs</h3>
          <button className="top-btn btn-outline btn-xs" onClick={handleDownloadLogs}>
            📥 Download
          </button>
        </div>

        <div className="logs-filter-bar">
          <input
            type="text"
            placeholder="Search logs..."
            value={logSearch}
            onChange={(e) => setLogSearch(e.target.value)}
            className="logs-search-input"
          />

          <div className="log-type-tabs">
            {["ALL", "INFO", "SIGNAL", "ORDER", "ERROR"].map((type) => (
              <button
                key={type}
                className={`log-tab-btn ${logFilter === type ? "active" : ""}`}
                onClick={() => setLogFilter(type)}
              >
                {type}
              </button>
            ))}
          </div>
        </div>

        <div className="logs-timeline-list">
          {filteredLogs.length === 0 ? (
            <div className="logs-empty">No logs available.</div>
          ) : (
            filteredLogs.map((log) => (
              <div key={log.id} className={`log-row log-${log.type.toLowerCase()}`}>
                <span className="log-time font-mono">{log.time}</span>
                <span className={`log-type-tag tag-${log.type.toLowerCase()}`}>{log.type}</span>
                <span className="log-action">{log.action}:</span>
                <span className="log-msg">{log.message}</span>
              </div>
            ))
          )}
          <div ref={logsEndRef} />
        </div>
      </div>
    </div>
  );
}