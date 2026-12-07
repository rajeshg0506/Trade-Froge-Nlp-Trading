import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'A trend-following quantitative strategy that goes long when the price is above the 200-period Exponential Moving Average (EMA) and goes short when the price is below the 200-period EMA.', 'market': 'NFO', 'exchange': 'NFO', 'symbol': 'NIFTY', 'timeframe': '5m', 'product_type': 'MIS', 'entry': {'buy': ['Close Crosses Above EMA(200)'], 'sell': ['Close Crosses Below EMA(200)']}, 'exit': {'buy': ['Close Crosses Below EMA(200)'], 'sell': ['Close Crosses Above EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
