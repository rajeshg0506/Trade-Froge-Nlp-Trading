
from engine.strategy_runner import StrategyRunner

strategy = {'name': 'EMA 200 Trend Following Strategy', 'description': 'Institutional trend following strategy that enters long positions when price is trading above the 200-period Exponential Moving Average on daily gold.', 'market': 'Metals', 'exchange': 'MetaTrader 5', 'symbol': 'XAUUSD', 'timeframe': '1D', 'product_type': 'CFD', 'entry': {'buy': ['Price > EMA(200)'], 'sell': ['Price < EMA(200)']}, 'exit': {'buy': ['Price < EMA(200)'], 'sell': ['Price > EMA(200)']}, 'risk': {'risk_percent': 1, 'position_size': 'Auto', 'stop_loss': 2.0, 'take_profit': 4.0, 'trailing_stop': True}, 'execution_mode': 'paper', 'broker': 'mt5'}

runner = StrategyRunner(strategy)

runner.start()
