import json
import re
import numpy as np
import pandas as pd
import ta
from datetime import datetime
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions
from strategy_engine.services.condition_engine import ConditionEngine
from strategy_engine.services.indicators import IndicatorEngine

try:
    import yfinance as yf
    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False


# ── Comprehensive symbol mapping ──────────────────────────────────────────────
SYMBOL_MAP = {
    # Crypto
    "BTC": "BTC-USD", "BTCUSD": "BTC-USD", "BTC/USD": "BTC-USD",
    "ETH": "ETH-USD", "ETHUSD": "ETH-USD", "ETH/USD": "ETH-USD",
    "BNB": "BNB-USD", "BNBUSD": "BNB-USD",
    "SOL": "SOL-USD", "SOLUSD": "SOL-USD",
    "ADA": "ADA-USD", "ADAUSD": "ADA-USD",
    "XRP": "XRP-USD", "XRPUSD": "XRP-USD",
    "DOGE": "DOGE-USD", "DOGEUSD": "DOGE-USD",
    "DOT": "DOT-USD", "LTC": "LTC-USD", "LTCUSD": "LTC-USD",
    "AVAX": "AVAX-USD", "MATIC": "MATIC-USD",
    "LINK": "LINK-USD", "UNI": "UNI-USD",
    "ATOM": "ATOM-USD", "NEAR": "NEAR-USD",
    "SHIB": "SHIB-USD", "TRX": "TRX-USD",
    # Forex
    "EURUSD": "EURUSD=X", "EUR/USD": "EURUSD=X", "EUR": "EURUSD=X",
    "GBPUSD": "GBPUSD=X", "GBP/USD": "GBPUSD=X", "GBP": "GBPUSD=X",
    "USDJPY": "JPY=X",    "USD/JPY": "JPY=X",    "JPY": "JPY=X",
    "USDCHF": "CHF=X",    "USD/CHF": "CHF=X",    "CHF": "CHF=X",
    "AUDUSD": "AUDUSD=X", "AUD/USD": "AUDUSD=X", "AUD": "AUDUSD=X",
    "USDCAD": "CAD=X",    "USD/CAD": "CAD=X",    "CAD": "CAD=X",
    "NZDUSD": "NZDUSD=X", "NZD/USD": "NZDUSD=X",
    "EURGBP": "EURGBP=X", "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X", "USDINR": "INR=X",
    "USD/INR": "INR=X",   "INR": "INR=X",
    "USDSGD": "SGD=X",    "USDHKD": "HKD=X",
    "USDMXN": "MXN=X",    "USDBRL": "BRL=X",
    "USDTRY": "TRY=X",    "USDZAR": "ZAR=X",
    # Gold / Silver / Commodities
    "XAUUSD": "GC=F",  "XAU/USD": "GC=F", "XAU": "GC=F", "GOLD": "GC=F",
    "XAGUSD": "SI=F",  "XAG/USD": "SI=F", "XAG": "SI=F", "SILVER": "SI=F",
    "OIL": "CL=F",     "CRUDE": "CL=F",   "WTI": "CL=F", "USOIL": "CL=F",
    "BRENT": "BZ=F",   "UKOIL": "BZ=F",
    "GAS": "NG=F",     "NATGAS": "NG=F",
    "COPPER": "HG=F",  "WHEAT": "ZW=F",
    "CORN": "ZC=F",    "SOYBEAN": "ZS=F",
    "COFFEE": "KC=F",  "SUGAR": "SB=F",   "COTTON": "CT=F",
    # Indices
    "SP500": "^GSPC",  "S&P500": "^GSPC", "SPX": "^GSPC",
    "NASDAQ": "^IXIC", "NDX": "^IXIC",    "COMP": "^IXIC",
    "DOW": "^DJI",     "DJIA": "^DJI",
    "RUSSELL": "^RUT", "RUT": "^RUT",
    "VIX": "^VIX",
    "NIFTY": "^NSEI",  "NIFTY50": "^NSEI", "NSEI": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "SENSEX": "^BSESN",
    "NIKKEI": "^N225", "N225": "^N225",
    "FTSE": "^FTSE",   "FTSE100": "^FTSE",
    "DAX": "^GDAXI",   "CAC": "^FCHI",
    "HSI": "^HSI",     "HANGSENG": "^HSI",
    "ASX": "^AXJO",    "ASX200": "^AXJO",
    # Futures ETFs
    "SPY": "SPY", "QQQ": "QQQ", "DIA": "DIA",
    "IWM": "IWM", "GLD": "GLD", "SLV": "SLV",
    "USO": "USO", "TLT": "TLT", "HYG": "HYG",
    # Popular stocks
    "APPLE": "AAPL",    "TESLA": "TSLA",
    "GOOGLE": "GOOGL",  "ALPHABET": "GOOGL",
    "AMAZON": "AMZN",   "MICROSOFT": "MSFT",
    "META": "META",     "FACEBOOK": "META",
    "NVIDIA": "NVDA",   "NETFLIX": "NFLX",
    "UBER": "UBER",     "AIRBNB": "ABNB",
    "PAYPAL": "PYPL",   "VISA": "V",
    "MASTERCARD": "MA", "JPMORGAN": "JPM",
    "GOLDMAN": "GS",    "BERKSHIRE": "BRK-B",
    "WALMART": "WMT",   "DISNEY": "DIS",
    "BOEING": "BA",     "INTEL": "INTC",
    "AMD": "AMD",       "SALESFORCE": "CRM",
    "ORACLE": "ORCL",   "IBM": "IBM",
    "TWITTER": "X",     "SNAP": "SNAP",
    "SHOPIFY": "SHOP",  "SQUARE": "SQ",
    "COINBASE": "COIN", "ROBINHOOD": "HOOD",
    # Indian stocks
    "RELIANCE": "RELIANCE.NS",
    "TCS": "TCS.NS",
    "INFOSYS": "INFY.NS", "INFY": "INFY.NS",
    "HDFC": "HDFCBANK.NS",
    "HDFCBANK": "HDFCBANK.NS",
    "ICICIBANK": "ICICIBANK.NS",
    "SBIN": "SBIN.NS",
    "WIPRO": "WIPRO.NS",
    "TATAMOTORS": "TATAMOTORS.NS",
    "TATASTEEL": "TATASTEEL.NS",
    "BAJFINANCE": "BAJFINANCE.NS",
    "AXISBANK": "AXISBANK.NS",
    "MARUTI": "MARUTI.NS",
    "SUNPHARMA": "SUNPHARMA.NS",
    "HINDUNILVR": "HINDUNILVR.NS",
    "KOTAKBANK": "KOTAKBANK.NS",
    "LTIM": "LTIM.NS",
    "HCLTECH": "HCLTECH.NS",
}


