from .providers.gemini_provider import GeminiProvider
from .providers.openrouter_provider import OpenRouterProvider

from .prompts import (
    BROKER_PROMPTS,
)


class AIGenerator:

    def __init__(self):
        self.gemini = GeminiProvider()
        self.openrouter = OpenRouterProvider()

    # ---------------------------------------------------------

    def generate(
        self,
        user_prompt,
        deployment_target,
        broker=None
    ):

        system_prompt = self._get_prompt(
            deployment_target,
            broker
        )

        print("\n====================================")
        print("DEPLOYMENT TARGET :", deployment_target)
        print("====================================\n")

        # -----------------------------------------------------
        # Try Gemini First
        # -----------------------------------------------------

        try:

            print("\n========== USING GEMINI ==========\n")

            return self.gemini.generate(
                system_prompt,
                user_prompt
            )

        except Exception as e:

            print("\nGemini Failed")
            print(e)

        # -----------------------------------------------------
        # Fallback OpenRouter
        # -----------------------------------------------------

        try:

            print("\n========== USING OPENROUTER ==========\n")

            return self.openrouter.generate(
                system_prompt,
                user_prompt
            )

        except Exception as e:

            print("\nOpenRouter Failed")
            print(e)

            raise Exception(
                "Both AI providers failed."
            )

    # ---------------------------------------------------------

    def _get_prompt(
        self,
        deployment_target,
        broker=None
    ):

        deployment_target = (
            deployment_target
            .strip()
            .lower()
            .replace(" ", "")
        )

        aliases = {

            # MT5
            "metatrader": "mt5",
            "metatrader5": "mt5",
            "mt5": "mt5",

            # Angel One
            "angelone": "angelone",
            "angel one": "angelone",

            # Zerodha
            "zerodha": "zerodha",

            # Upstox
            "upstox": "upstox",

            # Binance
            "binance": "binance",

            # Bybit
            "bybit": "bybit",

            # OKX
            "okx": "okx",

            # KuCoin
            "kucoin": "kucoin",

            # Delta
            "delta": "delta",
            "deltaexchange": "delta",

            # CoinDCX
            "coindcx": "coindcx",

            # Alpaca
            "alpaca": "alpaca",

            # Interactive Brokers
            "ibkr": "ibkr",
            "interactivebrokers": "ibkr",

            # OANDA
            "oanda": "oanda",

            # FXCM
            "fxcm": "fxcm",

            # Forex.com
            "forexcom": "forexcom",
            "forex.com": "forexcom",

            # TradingView
            "tradingview": "tradingview",

        }

        deployment_target = aliases.get(
            deployment_target,
            deployment_target
        )

        print("\n====================================")
        print("NORMALIZED TARGET :", deployment_target)
        print("====================================\n")

        prompt = BROKER_PROMPTS.get(deployment_target)

        if prompt is None:
            raise Exception(
                f"Unsupported deployment target: {deployment_target}"
            )

        return prompt