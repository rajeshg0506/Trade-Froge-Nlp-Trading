import { useState, useEffect } from "react";
import axios from "axios";
import { useNavigate } from "react-router-dom";
import { generateStrategy, BASE_URL } from "../../api/auth";
import DeploymentConfig from "../../components/deployment/DeploymentConfig";
import "./StrategyGenerator.css";

const MARKETS = ["Stocks", "Forex", "Crypto", "Futures", "Options"];

const DEPLOYMENT_TARGETS = {
  Stocks: [
    { label: "Zerodha Kite Connect", value: "zerodha" },
    { label: "Angel One", value: "angelone" },
    { label: "Upstox", value: "upstox" },
  ],
  Futures: [
    { label: "Zerodha Kite Connect", value: "zerodha" },
    { label: "Angel One", value: "angelone" },
    { label: "Upstox", value: "upstox" },
  ],
  Options: [
    { label: "Zerodha Kite Connect", value: "zerodha" },
    { label: "Angel One", value: "angelone" },
    { label: "Upstox", value: "upstox" },
  ],
  Forex: [{ label: "Metatrader 5", value: "mt5" }],
  Crypto: [
    { label: "Binance", value: "binance" },
    { label: "TradingView", value: "tradingview" },
  ],
};

const SYMBOL_PLACEHOLDER = {
  Stocks: "e.g. RELIANCE, TCS, INFY",
  Futures: "e.g. NIFTY24DECFUT",  
  Options: "e.g. NIFTY24DEC22000CE",
  Forex: "e.g. EURUSD, GBPUSD",
  Crypto: "e.g. BTCUSDT, ETHUSDT",
};

const TIMEFRAMES = ["1m", "5m", "15m", "30m", "1H", "4H", "1D", "1W"];
const STORAGE_KEY = "nlp_last_strategy";

// Every strategy the user generates gets appended here so the History page
// (History.jsx) can list past generations. Must match HISTORY_STORAGE_KEY /
// the strategy shape History.jsx reads — see loadGeneratedStrategies() there.
const HISTORY_STORAGE_KEY = "nlp_strategy_history";
const MAX_HISTORY_ITEMS = 50;

// Very small best-effort split of a free-text description into buy/sell
// clauses, used only as a fallback when the backend doesn't return explicit
// buy_rule/sell_rule fields. Mirrors the same fallback in Backtesting.jsx.
function extractBuySellRules(text) {
  if (!text || typeof text !== "string") return { buy: "", sell: "" };
  // See matching comment in Backtesting.jsx: split on any directional
  // trading action (buy/sell/short/long/enter/exit/cover, including "go
  // long"/"go short") or risk-management term (stop loss, take profit,
  // etc — included only as a boundary so that text doesn't bleed into the
  // buy/sell clause it follows), then classify each resulting clause.
  const TRIGGER =
    "(?:go\\s+long|go\\s+short|enter\\s+long|enter\\s+short|buy|sell|short|long|enter|exit|cover|" +
    "stop[\\s-]?loss|take[\\s-]?profit|trail(?:ing)?[\\s-]?stop|risk\\s*(?:per\\s*trade)?|position\\s*size|lot\\s*size)";
  const clauses = text
    .split(new RegExp(`(?:^|[.;\\n]|,\\s*(?:and\\s+)?|\\band\\s+)(?=\\s*\\b${TRIGGER}\\b)`, "i"))
    .map((s) => s.trim().replace(/^[,.;]+\s*/, ""))
    .filter(Boolean);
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
  const buyClause  = clauses.find((c) => isBuy(c) && !isSell(c)) || clauses.find(isBuy) || "";
  const sellClause = clauses.find((c) => isSell(c) && !isBuy(c)) || clauses.find(isSell) || "";
  const cap = (c) => (c ? c.charAt(0).toUpperCase() + c.slice(1) : "");
  return { buy: cap(buyClause), sell: cap(sellClause) };
}

