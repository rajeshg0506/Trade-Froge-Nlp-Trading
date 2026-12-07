import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'Trend following strategy that buys when price crosses above the 200-period Exponential Moving Average (EMA) and shorts/sells when price crosses below it.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '5m', 'product_type': 'MIS', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'live', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
