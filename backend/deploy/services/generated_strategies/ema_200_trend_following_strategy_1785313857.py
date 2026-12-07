
import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'An institutional-grade trend-following strategy that takes long positions when the price is above the 200-period Exponential Moving Average (EMA) and short positions when the price is below the 200-period EMA.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'XAUUSD', 'timeframe': '15m', 'product_type': 'CFD', 'entry': {'buy': ['Price > EMA(200)'], 'sell': ['Price < EMA(200)']}, 'exit': {'buy': ['Price < EMA(200)'], 'sell': ['Price > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