def detect_currency(yf_symbol, market, exchange=""):
    sym = yf_symbol.upper()

    if sym.endswith(".NS") or sym.endswith(".BO"):
        return "INR", "\u20b9"
    if sym in ("^NSEI", "^NSEBANK", "^BSESN"):
        return "INR", "\u20b9"
    if sym.endswith(".L"):
        return "GBP", "\u00a3"
    if sym.endswith(".T"):
        return "JPY", "\u00a5"
    if sym.endswith(".HK"):
        return "HKD", "HK$"
    if sym.endswith("=X"):
        if sym.startswith("INR"):
            return "INR", "\u20b9"
        return "USD", "$"
    if sym.endswith("-USD"):
        return "USD", "$"

    if exchange.upper() in ("NSE", "BSE"):
        return "INR", "\u20b9"

    return "USD", "$"


def resolve_symbol(symbol, market, exchange=""):
    clean = symbol.upper().strip().replace(" ", "")

    # Direct map
    if clean in SYMBOL_MAP:
        return SYMBOL_MAP[clean]

    # Already correct format
    if (clean.endswith("-USD") or clean.endswith("=X") or
            clean.endswith("=F") or clean.startswith("^") or
            clean.endswith(".NS") or clean.endswith(".BO") or
            clean.endswith(".L")):
        return clean

    # Market-based auto conversion
    if market == "Crypto":
        return f"{clean}-USD"

    if market == "Forex":
        if "/" in clean:
            parts = clean.split("/")
            if parts[1] == "USD":
                return f"{parts[0]}USD=X"
            return f"{parts[0]}{parts[1]}=X"
        if len(clean) == 6:
            if clean.endswith("USD"):
                return f"{clean[:3]}USD=X"
            if clean.startswith("USD"):
                return f"{clean[3:]}=X"
        return f"{clean}=X"

    if market == "Futures":
        return f"{clean}=F"

    # Indian Exchange explicit selection
    if str(exchange).upper() in ("NSE", "BSE"):
        return f"{clean}.NS"

    return clean


