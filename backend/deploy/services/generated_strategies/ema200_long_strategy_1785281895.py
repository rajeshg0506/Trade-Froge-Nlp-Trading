
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA200 Long Strategy', 'description': 'Enter long positions when the daily close is above the 200-period EMA. Exit the position when the daily close falls below the 200 EMA.', 'market': 'Forex', 'exchange': 'NSE', 'symbol': 'XAUUSD', 'timeframe': '1D', 'product_type': 'Spot', 'entry': {'buy': ['Close > EMA(200)'], 'sell': []}, 'exit': {'buy': [], 'sell': ['Close < EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 0, 'take_profit': 0, 'trailing_stop': False}, 'execution_mode': 'paper', 'broker': 'mt5', 'user_id': 1}

runner = StrategyRunner(strategy)

runner.start()
