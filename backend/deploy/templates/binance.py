def generate(strategy):
    mode = str(strategy.get("execution_mode", "paper")).lower()

    if mode == "paper":
        return f'''import os
import sys

strategy = {repr(strategy)}

from paper_trading.paper_strategy_runner import PaperStrategyRunner
runner = PaperStrategyRunner(strategy)
runner.start()
'''
    else:
        return f'''import os
import sys

strategy = {repr(strategy)}

from engine.strategy_runner import StrategyRunner
runner = StrategyRunner(strategy)
runner.start()
'''