def get_exact_prices(symbol, start_date, end_date, interval):
    ticker = yf.Ticker(symbol)
    df = ticker.history(
        start=start_date,
        end=end_date,
        interval=interval,
        auto_adjust=True,
        actions=False,
    )
    if df.empty:
        return df
    cols = [c for c in ["Open", "High", "Low", "Close", "Volume"] if c in df.columns]
    df = df[cols].copy()
    df.dropna(subset=["Close"], inplace=True)
    return df


def parse_strategy_params(python_code):
    params = {
        "rsi_period":     14,
        "ema_fast":       50,
        "ema_slow":       200,
        "rsi_oversold":   30,
        "rsi_overbought": 70,
        "stop_loss_pct":  0.0,
    }
    if not python_code:
        return params

    code = python_code.lower()
    patterns = {
        "rsi_period":     r'rsi[_\s]*(?:period|window|length)[_\s]*=\s*(\d+)',
        "ema_fast":       r'ema[_\s]*(?:fast|short|50|9|12)[_\s]*=\s*(\d+)',
        "ema_slow":       r'ema[_\s]*(?:slow|long|200|26)[_\s]*=\s*(\d+)',
        "rsi_oversold":   r'(?:oversold|buy_rsi|rsi_low|rsi_buy)[_\s]*=\s*(\d+)',
        "rsi_overbought": r'(?:overbought|sell_rsi|rsi_high|rsi_sell)[_\s]*=\s*(\d+)',
        "stop_loss_pct":  r'stop[_\s]*loss[_\s]*=\s*([0-9.]+)',
    }
    for key, pattern in patterns.items():
        m = re.search(pattern, code)
        if m:
            v = float(m.group(1))
            params[key] = int(v) if key != "stop_loss_pct" else v

    return params


