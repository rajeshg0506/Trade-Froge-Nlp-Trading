import os
import sys

strategy = {'name': 'RSI Mean Reversion Strategy', 'description': 'A momentum-based strategy that enters long positions when the RSI crosses above the 30 oversold level and enters short positions (or liquidates) when the RSI crosses below the 70 overbought level.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['RSI Crosses Above 30'], 'sell': ['RSI Crosses Below 70']}, 'exit': {'buy': ['RSI Crosses Below 70'], 'sell': ['RSI Crosses Above 30']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
