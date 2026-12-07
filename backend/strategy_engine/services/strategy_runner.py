from .executor import StrategyExecutor


class StrategyRunner:

    def __init__(self):
        self.executor = StrategyExecutor()

    def run(self, candles, strategy):

        result = self.executor.execute(
            candles,
            strategy
        )

        return result