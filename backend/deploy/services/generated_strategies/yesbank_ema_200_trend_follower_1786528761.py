import os
import sys

strategy = {'name': 'YESBANK EMA 200 Trend Follower', 'description': 'A trend-following strategy for YESBANK on NSE using the 200-period Exponential Moving Average (EMA) to determine entry and exit directions.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['Price > EMA(200)'], 'sell': ['Price < EMA(200)']}, 'exit': {'buy': ['Price < EMA(200)'], 'sell': ['Price > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
