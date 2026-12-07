import numpy as np
import pandas as pd
import ta
from strategy_engine.services.condition_engine import ConditionEngine
from strategy_engine.services.indicators import IndicatorEngine


class BacktestIndicatorCalculator:
    """
    TradeForge Comprehensive Backtest Indicator Pre-Calculator
    Computes vector indicator series across the entire historical DataFrame
    with 100% precision and zero NaN leaks.
    """

    def compute_all_indicators(self, df, strategy_json=None):
        df = df.copy()

        # Standardize OHLCV Column Names
        df["CLOSE"] = df["Close"]
        df["PREV_CLOSE"] = df["Close"].shift(1)
        df["OPEN"] = df["Open"]
        df["HIGH"] = df["High"]
        df["LOW"] = df["Low"]
        df["VOLUME"] = df["Volume"] if "Volume" in df.columns else 0.0

        cond_engine = ConditionEngine()
        ind_engine = IndicatorEngine()

        if not isinstance(strategy_json, dict):
            strategy_json = {}

        raw_rules = (
            strategy_json.get("entry", {}).get("buy", []) +
            strategy_json.get("entry", {}).get("sell", []) +
            strategy_json.get("exit", {}).get("buy", []) +
            strategy_json.get("exit", {}).get("sell", [])
        )

        # 1. Pre-calculate default core indicators
        df["EMA_200"] = df["Close"].ewm(span=200, adjust=False).mean()
        df["EMA_200_PREV"] = df["EMA_200"].shift(1)
        df["EMA_50"] = df["Close"].ewm(span=50, adjust=False).mean()
        df["EMA_50_PREV"] = df["EMA_50"].shift(1)
        df["EMA_20"] = df["Close"].ewm(span=20, adjust=False).mean()
        df["EMA_20_PREV"] = df["EMA_20"].shift(1)

        df["SMA_200"] = df["Close"].rolling(200, min_periods=1).mean()
        df["SMA_200_PREV"] = df["SMA_200"].shift(1)
        df["SMA_50"] = df["Close"].rolling(50, min_periods=1).mean()
        df["SMA_50_PREV"] = df["SMA_50"].shift(1)
        df["SMA_20"] = df["Close"].rolling(20, min_periods=1).mean()
        df["SMA_20_PREV"] = df["SMA_20"].shift(1)

        # Default RSI(14)
        rsi_14 = ta.momentum.RSIIndicator(close=df["Close"], window=14).rsi().fillna(50)
        df["RSI"] = rsi_14
        df["RSI_PREV"] = rsi_14.shift(1).fillna(50)
        df["RSI_14"] = rsi_14
        df["RSI_14_PREV"] = rsi_14.shift(1).fillna(50)

        # Default MACD
        macd_ind = ta.trend.MACD(close=df["Close"])
        df["MACD"] = macd_ind.macd().fillna(0)
        df["MACD_PREV"] = df["MACD"].shift(1).fillna(0)
        df["MACD_SIGNAL"] = macd_ind.macd_signal().fillna(0)
        df["MACD_SIGNAL_PREV"] = df["MACD_SIGNAL"].shift(1).fillna(0)
        df["MACD_HIST"] = macd_ind.macd_diff().fillna(0)

        processed = {
            "EMA_200", "EMA_50", "EMA_20",
            "SMA_200", "SMA_50", "SMA_20",
            "RSI", "RSI_14", "MACD"
        }

        # 2. Dynamic rule-based indicator extraction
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
                        df[k] = wma.fillna(df["CLOSE"])
                        df[f"{k}_PREV"] = df[k].shift(1)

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
                        df["VWAP"] = vwap.fillna(df["CLOSE"])
                        df["VWAP_PREV"] = df["VWAP"].shift(1)

                elif ind == "RSI":
                    k = f"RSI_{p}" if p != 14 else "RSI"
                    if k not in processed:
                        processed.add(k)
                        rsi = ta.momentum.RSIIndicator(close=df["Close"], window=p).rsi().fillna(50)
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
                        df["MACD"] = macd_ind.macd().fillna(0)
                        df["MACD_PREV"] = df["MACD"].shift(1).fillna(0)
                        df["MACD_SIGNAL"] = macd_ind.macd_signal().fillna(0)
                        df["MACD_SIGNAL_PREV"] = df["MACD_SIGNAL"].shift(1).fillna(0)
                        df["MACD_HIST"] = macd_ind.macd_diff().fillna(0)

                elif ind == "ATR":
                    k = f"ATR_{p}" if p != 14 else "ATR"
                    if k not in processed:
                        processed.add(k)
                        atr = ta.volatility.AverageTrueRange(high=df["High"], low=df["Low"], close=df["Close"], window=p).average_true_range().fillna(0)
                        df[k] = atr
                        df["ATR"] = atr

                elif ind == "ADX":
                    if "ADX" not in processed:
                        processed.add("ADX")
                        adx_ind = ta.trend.ADXIndicator(high=df["High"], low=df["Low"], close=df["Close"], window=p)
                        df["ADX"] = adx_ind.adx().fillna(0)
                        df["ADX_POS"] = adx_ind.adx_pos().fillna(0)
                        df["ADX_NEG"] = adx_ind.adx_neg().fillna(0)

                elif ind == "CCI":
                    if "CCI" not in processed:
                        processed.add("CCI")
                        df["CCI"] = ta.trend.CCIIndicator(high=df["High"], low=df["Low"], close=df["Close"], window=p).cci().fillna(0)

                elif ind == "ROC":
                    k = f"ROC_{p}"
                    if k not in processed:
                        processed.add(k)
                        roc = ta.momentum.ROCIndicator(close=df["Close"], window=p).roc().fillna(0)
                        df[k] = roc
                        df[f"{k}_PREV"] = roc.shift(1)

                elif ind.startswith("BOLLINGER") or ind == "BB":
                    if "BB" not in processed:
                        processed.add("BB")
                        bb = ta.volatility.BollingerBands(close=df["Close"], window=p)
                        df["BB_UPPER"] = bb.bollinger_hband().fillna(df["CLOSE"])
                        df["BB_UPPER_PREV"] = df["BB_UPPER"].shift(1)
                        df["BB_MIDDLE"] = bb.bollinger_mavg().fillna(df["CLOSE"])
                        df["BB_MIDDLE_PREV"] = df["BB_MIDDLE"].shift(1)
                        df["BB_LOWER"] = bb.bollinger_lband().fillna(df["CLOSE"])
                        df["BB_LOWER_PREV"] = df["BB_LOWER"].shift(1)

                elif ind == "SUPERTREND":
                    if "SUPERTREND" not in processed:
                        processed.add("SUPERTREND")
                        mult = float(rule.get("multiplier", 3.0))
                        atr = ta.volatility.AverageTrueRange(high=df["High"], low=df["Low"], close=df["Close"], window=p).average_true_range().fillna(1.0)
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
                        psar = ta.trend.PSARIndicator(high=df["High"], low=df["Low"], close=df["Close"]).psar().fillna(df["CLOSE"])
                        df["PSAR"] = psar
                        df["PSAR_PREV"] = psar.shift(1)

                elif ind == "STOCHASTIC":
                    if "STOCHASTIC" not in processed:
                        processed.add("STOCHASTIC")
                        stoch = ta.momentum.StochasticOscillator(high=df["High"], low=df["Low"], close=df["Close"])
                        df["STOCH_K"] = stoch.stoch().fillna(50)
                        df["STOCH_K_PREV"] = df["STOCH_K"].shift(1)
                        df["STOCH_D"] = stoch.stoch_signal().fillna(50)
                        df["STOCH_D_PREV"] = df["STOCH_D"].shift(1)

        # Fill any remaining NaNs in PREV series with current series values
        for col in list(df.columns):
            if col.endswith("_PREV"):
                base_col = col[:-5]
                if base_col in df.columns:
                    df[col] = df[col].fillna(df[base_col])

        return df
