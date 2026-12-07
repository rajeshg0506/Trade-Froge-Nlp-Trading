
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA 50 Bullish Crossover', 'description': 'Enter a long position when the price crosses above the 50-period Exponential Moving Average (EMA).', 'market': 'Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '5m', 'product_type': 'MIS', 'entry': {'buy': [{'indicator': 'EMA', 'parameters': {'period': 50}, 'condition': 'PRICE_ABOVE_INDICATOR'}], 'sell': []}, 'exit': {'buy': [], 'sell': []}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone'}

runner = StrategyRunner(strategy)

runner.start()
