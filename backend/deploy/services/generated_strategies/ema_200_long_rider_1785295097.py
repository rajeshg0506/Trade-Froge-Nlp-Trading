
import os
import sys

strategy = {'name': 'EMA 200 Long Rider', 'description': 'Institutional trend-following strategy that enters long positions when the daily closing price of RELIANCE is above the 200-day Exponential Moving Average (EMA).', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['Close > EMA(200)'], 'sell': []}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': []}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
