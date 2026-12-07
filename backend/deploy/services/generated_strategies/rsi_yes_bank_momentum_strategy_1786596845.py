import os
import sys

strategy = {'name': 'RSI Yes Bank Momentum Strategy', 'description': 'A momentum strategy that enters long positions when RSI rises above 30 and enters short positions (or exits) when RSI falls below 70 on a daily timeframe.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '1D', 'product_type': 'CNC', 'entry': {'buy': ['RSI > 30'], 'sell': ['RSI < 70']}, 'exit': {'buy': ['RSI < 30'], 'sell': ['RSI > 70']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
