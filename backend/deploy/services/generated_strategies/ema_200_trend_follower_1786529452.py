import os
import sys

strategy = {'name': 'EMA 200 Trend Follower', 'description': 'Institutional-grade trend following strategy that enters buy positions when the price is above the 200-period Exponential Moving Average (EMA) and enters sell positions when the price is below the 200-period EMA.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'XAUUSD', 'timeframe': '5m', 'product_type': 'CFD', 'entry': {'buy': ['Price Close > EMA(200)'], 'sell': ['Price Close < EMA(200)']}, 'exit': {'buy': ['Price Close < EMA(200)'], 'sell': ['Price Close > EMA(200)']}, 'risk': {'risk_percent': 2.9, 'position_size': '0.10 Lot', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
