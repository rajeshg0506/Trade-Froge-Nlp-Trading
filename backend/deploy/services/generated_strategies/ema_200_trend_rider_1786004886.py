import os
import sys

strategy = {'name': 'EMA 200 Trend Rider', 'description': 'Institutional-grade trend following strategy that enters long positions when price is above the 200 EMA and short positions when price is below the 200 EMA on the 5-minute timeframe.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'YESBANK', 'timeframe': '5m', 'product_type': 'MIS', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 1.5, 'take_profit': 3.0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
