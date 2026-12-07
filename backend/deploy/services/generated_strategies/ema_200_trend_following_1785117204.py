
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA 200 Trend Following', 'description': 'Enter a long position when the price is above the 200-period Exponential Moving Average (EMA). Enter a short position when the price is below the 200-period EMA. Positions are held as long as the price remains on the respective side of the EMA.', 'market': 'Forex', 'exchange': 'Not Applicable', 'symbol': 'XAUUSD', 'timeframe': '15m', 'product_type': 'Spot', 'entry': {'buy': [{'indicator': 'Price', 'operator': 'is above', 'value': 'EMA(200)'}], 'sell': [{'indicator': 'Price', 'operator': 'is below', 'value': 'EMA(200)'}]}, 'exit': {'buy': [{'indicator': 'Price', 'operator': 'is below', 'value': 'EMA(200)'}], 'sell': [{'indicator': 'Price', 'operator': 'is above', 'value': 'EMA(200)'}]}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5'}

runner = StrategyRunner(strategy)

runner.start()
