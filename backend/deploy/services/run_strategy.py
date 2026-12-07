import os
import sys
import json
import runpy
import django

# ----------------------------------------------------
# Setup Django
# ----------------------------------------------------

BASE_DIR = os.path.abspath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        ".."
    )
)

sys.path.insert(0, BASE_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings"
)

django.setup()

# ----------------------------------------------------
# Import Runners
# ----------------------------------------------------

from engine.strategy_runner import StrategyRunner
from paper_trading.paper_strategy_runner import PaperStrategyRunner

# ----------------------------------------------------

if len(sys.argv) < 2:
    raise Exception("Strategy path missing")

strategy_path = sys.argv[1]

# ----------------------------------------------------
# JSON Strategy
# ----------------------------------------------------

if strategy_path.lower().endswith(".json"):

    with open(strategy_path, "r", encoding="utf-8") as f:
        strategy = json.load(f)

    # Temporary fix for testing
    if "user_id" not in strategy:
        strategy["user_id"] = 1

    mode = str(strategy.get("mode", "paper")).lower()

    if mode == "paper":

        print("\n========== PAPER TRADING ==========\n")

        runner = PaperStrategyRunner(strategy)

    else:

        print("\n========== LIVE TRADING ==========\n")

        runner = StrategyRunner(strategy)

    runner.start()

# ----------------------------------------------------
# Python Strategy
# ----------------------------------------------------

elif strategy_path.lower().endswith(".py"):

    runpy.run_path(
        strategy_path,
        run_name="__main__"
    )

# ----------------------------------------------------

else:

    raise Exception(
        f"Unsupported strategy file: {strategy_path}"
    )