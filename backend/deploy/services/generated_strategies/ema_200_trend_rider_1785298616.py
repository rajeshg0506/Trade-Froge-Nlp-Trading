
import os
import sys

strategy = {'name': 'EMA 200 Trend Rider', 'description': 'An institutional-grade trend following strategy that buys when the price is above the 200-period Exponential Moving Average (EMA) and sells when the price is below the 200-period EMA.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '15m', 'product_type': 'MIS', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
