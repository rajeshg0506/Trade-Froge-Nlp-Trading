from strategy_engine.services.parser import StrategyParser
from strategy_engine.services.gemini_service import GeminiService


parser = StrategyParser()

strategy = parser.generate_json(
    market="Stocks",
    broker="Angel One",
    symbol="RELIANCE",
    timeframe="1D",
    risk_percent=1,
    stop_loss=2,
    take_profit=4,
    strategy_text="""
Buy when EMA 20 crosses above EMA 50.

Sell when EMA 20 crosses below EMA 50.
"""
)

print("=" * 80)
print("JSON")
print("=" * 80)

print(strategy)

gemini = GeminiService()

python_code = gemini.generate_python(strategy)

print("=" * 80)
print("PYTHON")
print("=" * 80)

print(python_code)