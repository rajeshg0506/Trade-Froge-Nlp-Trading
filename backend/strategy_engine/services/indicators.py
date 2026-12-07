import re
import pandas as pd
import numpy as np
import ta


class IndicatorEngine:

    def calculate(self, candles, strategy):
        values = {}

        if candles is None or candles.empty:
            return values

        entry = strategy.get("entry", {})
        exit_ = strategy.get("exit", {})

        raw_rules = (
            entry.get("buy", []) +
            entry.get("sell", []) +
            exit_.get("buy", []) +
            exit_.get("sell", [])
        )

        rules = []
        for r in raw_rules:
            if isinstance(r, str):
                parsed = self.parse_string_rule(r)
                rules.extend(parsed)
            elif isinstance(r, dict):
                rules.append(r)
                # Check nested indicators inside value
                val = r.get("value")
                if isinstance(val, dict):
                    rules.append(val)

        # Baseline Close values
        close_series = candles["close"]
        high_series = candles.get("high", close_series)
        low_series = candles.get("low", close_series)
        open_series = candles.get("open", close_series)
        volume_series = candles.get("volume", pd.Series(0, index=candles.index))

        values["CLOSE"] = float(close_series.iloc[-1])
        values["PREV_CLOSE"] = float(close_series.iloc[-2]) if len(close_series) > 1 else float(close_series.iloc[-1])
        values["HIGH"] = float(high_series.iloc[-1])
        values["LOW"] = float(low_series.iloc[-1])
        values["OPEN"] = float(open_series.iloc[-1])
        values["VOLUME"] = float(volume_series.iloc[-1])

        processed = set()

        for rule in rules:
            indicator = str(rule.get("indicator", "")).upper()
            if not indicator:
                continue

            # ---------------- EMA ----------------
            if indicator == "EMA":
                period = int(rule.get("period", 20))
                key = f"EMA_{period}"
                if key not in processed:
                    processed.add(key)
                    ema = close_series.ewm(span=period, min_periods=1, adjust=False).mean()
                    values[key] = float(ema.iloc[-1])
                    values[f"{key}_PREV"] = float(ema.iloc[-2]) if len(ema) > 1 else float(ema.iloc[-1])

            # ---------------- SMA ----------------
            elif indicator == "SMA":
                period = int(rule.get("period", 20))
                key = f"SMA_{period}"
                if key not in processed:
                    processed.add(key)
                    sma = close_series.rolling(period, min_periods=1).mean()
                    values[key] = float(sma.iloc[-1])
                    values[f"{key}_PREV"] = float(sma.iloc[-2]) if len(sma) > 1 else float(sma.iloc[-1])


            # ---------------- WMA ----------------
            elif indicator == "WMA":
                period = int(rule.get("period", 20))
                key = f"WMA_{period}"
                if key not in processed:
                    processed.add(key)
                    try:
                        wma = ta.trend.WMAIndicator(close=close_series, window=period).wma_indicator()
                        values[key] = float(wma.iloc[-1])
                        values[f"{key}_PREV"] = float(wma.iloc[-2]) if len(wma) > 1 else float(wma.iloc[-1])
                    except Exception:
                        weights = np.arange(1, period + 1)
                        wma = close_series.rolling(period).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)
                        values[key] = float(wma.iloc[-1])
                        values[f"{key}_PREV"] = float(wma.iloc[-2]) if len(wma) > 1 else float(wma.iloc[-1])

            # ---------------- VWMA ----------------
            elif indicator == "VWMA":
                period = int(rule.get("period", 20))
                key = f"VWMA_{period}"
                if key not in processed:
                    processed.add(key)
                    pv = close_series * volume_series
                    vwma = pv.rolling(period).sum() / volume_series.rolling(period).sum().replace(0, np.nan)
                    values[key] = float(vwma.iloc[-1]) if not np.isnan(vwma.iloc[-1]) else values["CLOSE"]
                    values[f"{key}_PREV"] = float(vwma.iloc[-2]) if len(vwma) > 1 and not np.isnan(vwma.iloc[-2]) else values["PREV_CLOSE"]

            # ---------------- VWAP ----------------
            elif indicator == "VWAP":
                if "VWAP" not in processed:
                    processed.add("VWAP")
                    try:
                        vwap = ta.volume.VolumeWeightedAveragePrice(
                            high=high_series, low=low_series, close=close_series, volume=volume_series
                        ).volume_weighted_average_price()
                        values["VWAP"] = float(vwap.iloc[-1])
                        values["VWAP_PREV"] = float(vwap.iloc[-2]) if len(vwap) > 1 else float(vwap.iloc[-1])
                    except Exception:
                        tp = (high_series + low_series + close_series) / 3
                        vwap = (tp * volume_series).cumsum() / volume_series.cumsum().replace(0, np.nan)
                        values["VWAP"] = float(vwap.iloc[-1])
                        values["VWAP_PREV"] = float(vwap.iloc[-2]) if len(vwap) > 1 else float(vwap.iloc[-1])

            # ---------------- RSI ----------------
            elif indicator == "RSI":
                period = int(rule.get("period", 14))
                key = f"RSI_{period}" if period != 14 else "RSI"
                if key not in processed:
                    processed.add(key)
                    rsi = ta.momentum.RSIIndicator(close=close_series, window=period).rsi()
                    values[key] = float(rsi.iloc[-1])
                    values[f"{key}_PREV"] = float(rsi.iloc[-2]) if len(rsi) > 1 else float(rsi.iloc[-1])
                    values["RSI"] = values[key]
                    values["RSI_PREV"] = values[f"{key}_PREV"]

            # ---------------- MACD ----------------
            elif indicator == "MACD":
                if "MACD" not in processed:
                    processed.add("MACD")
                    fast = int(rule.get("fast_period", 12))
                    slow = int(rule.get("slow_period", 26))
                    signal = int(rule.get("signal_period", 9))
                    macd_ind = ta.trend.MACD(close=close_series, window_fast=fast, window_slow=slow, window_sign=signal)
                    values["MACD"] = float(macd_ind.macd().iloc[-1])
                    values["MACD_PREV"] = float(macd_ind.macd().iloc[-2]) if len(macd_ind.macd()) > 1 else float(macd_ind.macd().iloc[-1])
                    values["MACD_SIGNAL"] = float(macd_ind.macd_signal().iloc[-1])
                    values["MACD_SIGNAL_PREV"] = float(macd_ind.macd_signal().iloc[-2]) if len(macd_ind.macd_signal()) > 1 else float(macd_ind.macd_signal().iloc[-1])
                    values["MACD_HIST"] = float(macd_ind.macd_diff().iloc[-1])

            # ---------------- ATR ----------------
            elif indicator == "ATR":
                period = int(rule.get("period", 14))
                key = f"ATR_{period}" if period != 14 else "ATR"
                if key not in processed:
                    processed.add(key)
                    atr = ta.volatility.AverageTrueRange(high=high_series, low=low_series, close=close_series, window=period).average_true_range()
                    values[key] = float(atr.iloc[-1])
                    values["ATR"] = values[key]

            # ---------------- ADX ----------------
            elif indicator == "ADX":
                period = int(rule.get("period", 14))
                if "ADX" not in processed:
                    processed.add("ADX")
                    adx_ind = ta.trend.ADXIndicator(high=high_series, low=low_series, close=close_series, window=period)
                    values["ADX"] = float(adx_ind.adx().iloc[-1])
                    values["ADX_POS"] = float(adx_ind.adx_pos().iloc[-1])
                    values["ADX_NEG"] = float(adx_ind.adx_neg().iloc[-1])

            # ---------------- CCI ----------------
            elif indicator == "CCI":
                period = int(rule.get("period", 20))
                if "CCI" not in processed:
                    processed.add("CCI")
                    cci = ta.trend.CCIIndicator(high=high_series, low=low_series, close=close_series, window=period).cci()
                    values["CCI"] = float(cci.iloc[-1])

            # ---------------- MOMENTUM ----------------
            elif indicator == "MOMENTUM":
                period = int(rule.get("period", 10))
                key = f"MOMENTUM_{period}"
                if key not in processed:
                    processed.add(key)
                    mom = close_series.diff(period)
                    values[key] = float(mom.iloc[-1])
                    values["MOMENTUM"] = values[key]

            # ---------------- ROC ----------------
            elif indicator == "ROC":
                period = int(rule.get("period", 12))
                key = f"ROC_{period}"
                if key not in processed:
                    processed.add(key)
                    roc = ta.momentum.ROCIndicator(close=close_series, window=period).roc()
                    values[key] = float(roc.iloc[-1])
                    values[f"{key}_PREV"] = float(roc.iloc[-2]) if len(roc) > 1 else float(roc.iloc[-1])

            # ---------------- BOLLINGER BANDS ----------------
            elif indicator.startswith("BOLLINGER") or indicator == "BB":
                period = int(rule.get("period", 20))
                dev = float(rule.get("deviation", 2.0))
                if "BB" not in processed:
                    processed.add("BB")
                    bb = ta.volatility.BollingerBands(close=close_series, window=period, window_dev=dev)
                    values["BB_UPPER"] = float(bb.bollinger_hband().iloc[-1])
                    values["BB_UPPER_PREV"] = float(bb.bollinger_hband().iloc[-2])
                    values["BB_MIDDLE"] = float(bb.bollinger_mavg().iloc[-1])
                    values["BB_MIDDLE_PREV"] = float(bb.bollinger_mavg().iloc[-2])
                    values["BB_LOWER"] = float(bb.bollinger_lband().iloc[-1])
                    values["BB_LOWER_PREV"] = float(bb.bollinger_lband().iloc[-2])

            # ---------------- DONCHIAN CHANNELS ----------------
            elif indicator == "DONCHIAN":
                period = int(rule.get("period", 20))
                if "DONCHIAN" not in processed:
                    processed.add("DONCHIAN")
                    donchian = ta.volatility.DonchianChannel(high=high_series, low=low_series, close=close_series, window=period)
                    values["DONCHIAN_HIGH"] = float(donchian.donchian_channel_hband().iloc[-1])
                    values["DONCHIAN_LOW"] = float(donchian.donchian_channel_lband().iloc[-1])
                    values["DONCHIAN_MID"] = float(donchian.donchian_channel_mband().iloc[-1])

            # ---------------- KELTNER CHANNELS ----------------
            elif indicator == "KELTNER":
                period = int(rule.get("period", 20))
                if "KELTNER" not in processed:
                    processed.add("KELTNER")
                    keltner = ta.volatility.KeltnerChannel(high=high_series, low=low_series, close=close_series, window=period)
                    values["KELTNER_HIGH"] = float(keltner.keltner_channel_hband().iloc[-1])
                    values["KELTNER_LOW"] = float(keltner.keltner_channel_lband().iloc[-1])
                    values["KELTNER_MID"] = float(keltner.keltner_channel_mband().iloc[-1])

            # ---------------- SUPERTREND ----------------
            elif indicator == "SUPERTREND":
                period = int(rule.get("period", 10))
                multiplier = float(rule.get("multiplier", 3.0))
                key = f"SUPERTREND_{period}_{multiplier}"
                if key not in processed:
                    processed.add(key)
                    atr = ta.volatility.AverageTrueRange(high=high_series, low=low_series, close=close_series, window=period).average_true_range()
                    hl2 = (high_series + low_series) / 2
                    upperband = hl2 + multiplier * atr
                    lowerband = hl2 - multiplier * atr
                    trend = [True]
                    supertrend = [lowerband.iloc[0]]

                    for i in range(1, len(candles)):
                        if close_series.iloc[i] > upperband.iloc[i - 1]:
                            trend.append(True)
                        elif close_series.iloc[i] < lowerband.iloc[i - 1]:
                            trend.append(False)
                        else:
                            trend.append(trend[-1])
                            if trend[-1]:
                                lowerband.iloc[i] = max(lowerband.iloc[i], lowerband.iloc[i - 1])
                            else:
                                upperband.iloc[i] = min(upperband.iloc[i], upperband.iloc[i - 1])

                        if trend[-1]:
                            supertrend.append(lowerband.iloc[i])
                        else:
                            supertrend.append(upperband.iloc[i])

                    values["SUPERTREND"] = float(supertrend[-1])
                    values["SUPERTREND_PREV"] = float(supertrend[-2]) if len(supertrend) > 1 else float(supertrend[-1])
                    values["SUPERTREND_DIRECTION"] = trend[-1]

            # ---------------- ICHIMOKU ----------------
            elif indicator == "ICHIMOKU":
                if "ICHIMOKU" not in processed:
                    processed.add("ICHIMOKU")
                    ichimoku = ta.trend.IchimokuIndicator(high=high_series, low=low_series, window1=9, window2=26, window3=52)
                    values["ICHIMOKU_CONVERSION"] = float(ichimoku.ichimoku_conversion_line().iloc[-1])
                    values["ICHIMOKU_BASE"] = float(ichimoku.ichimoku_base_line().iloc[-1])
                    values["ICHIMOKU_SPAN_A"] = float(ichimoku.ichimoku_a().iloc[-1])
                    values["ICHIMOKU_SPAN_B"] = float(ichimoku.ichimoku_b().iloc[-1])

            # ---------------- PARABOLIC SAR ----------------
            elif indicator in ("PSAR", "PARABOLIC_SAR"):
                if "PSAR" not in processed:
                    processed.add("PSAR")
                    psar = ta.trend.PSARIndicator(high=high_series, low=low_series, close=close_series)
                    values["PSAR"] = float(psar.psar().iloc[-1])
                    values["PSAR_PREV"] = float(psar.psar().iloc[-2]) if len(psar.psar()) > 1 else float(psar.psar().iloc[-1])

            # ---------------- STOCHASTIC ----------------
            elif indicator == "STOCHASTIC":
                if "STOCHASTIC" not in processed:
                    processed.add("STOCHASTIC")
                    stoch = ta.momentum.StochasticOscillator(high=high_series, low=low_series, close=close_series)
                    values["STOCH_K"] = float(stoch.stoch().iloc[-1])
                    values["STOCH_K_PREV"] = float(stoch.stoch().iloc[-2]) if len(stoch.stoch()) > 1 else float(stoch.stoch().iloc[-1])
                    values["STOCH_D"] = float(stoch.stoch_signal().iloc[-1])
                    values["STOCH_D_PREV"] = float(stoch.stoch_signal().iloc[-2]) if len(stoch.stoch_signal()) > 1 else float(stoch.stoch_signal().iloc[-1])

            # ---------------- WILLIAMS %R ----------------
            elif indicator in ("WILLIAMS", "WILLIAMS_R"):
                if "WILLIAMS" not in processed:
                    processed.add("WILLIAMS")
                    wr = ta.momentum.WilliamsRIndicator(high=high_series, low=low_series, close=close_series)
                    values["WILLIAMS"] = float(wr.williams_r().iloc[-1])

            # ---------------- MFI ----------------
            elif indicator == "MFI":
                if "MFI" not in processed:
                    processed.add("MFI")
                    mfi = ta.volume.MFIIndicator(high=high_series, low=low_series, close=close_series, volume=volume_series)
                    values["MFI"] = float(mfi.money_flow_index().iloc[-1])

            # ---------------- OBV ----------------
            elif indicator == "OBV":
                if "OBV" not in processed:
                    processed.add("OBV")
                    obv = ta.volume.OnBalanceVolumeIndicator(close=close_series, volume=volume_series)
                    values["OBV"] = float(obv.on_balance_volume().iloc[-1])

            # ---------------- CMF ----------------
            elif indicator == "CMF":
                period = int(rule.get("period", 20))
                key = f"CMF_{period}"
                if key not in processed:
                    processed.add(key)
                    cmf = ta.volume.ChaikinMoneyFlowIndicator(high=high_series, low=low_series, close=close_series, volume=volume_series, window=period)
                    values[key] = float(cmf.chaikin_money_flow().iloc[-1])
                    values[f"{key}_PREV"] = float(cmf.chaikin_money_flow().iloc[-2]) if len(cmf.chaikin_money_flow()) > 1 else float(cmf.chaikin_money_flow().iloc[-1])

            # ---------------- AROON ----------------
            elif indicator == "AROON":
                period = int(rule.get("period", 25))
                key = f"AROON_{period}"
                if key not in processed:
                    processed.add(key)
                    aroon = ta.trend.AroonIndicator(high=high_series, low=low_series, window=period)
                    values[f"{key}_UP"] = float(aroon.aroon_up().iloc[-1])
                    values[f"{key}_DOWN"] = float(aroon.aroon_down().iloc[-1])
                    values[f"{key}_UP_PREV"] = float(aroon.aroon_up().iloc[-2]) if len(aroon.aroon_up()) > 1 else float(aroon.aroon_up().iloc[-1])
                    values[f"{key}_DOWN_PREV"] = float(aroon.aroon_down().iloc[-2]) if len(aroon.aroon_down()) > 1 else float(aroon.aroon_down().iloc[-1])

            # ---------------- PIVOT POINTS ----------------
            elif indicator in ("PIVOT", "PIVOT_POINTS"):
                if "PIVOT" not in processed:
                    processed.add("PIVOT")
                    h = values["HIGH"]
                    l = values["LOW"]
                    c = values["CLOSE"]
                    pivot = (h + l + c) / 3
                    values["PIVOT"] = pivot
                    values["PIVOT_R1"] = 2 * pivot - l
                    values["PIVOT_S1"] = 2 * pivot - h
                    values["PIVOT_R2"] = pivot + (h - l)
                    values["PIVOT_S2"] = pivot - (h - l)

            # ---------------- FIBONACCI ----------------
            elif indicator == "FIBONACCI":
                if "FIBONACCI" not in processed:
                    processed.add("FIBONACCI")
                    high_val = high_series.max()
                    low_val = low_series.min()
                    diff = high_val - low_val
                    values["FIB_236"] = float(high_val - 0.236 * diff)
                    values["FIB_382"] = float(high_val - 0.382 * diff)
                    values["FIB_500"] = float(high_val - 0.500 * diff)
                    values["FIB_618"] = float(high_val - 0.618 * diff)
                    values["FIB_786"] = float(high_val - 0.786 * diff)

        return values

    def parse_string_rule(self, text):
        """
        Parses text rules like "EMA(200) > EMA(50)" or "RSI(14) < 30" into rule dicts.
        """
        text = text.upper().strip()
        matches = re.findall(r"([A-Z_]+)\s*\(\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d+(?:\.\d+)?))?\s*\)", text)
        rules = []
        for name, p1, p2 in matches:
            rule = {"indicator": name}
            if p1:
                p1_val = float(p1)
                rule["period"] = int(p1_val) if p1_val.is_integer() else p1_val
            if p2:
                rule["multiplier"] = float(p2)
            rules.append(rule)

        # Fallback for plain indicator names without parentheses
        known_plain = ["MACD", "VWAP", "ADX", "ATR", "CCI", "PSAR", "STOCHASTIC", "WILLIAMS", "MFI", "OBV", "ICHIMOKU", "PIVOT", "FIBONACCI"]
        for k in known_plain:
            if k in text and not any(r["indicator"] == k for r in rules):
                rules.append({"indicator": k})

        return rules