// Real activity feed, shared across pages — must match ACTIVITY_LOG_KEY /
// pushActivity() in Backtesting.jsx and History.jsx. History.jsx's "Recent
// Activity" panel reads this instead of showing static demo entries.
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

function readHistory() {
  try {
    const raw = localStorage.getItem(HISTORY_STORAGE_KEY);
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function writeHistory(list) {
  try {
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(list.slice(0, MAX_HISTORY_ITEMS)));
  } catch {
    // Storage full or unavailable — history just won't record this one, safe to ignore.
  }
}

// Builds and stores a History.jsx-shaped entry for a freshly generated
// strategy, and returns its id so callers (e.g. the deploy handler) can
// update it later.
function appendStrategyToHistory({ form, result }) {
  const today = new Date().toISOString().slice(0, 10);
  const fallbackRules = extractBuySellRules(form.description);

  const entry = {
    id: `gen_${Date.now()}`,
    source: "generated", // tags this as real (vs History.jsx's built-in demo rows)
    name: result.name || "Untitled Strategy",
    market: form.market,
    symbol: form.symbol,
    exchange: form.exchange || "",
    timeframe: form.timeframe,
    created: today,
    lastUsed: today,
    returnPct: 0,
    trades: 0,
    winRatePct: 0,
    status: "Generated",
    favorite: false,
    prompt: form.description,
    description: result.description || form.description,
    rules: {
      buy: result.buy_rule || fallbackRules.buy || "—",
      sell: result.sell_rule || fallbackRules.sell || "—",
    },
    risk: {
      riskPct: form.risk_pct,
      sl: result.stop_loss ?? "—",
      tp: result.take_profit ?? "—",
    },
    indicators: (result.indicators || []).map(
      (ind) => `${ind.name}${ind.period ? ` (${ind.period})` : ""}`
    ),
    pythonCode: result.python_code || "",
    pineScript: result.pine_script || "",
    strategyPath: result.strategy_path || "",
    deploymentTarget: result.deployment_target || "",
    tradingMode: form.trading_mode,
  };

  writeHistory([entry, ...readHistory()]);
  pushActivity({
    label: `Generated ${entry.name}`,
    meta: `${entry.symbol} · ${entry.market}`,
  });
  return entry.id;
}

// Called after a successful MT5 deploy so the matching History card flips to
// the "Deployed" status/badge without waiting for a full page reload.
function markHistoryEntryDeployed(id) {
  if (!id) return;
  const today = new Date().toISOString().slice(0, 10);
  writeHistory(
    readHistory().map((s) =>
      s.id === id ? { ...s, status: "Deployed", lastUsed: today } : s
    )
  );
}

export default function StrategyGenerator() {
  const navigate = useNavigate();

  const [form, setForm] = useState({
    description: "",
    market: "Stocks",
    deployment: "zerodha",
    symbol: "",
    timeframe: "1D",
    trading_mode: "Paper",
    position_size: "1%",
    risk_pct: 1.0,
  });
  const [strategy, setStrategy] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [historyId, setHistoryId] = useState(null);
  const [brokerConnected, setBrokerConnected] = useState(false);
  const [showDeployModal, setShowDeployModal] = useState(false);
  const [deployConfig, setDeployConfig] = useState({
    quantity: 1,
    execution: form.trading_mode === "Live" ? "live" : "paper",
    stop_loss: "",
    take_profit: "",
    trailing_stop: false,
  });

  useEffect(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        setStrategy(parsed.strategy);
        if (parsed.form) {
          setForm((p) => ({ ...p, ...parsed.form }));
        }
      } catch {}
    }
  }, []);

  useEffect(() => {
    const broker = localStorage.getItem("connected_broker");
    if (broker) {
      setBrokerConnected(true);
    }
  }, []);

  const handleMarketChange = (e) => {
    const market = e.target.value;
    setForm((prev) => ({
      ...prev,
      market,
      deployment: DEPLOYMENT_TARGETS[market][0].value,
    }));
  };

  const handleChange = (e) =>
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!form.description.trim()) return;

    if (!form.symbol.trim()) {
      setError("A trading symbol is required (e.g. RELIANCE). This exact symbol will be used for backtesting.");
      return;
    }

    setError("");
    setLoading(true);
    setStrategy(null);
    try {
      const selectedDeployment = DEPLOYMENT_TARGETS[form.market].find(
        (option) => option.value === form.deployment
      ) || DEPLOYMENT_TARGETS[form.market][0];

      const payload = {
        ...form,
        deployment_target: selectedDeployment.value,
      };
      delete payload.deployment;

      const { data } = await generateStrategy(payload);
      console.log("AI Response:", data);

      // Always display the deployment target that was actually requested
      // (selectedDeployment, derived from the Market + Deployment Target
      // fields the user just submitted) rather than whatever the backend
      // happens to echo back in data.deployment_target. The two should
      // always agree, but if the backend response doesn't reliably reflect
      // what was requested, trusting it here is what causes the result
      // card to show the wrong provider tag (e.g. "ZERODHA" right after
      // generating with Forex/Metatrader 5 selected).
      const requestedDeploymentTarget = selectedDeployment.value;

      let result = {};

      if (data.result?.strategy) {
        result = {
          ...data.result.strategy,
          python_code: data.result.python || "",
          pine_script: "",
          strategy_path:
            data.generated_files?.strategy_file ||
            data.generated_files?.export_file ||
            "",
          deployment_target: requestedDeploymentTarget,
        };
      } else if (data.result?.python) {
        result = {
          name: "Python Strategy",
          description: form.description,
          deployment_target: requestedDeploymentTarget,
          python_code: data.result.python,
          pine_script: "",
          strategy_path:
            data.generated_files?.strategy_file ||
            data.generated_files?.export_file ||
            "",
        };
      } else if (data.result?.pine) {
        result = {
          name: "TradingView Strategy",
          description: form.description,
          deployment_target: requestedDeploymentTarget,
          python_code: "",
          pine_script: data.result.pine,
          strategy_path:
            data.generated_files?.strategy_file ||
            data.generated_files?.export_file ||
            "",
        };
      }

      setStrategy(result);
      console.log("Result:", result);

      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        strategy: result,
        form,
        generated_at: new Date().toISOString(),
      }));

      setHistoryId(appendStrategyToHistory({ form, result }));
    } catch (err) {
      setError(
        err.response?.data?.error ||
        "Code generation failed. Check your API key and try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleClear = () => {
    setStrategy(null);
    setHistoryId(null);
    localStorage.removeItem(STORAGE_KEY);
  };

  const handleGoToBacktest = () => navigate("/backtesting");

  const handleDeploy = async () => {
    console.log("=== DEPLOY BUTTON CLICKED ===");
    console.log("Broker Connected:", brokerConnected);
    console.log("Stored Broker:", localStorage.getItem("connected_broker"));
    console.log("Strategy:", strategy);

    if (!brokerConnected) {
      alert("Please connect your broker before deploying.");
      return;
    }

    if (!strategy?.strategy_path && !strategy?.python_code) {
      alert("No strategy generated.");
      return;
    }

    if (form.trading_mode === "Live") {
      const confirmed = window.confirm(
        "WARNING!\n\n" +
        "You are about to start LIVE TRADING.\n\n" +
        "Real orders will be placed through your broker.\n\n" +
        "Do you want to continue?"
      );

      if (!confirmed) {
        return;
      }
    }

    try {
      console.log("=== SENDING DEPLOY REQUEST ===");

      const response = await axios.post(
        `${BASE_URL}/api/deploy/deploy/`,
        {
          strategy_path: strategy.strategy_path || undefined,
          python_code: strategy.strategy_path ? undefined : strategy.python_code,
          strategy_name: strategy.name,
          broker: form.deployment,
          execution_mode:
            form.trading_mode === "Paper"
              ? "paper"
              : "live",
          quantity: Number(deployConfig.quantity),
          stop_loss: deployConfig.stop_loss,
          take_profit: deployConfig.take_profit,
          trailing_stop: deployConfig.trailing_stop,
        }
      );

      if (response?.data?.message) {
        pushActivity({
          label:
            form.trading_mode === "Paper"
              ? "Paper strategy deployed"
              : "Live strategy deployed",
          meta: `${form.symbol} · ${strategy.name || "Strategy"}`,
          icon: "",
        });

        const runningStrategies = JSON.parse(
          localStorage.getItem("running_strategies") || "[]"
        );

        runningStrategies.unshift({
          id: Date.now(),
          strategy: strategy.name,
          broker:
            DEPLOYMENT_TARGETS[form.market]
              .find(d => d.value === form.deployment)?.label,
          symbol: form.symbol,
          market: form.market,
          timeframe: form.timeframe,
          mode: form.trading_mode,
          quantity: deployConfig.quantity,
          status: "Running",
          deployedAt: new Date().toLocaleString(),
          prompt: form.prompt || form.description || "",
          buy_rule: strategy.buy_rule || "",
          sell_rule: strategy.sell_rule || "",
          entry: strategy.entry || null,
          exit: strategy.exit || null,
          full_strategy: strategy,
        });

        localStorage.setItem(
          "running_strategies",
          JSON.stringify(runningStrategies)
        );

        const existingOrders = JSON.parse(
          localStorage.getItem("orders") || "[]"
        );

        existingOrders.unshift({
          time: new Date().toLocaleTimeString(),
          symbol: form.symbol,
          side: "BUY",
          quantity: deployConfig.quantity,
          status: "Running",
        });

        localStorage.setItem(
          "orders",
          JSON.stringify(existingOrders)
        );

        alert(
          ` ${response.data.message}\n\n` +
          `Strategy : ${strategy.name}\n` +
          `Broker   : ${
            DEPLOYMENT_TARGETS[form.market]
              .find(d => d.value === form.deployment)?.label
          }\n` +
          `Mode     : ${form.trading_mode}`
        );

        navigate("/running-strategies");
      }
    } catch (err) {
      console.error(err);
      alert(err.response?.data?.message || "Deployment failed.");
    }
  };

  return (
    <div className="sg-page">
      <div className="sg-hero">
        <img
          src="https://images.unsplash.com/photo-1642790106117-e829e14a795f?w=1400&auto=format&fit=crop&q=70"
          alt="Trading"
          className="sg-hero-img"
        />
        <div className="sg-hero-overlay" />
        <div className="sg-hero-content">
          <span className="sg-hero-badge"> TradeForge AI</span>
          <h1>AI Strategy Builder</h1>
          <p>Describe your trading idea and let AI build a deployable strategy.</p>
        </div>
      </div>

      <div className="sg-body">
        {strategy && (
          <div className="sg-saved-notice">
            <span></span>
            <span>Strategy saved · {strategy.name} · Symbol: <strong>{form.symbol}</strong></span>
            <button className="sg-clear-btn" onClick={handleClear}>✕ Clear</button>
          </div>
        )}

        <div className="sg-form-card">
          <h2 className="sg-card-title">Create Strategy</h2>
          <form onSubmit={handleSubmit} className="sg-form">
            <div className="sg-form-row">
              <div className="sg-field">
                <label>Market</label>
                <select name="market" value={form.market} onChange={handleMarketChange}>
                  {MARKETS.map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </div>
              <div className="sg-field">
                <label>Broker</label>
                <select name="deployment" value={form.deployment} onChange={handleChange}>
                  {DEPLOYMENT_TARGETS[form.market].map((d) => (
                    <option key={d.value} value={d.value}>{d.label}</option>
                  ))}
                </select>
              </div>
              <div className="sg-field">
                <label>Exchange</label>
                <input
                  name="exchange"
                  value={form.exchange}
                  onChange={handleChange}
                  placeholder="e.g. NSE, BSE, NASDAQ"
                />
              </div>
            </div>

            <div className="sg-form-row">
              <div className="sg-field">
                <label>Symbol <span className="required-mark">*required</span></label>
                <input
                  name="symbol"
                  value={form.symbol}
                  onChange={handleChange}
                  placeholder={SYMBOL_PLACEHOLDER[form.market]}
                  required
                  className={!form.symbol.trim() ? "sg-input-required" : ""}
                />
                <div className="symbol-suggestions-pills" style={{ display: "flex", gap: "6px", marginTop: "6px", flexWrap: "wrap" }}>
                  {(
                    form.market === "Stocks" ? ["RELIANCE", "TCS", "INFY", "HDFCBANK", "SBIN"] :
                    form.market === "Futures" ? ["NIFTY25AUG26FUT", "BANKNIFTY25AUG26FUT", "RELIANCE25AUG26FUT"] :
                    form.market === "Options" ? ["NIFTY11AUG2622000CE", "NIFTY11AUG2622200PE", "BANKNIFTY11AUG2648000CE"] :
                    form.market === "Forex" ? ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"] :
                    ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
                  ).map((s) => (
                    <button
                      key={s}
                      type="button"
                      style={{
                        padding: "2px 8px",
                        fontSize: "0.72rem",
                        borderRadius: "4px",
                        background: form.symbol === s ? "#10b981" : "rgba(255,255,255,0.08)",
                        color: "#fff",
                        border: "1px solid rgba(255,255,255,0.15)",
                        cursor: "pointer"
                      }}
                      onClick={() => setForm((prev) => ({ ...prev, symbol: s }))}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
              <div className="sg-field">
                <label>Timeframe</label>
                <select name="timeframe" value={form.timeframe} onChange={handleChange}>
                  {TIMEFRAMES.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div className="sg-field">
                <label>Trading Mode</label>
                <select name="trading_mode" value={form.trading_mode} onChange={handleChange}>
                  <option value="Paper">Paper Trading</option>
                  <option value="Live">Live Trading</option>
                </select>
              </div>
            </div>

            <div className="sg-form-row">
              <div className="sg-field">
                <label>
                  {form.market === "Forex" || form.market === "Crypto" ? "Lot Size (Volume)" : "Quantity / Lots"}
                </label>
                <input
                  name="position_size"
                  value={form.position_size}
                  onChange={handleChange}
                  placeholder={
                    form.market === "Forex" ? "e.g. 0.01, 0.10, 1.00 Lot" :
                    form.market === "Crypto" ? "e.g. 0.1 BTC, 1.0 Lot" :
                    "e.g. 1 Lot, 65 Qty, 500 Shares"
                  }
                />
                <div className="lot-size-pills" style={{ display: "flex", gap: "6px", marginTop: "6px", flexWrap: "wrap" }}>
                  {(
                    form.market === "Forex" ? ["0.01 Lot", "0.10 Lot", "0.50 Lot", "1.00 Lot"] :
                    form.market === "Crypto" ? ["0.01 BTC", "0.10 BTC", "1.00 BTC"] :
                    ["1 Lot", "2 Lots", "5 Lots", "50 Qty", "500 Qty"]
                  ).map((qtyVal) => (
                    <button
                      key={qtyVal}
                      type="button"
                      style={{
                        padding: "2px 8px",
                        fontSize: "0.72rem",
                        borderRadius: "4px",
                        background: form.position_size === qtyVal ? "#3b82f6" : "rgba(255,255,255,0.08)",
                        color: "#fff",
                        border: "1px solid rgba(255,255,255,0.15)",
                        cursor: "pointer"
                      }}
                      onClick={() => setForm((prev) => ({ ...prev, position_size: qtyVal }))}
                    >
                      {qtyVal}
                    </button>
                  ))}
                </div>
              </div>
              <div className="sg-field">
                <label>Risk Per Trade (%)</label>
                <input
                  type="number"
                  step="0.1"
                  min="0.1"
                  max="10"
                  name="risk_pct"
                  value={form.risk_pct}
                  onChange={handleChange}
                />
              </div>
              <div className="sg-field" />
            </div>

            <div className="sg-field">
              <label>Describe Your Strategy</label>
              <textarea
                name="description"
                value={form.description}
                onChange={handleChange}
                rows={5}
                required
                placeholder={`Describe your strategy in plain English.\n\nExample: "Buy when price breaks above the 20 EMA with RSI above 50 and volume 1.5x the average. Stop loss at recent swing low. Take profit at 1:2 risk reward."`}
              />
            </div>

            {error && <div className="sg-error-box"><span>⚠</span> {error}</div>}

            <button type="submit" className="sg-submit-btn" disabled={loading}>
              {loading
                ? <><span className="btn-spinner" /> Generating Strategy…</>
                : <>Generate Strategy</>}
            </button>
          </form>
        </div>

        {loading && (
          <div className="sg-skeleton-card">
            <div className="sk-line sk-w50" />
            <div className="sk-line sk-w30" />
            <div className="sk-block" />
          </div>
        )}

        {strategy && !loading && (
          <div className="sg-result">
            <div className="sg-meta-card">
              <h2> Strategy Generated Successfully</h2>
              <div className="summary-grid">
                <div className="summary-row">
                  <span>Strategy</span>
                  <strong>{strategy.name}</strong>
                </div>
                <div className="summary-row">
                  <span>Market</span>
                  <strong>{form.market}</strong>
                </div>
                <div className="summary-row">
                  <span>Broker</span>
                  <strong>{
                    DEPLOYMENT_TARGETS[form.market]
                      .find(b => b.value === form.deployment)?.label
                  }</strong>
                </div>
                <div className="summary-row">
                  <span>Symbol</span>
                  <strong>{form.symbol}</strong>
                </div>
                <div className="summary-row">
                  <span>Timeframe</span>
                  <strong>{form.timeframe}</strong>
                </div>
                <div className="summary-row">
                  <span>Execution</span>
                  <strong>{form.trading_mode}</strong>
                </div>
              </div>
            </div>

            <DeploymentConfig
              selectedBroker={form.deployment}
              selectedMode={form.trading_mode}
              brokerConnected={brokerConnected}
              setBrokerConnected={setBrokerConnected}
            />

            <div className="action-buttons">
              <button className="backtest-btn" onClick={handleGoToBacktest}>
                Run Backtest
              </button>

              <button
                className="deploy-btn"
                onClick={() => {
                  console.log("Deploy button clicked");
                  handleDeploy();
                }}
              >
                 Deploy Strategy
              </button>
            </div>

            <div className="sg-analysis-card">
              <h3>AI Strategy Analysis</h3>
              <div className="analysis-grid">
                <div>
                  <h4>Entry Rule</h4>
                  <p>{strategy.buy_rule || "Generated from AI description"}</p>
                </div>
                <div>
                  <h4>Exit Rule</h4>
                  <p>{strategy.sell_rule || "Generated from AI description"}</p>
                </div>
                <div>
                  <h4>Risk</h4>
                  <p>{form.risk_pct}% Per Trade</p>
                </div>
                <div>
                  <h4>Status</h4>
                  <p> Ready for Backtesting & Deployment</p>
                </div>
              </div>
            </div>

            {strategy.risk_notes && (
              <div className="sg-risk-card">
                <span className="sg-risk-icon"></span>
                <p>{strategy.risk_notes}</p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}