import re


class ConditionEngine:
    """
    TradeForge Universal Condition Engine
    Supports dynamic indicator evaluations for arbitrary periods.
    """

    def evaluate(self, strategy, indicators, verbose=False):
        entry = strategy.get("entry", {})
        exit_ = strategy.get("exit", {})

        signals = {
            "buy": self.evaluate_side(entry.get("buy", []), indicators, verbose=verbose),
            "sell": self.evaluate_side(entry.get("sell", []), indicators, verbose=verbose),
            "exit_buy": self.evaluate_side(exit_.get("buy", []), indicators, verbose=verbose),
            "exit_sell": self.evaluate_side(exit_.get("sell", []), indicators, verbose=verbose),
        }

        if verbose:
            print("\n" + "=" * 60)
            print("CONDITION ENGINE RESULT")
            print(signals)
            print("=" * 60 + "\n")

        return signals

    # ======================================================
    # EVALUATE ONE SIDE
    # ======================================================

    def evaluate_side(self, rules, indicators, verbose=False):
        if not rules:
            return False

        result = None

        for rule in rules:
            if isinstance(rule, str):
                rule_dict = self.parse_string_rule(rule)
                if not rule_dict:
                    continue
                rule = rule_dict

            if verbose:
                print("EVALUATING:", rule)
            current = self.evaluate_rule(rule, indicators)
            logical = str(rule.get("logical", "AND")).upper()

            if result is None:
                result = current
            elif logical == "AND":
                result = result and current
            elif logical == "OR":
                result = result or current

        return bool(result)

    # ======================================================
    # PARSE STRING RULES
    # ======================================================

    def parse_string_rule(self, text):
        text = text.upper().strip()
        operator = None
        for op in [">=", "<=", ">", "<", "==", "!="]:
            if op in text:
                operator = op
                break

        # EMA(period)
        if "EMA(" in text:
            m = re.search(r"EMA\((\d+)\)", text)
            if m:
                period = int(m.group(1))
                return {"indicator": "EMA", "period": period, "left": "CLOSE", "operator": operator}

        # SMA(period)
        if "SMA(" in text:
            m = re.search(r"SMA\((\d+)\)", text)
            if m:
                period = int(m.group(1))
                return {"indicator": "SMA", "period": period, "left": "CLOSE", "operator": operator}

        # WMA(period)
        if "WMA(" in text:
            m = re.search(r"WMA\((\d+)\)", text)
            if m:
                period = int(m.group(1))
                return {"indicator": "WMA", "period": period, "left": "CLOSE", "operator": operator}

        # VWMA(period)
        if "VWMA(" in text:
            m = re.search(r"VWMA\((\d+)\)", text)
            if m:
                period = int(m.group(1))
                return {"indicator": "VWMA", "period": period, "left": "CLOSE", "operator": operator}

        # RSI(period)
        if "RSI(" in text:
            m = re.search(r"RSI\((\d+)\)", text)
            if m:
                period = int(m.group(1))
                val_match = re.search(r"(>=|<=|>|<|==|!=)\s*(\d+(?:\.\d+)?)", text)
                val = float(val_match.group(2)) if val_match else 50
                return {"indicator": "RSI", "period": period, "operator": operator, "value": val}

        # SUPERTREND
        if "SUPERTREND" in text:
            return {"indicator": "SUPERTREND", "operator": operator, "left": "CLOSE"}

        # MACD
        if "MACD" in text:
            return {"indicator": "MACD", "operator": operator or ">"}

        # ADX
        if "ADX" in text:
            val_match = re.search(r"(>=|<=|>|<|==|!=)\s*(\d+(?:\.\d+)?)", text)
            val = float(val_match.group(2)) if val_match else 25
            return {"indicator": "ADX", "operator": operator or ">", "value": val}

        # ATR
        if "ATR" in text:
            val_match = re.search(r"(>=|<=|>|<|==|!=)\s*(\d+(?:\.\d+)?)", text)
            val = float(val_match.group(2)) if val_match else 0
            return {"indicator": "ATR", "operator": operator or ">", "value": val}

        return None

    # ======================================================
    # SINGLE RULE EVALUATION
    # ======================================================

    def evaluate_rule(self, rule, indicators):
        indicator = str(rule.get("indicator", "")).upper()
        operator = str(rule.get("operator", "")).upper()

        if indicator in ("PRICE", "CLOSE"):
            value = rule.get("value")
            if isinstance(value, dict):
                indicator_name = str(value.get("indicator", "")).upper()
                period = value.get("period", 200)
            elif isinstance(value, str):
                val_str = str(value).upper().strip()
                m = re.search(r"(EMA|SMA|WMA|VWMA|RSI)[_\(\s]*(\d+)", val_str)
                if m:
                    indicator_name = m.group(1)
                    period = int(m.group(2))
                else:
                    indicator_name = "EMA"
                    period = 200
            else:
                indicator_name = "EMA"
                period = 200

            rule_copy = dict(rule)
            rule_copy["indicator"] = indicator_name
            rule_copy["period"] = period
            rule_copy["left"] = "CLOSE"

            if indicator_name == "EMA":
                return self.evaluate_ema(rule_copy, operator, indicators)
            if indicator_name == "SMA":
                return self.evaluate_sma(rule_copy, operator, indicators)
            if indicator_name == "WMA":
                return self.evaluate_wma(rule_copy, operator, indicators)
            if indicator_name == "VWMA":
                return self.evaluate_vwma(rule_copy, operator, indicators)
            if indicator_name == "RSI":
                return self.evaluate_rsi(rule_copy, operator, indicators)

        if indicator == "EMA":
            return self.evaluate_ema(rule, operator, indicators)

        if indicator == "SMA":
            return self.evaluate_sma(rule, operator, indicators)

        if indicator == "WMA":
            return self.evaluate_wma(rule, operator, indicators)

        if indicator == "VWMA":
            return self.evaluate_vwma(rule, operator, indicators)

        if indicator == "RSI":
            return self.evaluate_rsi(rule, operator, indicators)

        if indicator == "MACD":
            return self.evaluate_macd(rule, operator, indicators)

        if indicator == "ADX":
            return self.evaluate_adx(rule, operator, indicators)

        if indicator == "ATR":
            return self.evaluate_atr(rule, operator, indicators)

        if indicator == "SUPERTREND":
            return self.evaluate_supertrend(rule, operator, indicators)

        if indicator.startswith("BOLLINGER") or indicator.startswith("BB"):
            return self.evaluate_bollinger(rule, operator, indicators)

        if indicator in ("PSAR", "PARABOLIC_SAR"):
            return self.evaluate_psar(rule, operator, indicators)

        if indicator == "STOCHASTIC":
            return self.evaluate_stochastic(rule, operator, indicators)

        if indicator == "VWAP":
            return self.evaluate_vwap(rule, operator, indicators)

        if indicator == "CCI":
            return self.evaluate_cci(rule, operator, indicators)

        if indicator == "ROC":
            return self.evaluate_roc(rule, operator, indicators)

        if indicator == "MFI":
            return self.evaluate_mfi(rule, operator, indicators)

        if indicator == "OBV":
            return self.evaluate_obv(rule, operator, indicators)

        if indicator in ("WILLIAMS", "WILLIAMS_R"):
            return self.evaluate_williams(rule, operator, indicators)

        if indicator == "CMF":
            return self.evaluate_cmf(rule, operator, indicators)

        if indicator == "AROON":
            return self.evaluate_aroon(rule, operator, indicators)

        return False

    # ---------------- DYNAMIC INDICATOR EVALUATIONS ----------------

    def evaluate_ema(self, rule, operator, indicators):
        period = rule.get("period", 20)
        ema = indicators.get(f"EMA_{period}")
        prev_ema = indicators.get(f"EMA_{period}_PREV")
        close = indicators.get("CLOSE")
        prev_close = indicators.get("PREV_CLOSE")

        if None in (ema, close):
            return False

        compare_period = rule.get("compare_period")
        value = rule.get("value")

        if compare_period:
            ema2 = indicators.get(f"EMA_{compare_period}")
            prev_ema2 = indicators.get(f"EMA_{compare_period}_PREV")
            if None in (ema, ema2):
                return False
            if operator in ("CROSS_ABOVE", "PRICE_CROSS_ABOVE"):
                return prev_ema <= prev_ema2 and ema > ema2 if None not in (prev_ema, prev_ema2) else False
            if operator in ("CROSS_BELOW", "PRICE_CROSS_BELOW"):
                return prev_ema >= prev_ema2 and ema < ema2 if None not in (prev_ema, prev_ema2) else False
            return self.compare(ema, operator, ema2)

        if value is not None and isinstance(value, (int, float)):
            return self.compare(ema, operator, value)

        if operator in ("CROSS_ABOVE", "PRICE_CROSS_ABOVE"):
            return prev_close <= prev_ema and close > ema if None not in (prev_close, prev_ema) else False
        if operator in ("CROSS_BELOW", "PRICE_CROSS_BELOW"):
            return prev_close >= prev_ema and close < ema if None not in (prev_close, prev_ema) else False

        return self.compare(close, operator, ema)

    def evaluate_sma(self, rule, operator, indicators):
        period = rule.get("period", 20)
        sma = indicators.get(f"SMA_{period}")
        prev_sma = indicators.get(f"SMA_{period}_PREV")
        close = indicators.get("CLOSE")
        prev_close = indicators.get("PREV_CLOSE")

        if None in (sma, close):
            return False

        compare_period = rule.get("compare_period")
        value = rule.get("value")

        if compare_period:
            sma2 = indicators.get(f"SMA_{compare_period}")
            prev_sma2 = indicators.get(f"SMA_{compare_period}_PREV")
            if None in (sma, sma2):
                return False
            if operator in ("CROSS_ABOVE", "PRICE_CROSS_ABOVE"):
                return prev_sma <= prev_sma2 and sma > sma2 if None not in (prev_sma, prev_sma2) else False
            if operator in ("CROSS_BELOW", "PRICE_CROSS_BELOW"):
                return prev_sma >= prev_sma2 and sma < sma2 if None not in (prev_sma, prev_sma2) else False
            return self.compare(sma, operator, sma2)

        if value is not None and isinstance(value, (int, float)):
            return self.compare(sma, operator, value)

        if operator in ("CROSS_ABOVE", "PRICE_CROSS_ABOVE"):
            return prev_close <= prev_sma and close > sma if None not in (prev_close, prev_sma) else False
        if operator in ("CROSS_BELOW", "PRICE_CROSS_BELOW"):
            return prev_close >= prev_sma and close < sma if None not in (prev_close, prev_sma) else False

        return self.compare(close, operator, sma)

    def evaluate_wma(self, rule, operator, indicators):
        period = rule.get("period", 20)
        wma = indicators.get(f"WMA_{period}")
        close = indicators.get("CLOSE")
        if None in (wma, close):
            return False
        value = rule.get("value")
        if value is not None and isinstance(value, (int, float)):
            return self.compare(wma, operator, value)
        return self.compare(close, operator, wma)

    def evaluate_vwma(self, rule, operator, indicators):
        period = rule.get("period", 20)
        vwma = indicators.get(f"VWMA_{period}")
        close = indicators.get("CLOSE")
        if None in (vwma, close):
            return False
        value = rule.get("value")
        if value is not None and isinstance(value, (int, float)):
            return self.compare(vwma, operator, value)
        return self.compare(close, operator, vwma)

    def evaluate_rsi(self, rule, operator, indicators):
        period = rule.get("period", 14)
        rsi = indicators.get(f"RSI_{period}")
        if rsi is None:
            rsi = indicators.get("RSI")
        if rsi is None:
            return False
        return self.compare(rsi, operator, rule.get("value", 50))

    def evaluate_macd(self, rule, operator, indicators):
        macd = indicators.get("MACD")
        signal = indicators.get("MACD_SIGNAL")
        if None in (macd, signal):
            return False
        return self.compare(macd, operator, signal)

    def evaluate_adx(self, rule, operator, indicators):
        adx = indicators.get("ADX")
        if adx is None:
            return False
        return self.compare(adx, operator, rule.get("value", 25))

    def evaluate_atr(self, rule, operator, indicators):
        atr = indicators.get("ATR")
        if atr is None:
            return False
        return self.compare(atr, operator, rule.get("value", 0))

    def evaluate_supertrend(self, rule, operator, indicators):
        close = indicators.get("CLOSE")
        st = indicators.get("SUPERTREND")
        if None in (close, st):
            return False
        return self.compare(close, operator, st)

    def evaluate_bollinger(self, rule, operator, indicators):
        ind_name = str(rule.get("indicator", "")).upper()
        if "LOWER" in ind_name:
            val = indicators.get("BB_LOWER")
        elif "UPPER" in ind_name:
            val = indicators.get("BB_UPPER")
        else:
            val = indicators.get("BB_MIDDLE")

        if val is None:
            return False
        close = indicators.get("CLOSE")
        return self.compare(close, operator, val)

    def evaluate_psar(self, rule, operator, indicators):
        close = indicators.get("CLOSE")
        psar = indicators.get("PSAR")
        if None in (close, psar):
            return False
        return self.compare(close, operator, psar)

    def evaluate_stochastic(self, rule, operator, indicators):
        k = indicators.get("STOCH_K")
        d = indicators.get("STOCH_D")
        if None in (k, d):
            return False
        val = rule.get("value")
        if isinstance(val, (int, float)):
            return self.compare(k, operator, val)
        return self.compare(k, operator, d)

    def evaluate_vwap(self, rule, operator, indicators):
        close = indicators.get("CLOSE")
        vwap = indicators.get("VWAP")
        if None in (close, vwap):
            return False
        return self.compare(close, operator, vwap)

    def evaluate_cci(self, rule, operator, indicators):
        cci = indicators.get("CCI")
        if cci is None:
            return False
        return self.compare(cci, operator, rule.get("value", 0))

    def evaluate_roc(self, rule, operator, indicators):
        period = rule.get("period", 12)
        roc = indicators.get(f"ROC_{period}")
        if roc is None:
            return False
        return self.compare(roc, operator, rule.get("value", 0))

    def evaluate_mfi(self, rule, operator, indicators):
        mfi = indicators.get("MFI")
        if mfi is None:
            return False
        return self.compare(mfi, operator, rule.get("value", 50))

    def evaluate_obv(self, rule, operator, indicators):
        obv = indicators.get("OBV")
        if obv is None:
            return False
        return self.compare(obv, operator, rule.get("value", 0))

    def evaluate_williams(self, rule, operator, indicators):
        wr = indicators.get("WILLIAMS")
        if wr is None:
            return False
        return self.compare(wr, operator, rule.get("value", -50))

    def evaluate_cmf(self, rule, operator, indicators):
        period = rule.get("period", 20)
        cmf = indicators.get(f"CMF_{period}")
        if cmf is None:
            return False
        return self.compare(cmf, operator, rule.get("value", 0))

    def evaluate_aroon(self, rule, operator, indicators):
        period = rule.get("period", 25)
        up = indicators.get(f"AROON_{period}_UP")
        down = indicators.get(f"AROON_{period}_DOWN")
        if None in (up, down):
            return False
        return self.compare(up, operator, down)

    def compare(self, left, operator, right):
        if left is None or right is None:
            return False

        op = str(operator).upper().strip()

        if op in (">", "GREATER", "ABOVE", "GREATER_THAN", "CROSS_ABOVE", "CROSSES_ABOVE", "PRICE_CROSS_ABOVE"):
            return left > right
        if op in ("<", "LESS", "BELOW", "LESS_THAN", "CROSS_BELOW", "CROSSES_BELOW", "PRICE_CROSS_BELOW"):
            return left < right
        if op in (">=", "GREATER_EQUAL", "GREATER_THAN_OR_EQUAL"):
            return left >= right
        if op in ("<=", "LESS_EQUAL", "LESS_THAN_OR_EQUAL"):
            return left <= right
        if op in ("==", "EQUALS", "EQUAL"):
            return left == right
        if op in ("!=", "NOT_EQUALS", "NOT_EQUAL"):
            return left != right
        return False