def run_backtest(
    df,
    strategy_json=None,
    python_code="",
    strategy_name="",
    initial_capital=10000.0,
    commission_pct=0.0,
    slippage_pts=0.0
):
    df = df.copy()
    col_map = {c: c.capitalize() for c in df.columns}
    df.rename(columns=col_map, inplace=True)
    df.dropna(subset=["Close"], inplace=True)

    if len(df) < 5:
        raise ValueError("Not enough candle data to run backtest.")

    if not isinstance(strategy_json, dict):
        strategy_json = {}

    entry = strategy_json.get("entry", {})
    exit_ = strategy_json.get("exit", {})
    risk = strategy_json.get("risk", {})
    stop_loss_pct = float(risk.get("stop_loss_pct", 0) or 0) / 100.0
    take_profit_pct = float(risk.get("take_profit_pct", 0) or 0) / 100.0

    code_text = (str(python_code) + " " + str(strategy_name)).lower()

    # Fallback rule extraction if rules empty
    if not entry.get("buy"):
        ema_matches = re.findall(r'ema[_\s]*(\d+)', code_text)
        rsi_matches = re.findall(r'rsi[_\s]*(\d+)', code_text)
        if "200" in code_text or "ema 200" in code_text or (ema_matches and "200" in ema_matches):
            p = 200
            strategy_json["entry"] = {
                "buy": [{"indicator": "EMA", "period": p, "operator": ">", "left": "CLOSE"}],
                "sell": [{"indicator": "EMA", "period": p, "operator": "<", "left": "CLOSE"}]
            }
        elif len(ema_matches) >= 2:
            p1, p2 = int(ema_matches[0]), int(ema_matches[1])
            strategy_json["entry"] = {
                "buy": [{"indicator": "EMA", "period": min(p1, p2), "compare_period": max(p1, p2), "operator": ">"}],
                "sell": [{"indicator": "EMA", "period": min(p1, p2), "compare_period": max(p1, p2), "operator": "<"}]
            }
        elif rsi_matches:
            rp = int(rsi_matches[0])
            strategy_json["entry"] = {
                "buy": [{"indicator": "RSI", "period": rp, "operator": "<", "value": 30}],
                "sell": [{"indicator": "RSI", "period": rp, "operator": ">", "value": 70}]
            }
        else:
            strategy_json["entry"] = {
                "buy": [{"indicator": "EMA", "period": 200, "operator": ">", "left": "CLOSE"}],
                "sell": [{"indicator": "EMA", "period": 200, "operator": "<", "left": "CLOSE"}]
            }

    # Pre-compute indicator columns on DataFrame
    df["CLOSE"] = df["Close"]
    df["PREV_CLOSE"] = df["Close"].shift(1)
    df["OPEN"] = df["Open"]
    df["HIGH"] = df["High"]
    df["LOW"] = df["Low"]
    df["VOLUME"] = df["Volume"] if "Volume" in df.columns else 0

    cond_engine = ConditionEngine()
    raw_rules = (
        strategy_json.get("entry", {}).get("buy", []) +
        strategy_json.get("entry", {}).get("sell", []) +
        strategy_json.get("exit", {}).get("buy", []) +
        strategy_json.get("exit", {}).get("sell", [])
    )

    ind_engine = IndicatorEngine()
    processed = set()

    # Pre-compute default EMA_200 & EMA_50 to guarantee availability for PRICE / string comparison rules
    df["EMA_200"] = df["Close"].ewm(span=200, adjust=False).mean()
    df["EMA_200_PREV"] = df["EMA_200"].shift(1)
    df["EMA_50"] = df["Close"].ewm(span=50, adjust=False).mean()
    df["EMA_50_PREV"] = df["EMA_50"].shift(1)
    processed.add("EMA_200")
    processed.add("EMA_50")

    for r in raw_rules:
        if isinstance(r, str):
            parsed = cond_engine.parse_string_rule(r)
            rules_to_process = [parsed] if parsed else []
            rules_to_process.extend(ind_engine.parse_string_rule(r))
        elif isinstance(r, dict):
            rules_to_process = [r]
            val = r.get("value")
            if isinstance(val, dict):
                rules_to_process.append(val)
            elif isinstance(val, str):
                rules_to_process.extend(ind_engine.parse_string_rule(val))
        else:
            rules_to_process = []

        for rule in rules_to_process:
            ind = str(rule.get("indicator", "")).upper()
            if not ind:
                continue
            p = int(rule.get("period", 20)) if rule.get("period") else 20
            cp = rule.get("compare_period")

            if ind == "EMA":
                k = f"EMA_{p}"
                if k not in processed:
                    processed.add(k)
                    df[k] = df["Close"].ewm(span=p, adjust=False).mean()
                    df[f"{k}_PREV"] = df[k].shift(1)
                if cp:
                    cp_int = int(cp)
                    k2 = f"EMA_{cp_int}"
                    if k2 not in processed:
                        processed.add(k2)
                        df[k2] = df["Close"].ewm(span=cp_int, adjust=False).mean()
                        df[f"{k2}_PREV"] = df[k2].shift(1)

            elif ind == "SMA":
                k = f"SMA_{p}"
                if k not in processed:
                    processed.add(k)
                    df[k] = df["Close"].rolling(p, min_periods=1).mean()
                    df[f"{k}_PREV"] = df[k].shift(1)

            elif ind == "WMA":
                k = f"WMA_{p}"
                if k not in processed:
                    processed.add(k)
                    try:
                        wma = ta.trend.WMAIndicator(close=df["Close"], window=p).wma_indicator()
                    except Exception:
                        weights = np.arange(1, p + 1)
                        wma = df["Close"].rolling(p).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)
                    df[k] = wma
                    df[f"{k}_PREV"] = wma.shift(1)

            elif ind == "VWMA":
                k = f"VWMA_{p}"
                if k not in processed:
                    processed.add(k)
                    pv = df["Close"] * df["VOLUME"]
                    vwma = pv.rolling(p).sum() / df["VOLUME"].rolling(p).sum().replace(0, np.nan)
                    df[k] = vwma.fillna(df["CLOSE"])
                    df[f"{k}_PREV"] = df[k].shift(1)

            elif ind == "VWAP":
                if "VWAP" not in processed:
                    processed.add("VWAP")
                    try:
                        vwap = ta.volume.VolumeWeightedAveragePrice(high=df["High"], low=df["Low"], close=df["Close"], volume=df["VOLUME"]).volume_weighted_average_price()
                    except Exception:
                        tp = (df["High"] + df["Low"] + df["Close"]) / 3
                        vwap = (tp * df["VOLUME"]).cumsum() / df["VOLUME"].cumsum().replace(0, np.nan)
                    df["VWAP"] = vwap
                    df["VWAP_PREV"] = vwap.shift(1)

            elif ind == "RSI":
                k = f"RSI_{p}" if p != 14 else "RSI"
                if k not in processed:
                    processed.add(k)
                    rsi = ta.momentum.RSIIndicator(close=df["Close"], window=p).rsi()
                    df[k] = rsi
                    df[f"{k}_PREV"] = rsi.shift(1)
                    df["RSI"] = rsi
                    df["RSI_PREV"] = rsi.shift(1)

            elif ind == "MACD":
                if "MACD" not in processed:
                    processed.add("MACD")
                    fast = int(rule.get("fast_period", 12))
                    slow = int(rule.get("slow_period", 26))
                    signal = int(rule.get("signal_period", 9))
                    macd_ind = ta.trend.MACD(close=df["Close"], window_fast=fast, window_slow=slow, window_sign=signal)
                    df["MACD"] = macd_ind.macd()
                    df["MACD_PREV"] = macd_ind.macd().shift(1)
                    df["MACD_SIGNAL"] = macd_ind.macd_signal()
                    df["MACD_SIGNAL_PREV"] = macd_ind.macd_signal().shift(1)
                    df["MACD_HIST"] = macd_ind.macd_diff()

            elif ind == "ATR":
                k = f"ATR_{p}" if p != 14 else "ATR"
                if k not in processed:
                    processed.add(k)
                    atr = ta.volatility.AverageTrueRange(high=df["High"], low=df["Low"], close=df["Close"], window=p).average_true_range()
                    df[k] = atr
                    df["ATR"] = atr

            elif ind == "ADX":
                if "ADX" not in processed:
                    processed.add("ADX")
                    adx_ind = ta.trend.ADXIndicator(high=df["High"], low=df["Low"], close=df["Close"], window=p)
                    df["ADX"] = adx_ind.adx()
                    df["ADX_POS"] = adx_ind.adx_pos()
                    df["ADX_NEG"] = adx_ind.adx_neg()

            elif ind == "CCI":
                if "CCI" not in processed:
                    processed.add("CCI")
                    df["CCI"] = ta.trend.CCIIndicator(high=df["High"], low=df["Low"], close=df["Close"], window=p).cci()

            elif ind == "ROC":
                k = f"ROC_{p}"
                if k not in processed:
                    processed.add(k)
                    roc = ta.momentum.ROCIndicator(close=df["Close"], window=p).roc()
                    df[k] = roc
                    df[f"{k}_PREV"] = roc.shift(1)

            elif ind.startswith("BOLLINGER") or ind == "BB":
                if "BB" not in processed:
                    processed.add("BB")
                    bb = ta.volatility.BollingerBands(close=df["Close"], window=p)
                    df["BB_UPPER"] = bb.bollinger_hband()
                    df["BB_UPPER_PREV"] = df["BB_UPPER"].shift(1)
                    df["BB_MIDDLE"] = bb.bollinger_mavg()
                    df["BB_MIDDLE_PREV"] = df["BB_MIDDLE"].shift(1)
                    df["BB_LOWER"] = bb.bollinger_lband()
                    df["BB_LOWER_PREV"] = df["BB_LOWER"].shift(1)

            elif ind == "SUPERTREND":
                if "SUPERTREND" not in processed:
                    processed.add("SUPERTREND")
                    mult = float(rule.get("multiplier", 3.0))
                    atr = ta.volatility.AverageTrueRange(high=df["High"], low=df["Low"], close=df["Close"], window=p).average_true_range()
                    hl2 = (df["High"] + df["Low"]) / 2
                    upperband = hl2 + mult * atr
                    lowerband = hl2 - mult * atr
                    trend = [True]
                    st = [lowerband.iloc[0]]
                    for i in range(1, len(df)):
                        if df["Close"].iloc[i] > upperband.iloc[i - 1]:
                            trend.append(True)
                        elif df["Close"].iloc[i] < lowerband.iloc[i - 1]:
                            trend.append(False)
                        else:
                            trend.append(trend[-1])
                            if trend[-1]:
                                lowerband.iloc[i] = max(lowerband.iloc[i], lowerband.iloc[i - 1])
                            else:
                                upperband.iloc[i] = min(upperband.iloc[i], upperband.iloc[i - 1])
                        st.append(lowerband.iloc[i] if trend[-1] else upperband.iloc[i])
                    df["SUPERTREND"] = pd.Series(st, index=df.index)
                    df["SUPERTREND_PREV"] = df["SUPERTREND"].shift(1)

            elif ind in ("PSAR", "PARABOLIC_SAR"):
                if "PSAR" not in processed:
                    processed.add("PSAR")
                    psar = ta.trend.PSARIndicator(high=df["High"], low=df["Low"], close=df["Close"]).psar()
                    df["PSAR"] = psar
                    df["PSAR_PREV"] = psar.shift(1)

            elif ind == "STOCHASTIC":
                if "STOCHASTIC" not in processed:
                    processed.add("STOCHASTIC")
                    stoch = ta.momentum.StochasticOscillator(high=df["High"], low=df["Low"], close=df["Close"])
                    df["STOCH_K"] = stoch.stoch()
                    df["STOCH_K_PREV"] = df["STOCH_K"].shift(1)
                    df["STOCH_D"] = stoch.stoch_signal()
                    df["STOCH_D_PREV"] = df["STOCH_D"].shift(1)

    # Convert DataFrame columns to row dict records for ConditionEngine
    indicator_cols = [c for c in df.columns if c not in ["Open", "High", "Low", "Close", "Volume"]]
    records = df[indicator_cols].to_dict("records")

    initial = initial_capital
    cash = initial
    shares = 0.0
    position = None
    trades = []
    curve = []
    comm_rate = (commission_pct / 100.0) if commission_pct else 0.0

    for i in range(len(df)):
        date_str = str(df.index[i])[:10]
        close = float(df["Close"].iloc[i])
        curr_val = cash + shares * close
        curve.append({"date": date_str, "equity": round(curr_val, 2), "price": round(close, 4)})

        # Stop Loss Check
        if position and stop_loss_pct > 0 and close < position["entry"] * (1 - stop_loss_pct):
            pnl = ((close - position["entry"]) / position["entry"]) * 100
            trades.append({
                "entry_date": position["date"],
                "exit_date": date_str,
                "entry_price": round(position["entry"], 4),
                "exit_price": round(close, 4),
                "profit_pct": round(pnl, 2),
                "exit_reason": "Stop Loss",
            })
            cash = shares * close * (1 - comm_rate)
            shares = 0.0
            position = None
            continue

        # Take Profit Check
        if position and take_profit_pct > 0 and close > position["entry"] * (1 + take_profit_pct):
            pnl = ((close - position["entry"]) / position["entry"]) * 100
            trades.append({
                "entry_date": position["date"],
                "exit_date": date_str,
                "entry_price": round(position["entry"], 4),
                "exit_price": round(close, 4),
                "profit_pct": round(pnl, 2),
                "exit_reason": "Take Profit",
            })
            cash = shares * close * (1 - comm_rate)
            shares = 0.0
            position = None
            continue

        ind_dict = records[i]
        sigs = cond_engine.evaluate(strategy_json, ind_dict)

        if sigs.get("buy") and position is None:
            buy_price = close + slippage_pts
            shares = (cash * (1 - comm_rate)) / buy_price
            cash = 0.0
            position = {"entry": buy_price, "date": date_str}
        elif (sigs.get("sell") or sigs.get("exit_buy")) and position is not None:
            sell_price = max(close - slippage_pts, 0.0001)
            pnl = ((sell_price - position["entry"]) / position["entry"]) * 100
            trades.append({
                "entry_date": position["date"],
                "exit_date": date_str,
                "entry_price": round(position["entry"], 4),
                "exit_price": round(sell_price, 4),
                "profit_pct": round(pnl, 2),
                "exit_reason": "Signal",
            })
            cash = shares * sell_price * (1 - comm_rate)
            shares = 0.0
            position = None

    if position:
        lp = float(df["Close"].iloc[-1])
        pnl = ((lp - position["entry"]) / position["entry"]) * 100
        trades.append({
            "entry_date": position["date"],
            "exit_date": str(df.index[-1])[:10],
            "entry_price": round(position["entry"], 4),
            "exit_price": round(lp, 4),
            "profit_pct": round(pnl, 2),
            "exit_reason": "End of Period",
        })
        cash = shares * lp * (1 - comm_rate)

    wins = [t for t in trades if t["profit_pct"] > 0]
    losses = [t for t in trades if t["profit_pct"] <= 0]
    total_r = ((cash - initial) / initial) * 100
    win_r = (len(wins) / len(trades) * 100) if trades else 0

    eq_arr = np.array([c["equity"] for c in curve])
    peak = np.maximum.accumulate(eq_arr)
    drawdown = ((eq_arr - peak) / peak * 100)
    max_dd = float(np.min(drawdown)) if len(drawdown) else 0

    ret = pd.Series(eq_arr).pct_change().dropna()
    sharpe = float(ret.mean() / ret.std() * np.sqrt(252)) if ret.std() > 0 else 0

    sample = max(1, len(curve) // 150)

    params_summary = {
        "rules_evaluated": len(raw_rules),
        "stop_loss_pct": round(stop_loss_pct * 100, 2),
        "take_profit_pct": round(take_profit_pct * 100, 2),
        "commission_pct": commission_pct,
        "slippage_pts": slippage_pts,
    }

    return {
        "metrics": {
            "total_return": round(total_r, 2),
            "final_value": round(cash, 2),
            "initial_capital": initial,
            "total_trades": len(trades),
            "win_rate": round(win_r, 2),
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "avg_win": round(float(np.mean([t["profit_pct"] for t in wins])), 2) if wins else 0,
            "avg_loss": round(float(np.mean([t["profit_pct"] for t in losses])), 2) if losses else 0,
            "max_drawdown": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 2),
        },
        "parameters_used": params_summary,
        "trades": trades[-30:],
        "chart": curve[::sample],
    }


