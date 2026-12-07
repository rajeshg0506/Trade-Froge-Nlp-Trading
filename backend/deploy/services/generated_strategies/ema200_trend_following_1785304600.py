
import os
import sys

strategy = {'name': 'EMA200 Trend Following', 'description': 'Long when price is above the 200-period EMA and short when price is below the 200-period EMA on 15‑minute bars.', 'market': 'Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '15m', 'product_type': 'CNC', 'entry': {'buy': [{'indicator': 'EMA', 'period': 200, 'condition': 'Close > EMA'}], 'sell': [{'indicator': 'EMA', 'period': 200, 'condition': 'Close < EMA'}]}, 'exit': {'buy': [{'indicator': 'EMA', 'period': 200, 'condition': 'Close < EMA'}], 'sell': [{'indicator': 'EMA', 'period': 200, 'condition': 'Close > EMA'}]}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)

runner.start()
