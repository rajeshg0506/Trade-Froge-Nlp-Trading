
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA 200 Trend Following', 'description': 'This strategy enters a long position when the current price is above the 200-period Exponential Moving Average (EMA). It enters a short position when the current price is below the 200-period EMA. It aims to trade in the direction of the dominant trend identified by the EMA 200.', 'market': 'Forex', 'exchange': '', 'symbol': 'XAUUSD', 'timeframe': '15m', 'product_type': 'CFD', 'entry': {'buy': [{'indicator': 'Price', 'operator': '>', 'value': {'indicator': 'EMA', 'period': 200, 'source': 'close'}, 'description': 'Current close price is greater than the 200-period EMA.'}], 'sell': [{'indicator': 'Price', 'operator': '<', 'value': {'indicator': 'EMA', 'period': 200, 'source': 'close'}, 'description': 'Current close price is less than the 200-period EMA.'}]}, 'exit': {'buy': [], 'sell': []}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5'}

runner = StrategyRunner(strategy)

runner.start()
