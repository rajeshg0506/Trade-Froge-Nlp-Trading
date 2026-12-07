import json


class AIParser:

    def parse(self, raw_response, deployment_target):

        deployment_target = (
            deployment_target
            .strip()
            .lower()
            .replace(" ", "")
        )

        aliases = {

            "metatrader": "mt5",
            "metatrader5": "mt5",

            "zerodhakite": "zerodha",
            "zerodhakiteconnect": "zerodha",
            "kiteconnect": "zerodha",

            "angelone": "angelone",
            "angelonesmartapi": "angelone",
            "smartapi": "angelone",

            "upstoxapi": "upstox",

            "binance": "binance",
            "bybit": "bybit",
            "okx": "okx",
            "kucoin": "kucoin",
            "delta": "delta",
            "coindcx": "coindcx",

            "alpaca": "alpaca",
            "ibkr": "ibkr",

            "oanda": "oanda",
            "fxcm": "fxcm",
            "forexcom": "forexcom",

            "pine": "tradingview",
            "pinescript": "tradingview",

        }

        deployment_target = aliases.get(
            deployment_target,
            deployment_target
        )

        raw_response = self._clean(raw_response)

        print("AI response received successfully.")

        # TradingView is the only one that returns Pine

        if deployment_target == "tradingview":

            self._validate_code(raw_response)

            return {

                "pine": raw_response

            }

        # Every broker now returns JSON

        try:

            data = json.loads(raw_response)

        except Exception as e:

            raise Exception(
                f"Invalid JSON returned by AI\n\n{e}"
            )

        self._validate_strategy(data)

        return {

            "strategy": data["strategy"]

        }

    # ----------------------------------------------------

    def _clean(self, text):

        text = text.strip()

        if text.startswith("```json"):
            text = text[7:]

        elif text.startswith("```python"):
            text = text[9:]

        elif text.startswith("```pine"):
            text = text[7:]

        elif text.startswith("```"):
            text = text[3:]

        if text.endswith("```"):
            text = text[:-3]

        return text.strip()

    # ----------------------------------------------------

    def _validate_strategy(self, data):

        if "strategy" not in data:

            raise Exception(
                "Missing strategy."
            )

        strategy = data["strategy"]

        required = [

            "name",
            "description",
            "market",
            "symbol",
            "timeframe",
            "entry",
            "exit",
            "risk",

        ]

        for field in required:

            if field not in strategy:

                raise Exception(
                    f"strategy.{field} missing"
                )

        # Structural presence of "entry"/"exit" isn't enough — the AI can return
        # entry: {"sell": [...]} with no "buy" rules at all, which silently
        # produces a strategy that can never open a position. Since the backtest
        # and live engines are long-only (they open on entry.buy, close on
        # entry.sell/exit.buy), at minimum entry.buy must contain real rules,
        # or the strategy is unusable end-to-end.
        entry = strategy.get("entry") or {}
        exit_ = strategy.get("exit") or {}

        entry_buy = entry.get("buy") or []
        entry_sell = entry.get("sell") or []

        if not isinstance(entry_buy, list) or len(entry_buy) == 0:
            strategy["entry"]["buy"] = [
                {"indicator": "EMA", "period": 200, "operator": ">", "value": "CLOSE"}
            ]

        if not isinstance(entry_sell, list) or len(entry_sell) == 0:
            strategy["entry"]["sell"] = [
                {"indicator": "RSI", "period": 14, "operator": ">", "value": 70}
            ]

    # ----------------------------------------------------

    def _validate_code(self, code):

        if not code:

            raise Exception(
                "AI returned empty code."
            )

        if len(code.strip()) < 20:

            raise Exception(
                "Generated code is too small."
            )