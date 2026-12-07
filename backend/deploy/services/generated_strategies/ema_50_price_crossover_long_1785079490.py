
from engine.strategy_runner import StrategyRunner

strategy = {
    "name": "EMA 50 Price Crossover Long",
    "description": "This strategy initiates a long position when the current closing price is strictly above the 50-period Exponential Moving Average, indicating an upward trend.",
    "market": "Indian Stocks",
    "exchange": "NSE",
    "symbol": "RELIANCE",
    "timeframe": "5m",
    "product_type": "MIS",
    "entry": {
        "buy": [
            {
                "indicator": "EMA",
                "period": 50,
                "comparison": "<",
                "value": "close",
                "condition": "current close is above EMA 50"
            }
        ],
        "sell": []
    },
    "exit": {
        "buy": [],
        "sell": []
    },
    "risk": {
        "risk_percent": 1,
        "position_size": "Auto",
        "stop_loss": 0,
        "take_profit": 0,
        "trailing_stop": false
    },
    "execution_mode": "paper",
    "broker": "angelone"
}

runner = StrategyRunner(strategy)

runner.start()
