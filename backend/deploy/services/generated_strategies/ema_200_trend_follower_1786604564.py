import os
import sys

strategy = {'name': 'EMA 200 Trend Follower', 'description': 'Institutional-grade trend-following strategy. Long entry when daily close is above the 200 EMA, short entry when daily close is below the 200 EMA.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'EURUSD', 'timeframe': '1D', 'product_type': 'Forex', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
