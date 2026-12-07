
import os
import sys

strategy = {'name': 'EMA 200 Trend Rider', 'description': 'Institutional trend-following strategy designed for XAUUSD. It enters long positions when the daily close price crosses and remains above the 200-period Exponential Moving Average (EMA), and enters short positions when the daily close price falls below the 200 EMA.', 'market': 'Forex', 'exchange': 'NSE', 'symbol': 'XAUUSD', 'timeframe': '1D', 'product_type': 'CFD', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