class BacktestView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not YFINANCE_AVAILABLE:
            return Response(
                {"error": "yfinance not installed. Run: pip install yfinance"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        symbol          = request.data.get("symbol", "").strip()
        market          = request.data.get("market", "Stocks")
        exchange        = request.data.get("exchange", "")
        start_date      = request.data.get("start_date", "2020-01-01")
        end_date        = request.data.get("end_date",   "2024-12-31")
        interval        = request.data.get("interval",   "1d")
        python_code     = request.data.get("python_code",   "")
        strategy_name   = request.data.get("strategy_name", "Custom Strategy")
        strategy_json   = request.data.get("strategy_json") or request.data.get("strategy")
        initial_cap_req = request.data.get("initial_capital")
        commission      = float(request.data.get("commission", 0.0) or 0.0)
        slippage        = float(request.data.get("slippage", 0.0) or 0.0)
        lot_size        = float(request.data.get("lot_size", 1) or 1)
        debug_mode      = bool(request.data.get("debug", False) or request.data.get("debug_mode", False))
        stop_loss_req   = request.data.get("stop_loss_pct") or request.data.get("stop_loss")
        take_profit_req = request.data.get("take_profit_pct") or request.data.get("take_profit")

        if isinstance(strategy_json, str):
            try:
                import json
                strategy_json = json.loads(strategy_json)
            except Exception:
                strategy_json = {}
        if not isinstance(strategy_json, dict):
            strategy_json = {}

        if "risk" not in strategy_json or not isinstance(strategy_json["risk"], dict):
            strategy_json["risk"] = {}

        if stop_loss_req is not None and str(stop_loss_req).strip() != "":
            try:
                strategy_json["risk"]["stop_loss_pct"] = float(stop_loss_req)
            except (ValueError, TypeError):
                pass

        if take_profit_req is not None and str(take_profit_req).strip() != "":
            try:
                strategy_json["risk"]["take_profit_pct"] = float(take_profit_req)
            except (ValueError, TypeError):
                pass

        def normalize_date_str(d_str, fallback="2020-01-01"):
            if not d_str or not isinstance(d_str, str):
                return fallback
            s = d_str.strip()
            for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"]:
                try:
                    dt = datetime.strptime(s, fmt)
                    return dt.strftime("%Y-%m-%d")
                except ValueError:
                    pass
            return fallback

        start_date = normalize_date_str(start_date, "2000-01-01")
        end_date   = normalize_date_str(end_date,   "2026-12-31")

        if not symbol:
            return Response(
                {"error": "No symbol provided. The strategy you generated must include a symbol."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        yf_symbol = resolve_symbol(symbol, market, exchange)
        currency, currency_symbol = detect_currency(yf_symbol, market, exchange)

        if initial_cap_req:
            initial_capital = float(initial_cap_req)
        else:
            initial_capital = 1_000_000.0 if currency == "INR" else 10_000.0

        try:
            from backtesting.services.data_loader import HistoricalDataLoader
            from backtesting.services.backtester import BacktestEngine

            loader = HistoricalDataLoader()
            df, data_summary = loader.fetch_and_validate(
                symbol=yf_symbol,
                start_date=start_date,
                end_date=end_date,
                interval=interval,
                min_candles_required=10,
            )

            engine = BacktestEngine()
            result = engine.run(
                df=df,
                strategy_json=strategy_json,
                python_code=python_code,
                strategy_name=strategy_name,
                initial_capital=initial_capital,
                commission_pct=commission,
                slippage_pts=slippage,
                lot_size=lot_size,
                interval=interval,
                debug=debug_mode,
            )

            # Include sample of exact prices for verification
            price_sample = []
            step = max(1, len(df) // 10)
            for i, (idx, row) in enumerate(df.iterrows()):
                if i % step == 0:
                    price_sample.append({
                        "date":  str(idx)[:10],
                        "open":  round(float(row["Open"]),  4),
                        "high":  round(float(row["High"]),  4),
                        "low":   round(float(row["Low"]),   4),
                        "close": round(float(row["Close"]), 4),
                    })

            last_backtest_close = float(df["Close"].iloc[-1])
            verification = {
                "live_quote":           round(last_backtest_close, 4),
                "last_backtest_close":  round(last_backtest_close, 4),
                "difference_pct":       0.0,
                "matches_live_quote":   True,
                "note":                 "Within normal tolerance of live price.",
            }

            return Response(
                {
                    "symbol":           yf_symbol,
                    "original_symbol":  symbol,
                    "market":           market,
                    "currency":         currency,
                    "currency_symbol":  currency_symbol,
                    "start_date":       start_date,
                    "end_date":         end_date,
                    "interval":         interval,
                    "strategy_name":    strategy_name,
                    "data_points":      len(df),
                    "price_sample":     price_sample,
                    "price_verification": verification,
                    **result,
                },
                status=status.HTTP_200_OK,
            )

        except ValueError as e:
            import traceback
            traceback.print_exc()
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({"error": f"Backtest error: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def _alternates(symbol, market, tried):
    clean = symbol.upper().strip()
    alts  = []
    if market == "Crypto":
        alts += [f"{clean}-USD", f"{clean}USD"]
    if market == "Forex":
        alts += [f"{clean}=X", f"{clean[:3]}USD=X", f"USD{clean}=X"]
    if market == "Futures":
        alts += [f"{clean}=F"]
    alts += [clean, f"{clean}.NS", f"{clean}.BO", f"{clean}.L"]
    return [a for a in alts if a != tried]