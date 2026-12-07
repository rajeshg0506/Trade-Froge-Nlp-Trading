import os
import sys

strategy = {'name': 'EMA 200 Trend Following', 'description': 'An institutional-grade trend following strategy that takes long positions when the price crosses and stays above the 200 EMA, and short positions (or liquidates) when the price crosses and stays below the 200 EMA.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
