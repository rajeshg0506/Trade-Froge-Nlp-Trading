import os
import sys

strategy = {'name': 'EMA and RSI Trend Following Strategy', 'description': 'An institutional trend-following strategy entering long when price is above the 200 EMA and RSI is above 30, and entering short when price is below the 200 EMA and RSI is below 70.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'XAUUSD', 'timeframe': '1D', 'product_type': 'CFD', 'entry': {'buy': ['Price > EMA(200)', 'AND', 'RSI(14) > 30'], 'sell': ['Price < EMA(200)', 'AND', 'RSI(14) < 70']}, 'exit': {'buy': ['Price < EMA(200)', 'OR', 'RSI(14) < 30'], 'sell': ['Price > EMA(200)', 'OR', 'RSI(14) > 70']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
