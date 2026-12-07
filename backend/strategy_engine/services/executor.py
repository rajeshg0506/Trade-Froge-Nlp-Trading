from .indicators import IndicatorEngine
from .condition_engine import ConditionEngine


class StrategyExecutor:

    def __init__(self):
        self.indicators = IndicatorEngine()
        self.conditions = ConditionEngine()

    def execute(self, candles, strategy):

        indicator_values = self.indicators.calculate(
            candles,
            strategy
        )

        condition_result = self.conditions.evaluate(
            strategy,
            indicator_values
        )

        signal = self.generate_signal(condition_result)

        return {
            "signal": signal,
            "conditions": condition_result,
            "indicators": indicator_values
        }

    def generate_signal(self, result):

        if result.get("buy"):
            return "BUY"

        if result.get("sell"):
            return "SELL"

        if result.get("exit_buy"):
            return "EXIT_BUY"

        if result.get("exit_sell"):
            return "EXIT_SELL"

        return "HOLD"