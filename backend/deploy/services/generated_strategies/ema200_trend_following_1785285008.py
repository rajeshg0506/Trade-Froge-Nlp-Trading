
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA200 Trend Following', 'description': 'Buy when price closes above the 200-period EMA and sell when price closes below the 200-period EMA. Positions are exited when the price crosses the opposite side of the EMA.', 'market': 'Forex', 'exchange': 'NSE', 'symbol': 'XAUUSD', 'timeframe': '15m', 'product_type': 'Paper', 'entry': {'buy': ['close > EMA(200)'], 'sell': ['close < EMA(200)']}, 'exit': {'buy': ['close < EMA(200)'], 'sell': ['close > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': '1%', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

runner = StrategyRunner(strategy)

runner.start()
