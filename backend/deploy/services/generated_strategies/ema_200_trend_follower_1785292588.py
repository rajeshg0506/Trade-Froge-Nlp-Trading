
import os
import sys

strategy = {'name': 'EMA 200 Trend Follower', 'description': 'An institutional trend-following strategy that takes long positions when the price is above the 200 EMA and short positions when the price is below the 200 EMA.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '15m', 'product_type': 'MIS', 'entry': {'buy': ['Close crosses above EMA(200)'], 'sell': ['Close crosses below EMA(200)']}, 'exit': {'buy': ['Close crosses below EMA(200)'], 'sell': ['Close crosses above EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 1.0, 'take_profit': 2.0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone', 'user_id': 1}

mode = str(strategy.get("execution_mode", "paper")).lower()

if mode == "paper":
    from paper_trading.paper_strategy_runner import PaperStrategyRunner
    runner = PaperStrategyRunner(strategy)
else:
    from engine.strategy_runner import StrategyRunner
    runner = StrategyRunner(strategy)

runner.start()
