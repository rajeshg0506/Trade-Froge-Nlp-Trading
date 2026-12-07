import os
import sys

strategy = {'name': 'EMA200 Trend Following', 'description': 'Long positions are entered when price closes above the 200-period EMA and exited when it closes below. Short positions are entered when price closes below the 200-period EMA and exited when it closes above.', 'market': 'Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '1D', 'product_type': 'MIS', 'entry': {'buy': ['close > EMA(200)'], 'sell': ['close < EMA(200)']}, 'exit': {'buy': ['close < EMA(200)'], 'sell': ['close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
