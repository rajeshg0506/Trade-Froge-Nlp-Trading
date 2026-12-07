
import os
import sys

strategy = {'name': 'EMA 200 Trend Follower', 'description': 'A trend-following strategy designed for XAUUSD on the 15-minute timeframe. It initiates long positions when the price is above the 200-period Exponential Moving Average (EMA) and short positions when the price is below the 200-period EMA.', 'market': 'Forex', 'exchange': 'MetaTrader 5', 'symbol': 'XAUUSD', 'timeframe': '15m', 'product_type': 'CFD', 'entry': {'buy': ['Close > EMA(200)'], 'sell': ['Close < EMA(200)']}, 'exit': {'buy': ['Close < EMA(200)'], 'sell': ['Close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

mode = str(strategy.get("execution_mode", "paper")).lower()

if mode == "paper":
    from paper_trading.paper_strategy_runner import PaperStrategyRunner
    runner = PaperStrategyRunner(strategy)
else:
    from engine.strategy_runner import StrategyRunner
    runner = StrategyRunner(strategy)

runner.start()
