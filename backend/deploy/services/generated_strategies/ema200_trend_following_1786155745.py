import os
import sys

strategy = {'name': 'EMA200 Trend Following', 'description': 'Buy when price is above the 200-period EMA and sell when price is below the 200-period EMA on the 5-minute EURUSD chart.', 'market': 'Forex', 'exchange': '', 'symbol': 'EURUSD', 'timeframe': '5m', 'product_type': 'Spot', 'entry': {'buy': ['price > EMA(200)'], 'sell': ['price < EMA(200)']}, 'exit': {'buy': ['price < EMA(200)'], 'sell': ['price > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
