import os
import sys

strategy = {'name': 'EMA RSI Trend Following Strategy', 'description': 'A trend-following strategy that buys when the price is above the 200 EMA and RSI is above 30, and sells/shorts when the price is below the 200 EMA and RSI is below 70.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['Close > EMA(200)', 'RSI(14) > 30'], 'sell': ['Close < EMA(200)', 'RSI(14) < 70']}, 'exit': {'buy': ['Close < EMA(200)', 'RSI(14) < 70'], 'sell': ['Close > EMA(200)', 'RSI(14) > 30']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
