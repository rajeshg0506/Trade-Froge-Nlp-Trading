import os
import sys

strategy = {'name': 'EMA 200 Trend Follower', 'description': 'A trend-following strategy that takes long positions when the price is above the 200-period Exponential Moving Average (EMA) and short/sell positions when the price is below the 200 EMA.', 'market': 'NFO', 'exchange': 'NSE', 'symbol': 'NIFTY11AUG2622000CE', 'timeframe': '5m', 'product_type': 'MIS', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
