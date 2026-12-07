import os
import sys

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'A trend-following quantitative strategy designed for EURUSD on the 5-minute timeframe. It initiates long positions when the price is above the 200-period Exponential Moving Average (EMA) and short positions when the price is below the 200-period EMA.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'EURUSD', 'timeframe': '5m', 'product_type': 'CFD', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
