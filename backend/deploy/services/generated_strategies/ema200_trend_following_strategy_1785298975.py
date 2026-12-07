
import os
import sys

strategy = {'name': 'EMA200 Trend Following Strategy', 'description': 'Buy when price closes above the 200-period EMA and sell/short when price closes below the 200-period EMA. Exit positions when the opposite EMA condition is triggered.', 'market': 'Forex', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '1D', 'product_type': 'CFD', 'entry': {'buy': ['Close > EMA200'], 'sell': ['Close < EMA200']}, 'exit': {'buy': ['Close < EMA200'], 'sell': ['Close > EMA200']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
