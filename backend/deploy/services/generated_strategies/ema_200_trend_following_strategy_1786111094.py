import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'An institutional-grade trend following strategy designed for NSE stocks. It goes long when the price crosses and stays above the 200-period Exponential Moving Average (EMA) and goes short or exits when the price falls below the 200-period EMA.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '4H', 'product_type': 'CNC', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
