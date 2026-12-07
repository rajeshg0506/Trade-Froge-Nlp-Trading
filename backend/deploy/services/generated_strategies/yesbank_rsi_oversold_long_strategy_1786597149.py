import os
import sys

strategy = {'name': 'YESBANK RSI Oversold Long Strategy', 'description': 'A quantitative mean-reversion strategy designed for Angel One. It initiates a CNC long position on YESBANK when the daily 14-period Relative Strength Index (RSI) crosses above the 30 oversold threshold.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['RSI(14) crosses above 30'], 'sell': [{'indicator': 'RSI', 'period': 14, 'operator': '>', 'value': 70}]}, 'exit': {'buy': ['RSI(14) crosses above 70'], 'sell': []}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 5.0, 'take_profit': 15.0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
