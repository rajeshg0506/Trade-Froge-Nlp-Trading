import json
import os

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))


class StrategyParser:

    def __init__(self):

        api_key = os.getenv("OPENROUTER_API_KEY")

        if not api_key:
            raise Exception("OPENROUTER_API_KEY missing")

        self.client = OpenAI(
            api_key=api_key,
            base_url="https://openrouter.ai/api/v1"
        )

    def generate_json(
        self,
        market,
        broker,
        symbol,
        timeframe,
        risk_percent,
        stop_loss,
        take_profit,
        strategy_text
    ):

        prompt = f"""
You are TradeForge AI.

Your ONLY job is to convert a natural language trading strategy into VALID JSON.

IMPORTANT RULES

1. Return ONLY JSON.
2. Never generate MQL5.
3. Never generate Python.
4. Never explain.
5. Never use markdown.
6. Never wrap JSON inside ``` blocks.
7. Output must be directly parseable using json.loads().

Supported Indicators

EMA
SMA
RSI
MACD
ADX
ATR
Bollinger Bands
Stochastic
CCI
VWAP
SuperTrend
Ichimoku
Parabolic SAR
Donchian Channel
Keltner Channel
Williams %R
Momentum
ROC
MFI
OBV
Volume

Supported Operators

>
<
>=
<=
==
!=
cross_above
cross_below

Return EXACTLY this schema.

{{
    "strategy_name": "",
    "market": "{market}",
    "broker": "{broker}",
    "symbol": "{symbol}",
    "timeframe": "{timeframe}",

    "entry": {{
        "buy": [],
        "sell": []
    }},

    "exit": {{
        "buy": [],
        "sell": []
    }},

    "risk": {{
        "risk_percent": {risk_percent},
        "stop_loss": {stop_loss},
        "take_profit": {take_profit},
        "trailing_stop": 0
    }}
}}

Trading Strategy

{strategy_text}

Return ONLY JSON.
"""

        response = self.client.chat.completions.create(
            model="google/gemini-2.5-pro",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ]
        )

        text = response.choices[0].message.content.strip()

        if text.startswith("```json"):
            text = text.replace("```json", "").replace("```", "").strip()

        elif text.startswith("```"):
            text = text.replace("```", "").strip()

        return json.loads(text)