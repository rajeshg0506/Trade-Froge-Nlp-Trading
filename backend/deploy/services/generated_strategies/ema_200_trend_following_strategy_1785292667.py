
import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'Institutional-grade trend following strategy that enters long positions when the price crosses above the 200 EMA and short positions when the price crosses below the 200 EMA.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '15m', 'product_type': 'MIS', 'entry': {'buy': ['Close Crosses Above EMA(200)'], 'sell': ['Close Crosses Below EMA(200)']}, 'exit': {'buy': ['Close Crosses Below EMA(200)'], 'sell': ['Close Crosses Above EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

mode = str(strategy.get("execution_mode", "paper")).lower()

if mode == "paper":
    from paper_trading.paper_strategy_runner import PaperStrategyRunner
    runner = PaperStrategyRunner(strategy)
else:
    from engine.strategy_runner import StrategyRunner
    runner = StrategyRunner(strategy)

runner.start()
