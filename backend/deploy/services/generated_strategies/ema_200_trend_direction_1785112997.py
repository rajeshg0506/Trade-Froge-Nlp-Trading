
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA 200 Trend Direction', 'description': 'This strategy initiates a long position when the closing price is above the 200-period Exponential Moving Average, and a short position when the closing price is below the 200-period Exponential Moving Average. It aims to stay aligned with the broader trend.', 'market': 'Indian Stocks', 'exchange': 'NSE', 'symbol': 'RELIANCE', 'timeframe': '15m', 'product_type': 'NRML', 'entry': {'buy': [{'indicator': 'Close', 'operator': '>', 'value': {'indicator': 'EMA', 'period': 200}}], 'sell': [{'indicator': 'Close', 'operator': '<', 'value': {'indicator': 'EMA', 'period': 200}}]}, 'exit': {'buy': [{'indicator': 'Close', 'operator': '>', 'value': {'indicator': 'EMA', 'period': 200}}], 'sell': [{'indicator': 'Close', 'operator': '<', 'value': {'indicator': 'EMA', 'period': 200}}]}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'angelone'}

runner = StrategyRunner(strategy)

runner.start()
