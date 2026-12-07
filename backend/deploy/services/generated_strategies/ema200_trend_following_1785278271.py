
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA200 Trend Following', 'description': 'Long positions are entered when the daily close price is above the 200-period EMA. Positions are exited when the price closes below the 200-period EMA.', 'market': 'Forex', 'exchange': '', 'symbol': 'XAUUSD', 'timeframe': '1D', 'product_type': 'Forex', 'entry': {'buy': [{'indicator': 'EMA', 'period': 200, 'condition': 'close > EMA'}], 'sell': []}, 'exit': {'buy': [{'indicator': 'EMA', 'period': 200, 'condition': 'close < EMA'}], 'sell': []}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

runner = StrategyRunner(strategy)

runner.start()
