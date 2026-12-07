import json
import os
import re
import subprocess
import sys
import time

import psutil

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from paper_trading.models import PaperPosition

from .services.deployment_manager import stop_all
from .template_engine import TemplateEngine


GENERATED_STRATEGIES_DIR = os.path.join(
    os.path.dirname(__file__),
    "services",
    "generated_strategies"
)


def _slugify(name):

    slug = re.sub(
        r"[^a-zA-Z0-9]+",
        "_",
        (name or "strategy").strip()
    ).strip("_").lower()

    return slug or "strategy"


@api_view(["POST"])
@permission_classes([AllowAny])
def deploy_strategy(request):

    strategy_path = request.data.get("strategy_path")
    python_code = request.data.get("python_code")

    strategy_name = request.data.get(
        "strategy_name",
        "strategy"
    )

    execution_mode = request.data.get(
        "execution_mode",
        "paper"
    ).lower()

    broker = request.data.get(
        "broker",
        "mt5"
    ).lower()

    user_id = request.data.get("user_id", 1)

    # ---- Resolve strategy file ----
    # Case 1: strategy_path is a valid JSON file on disk
    if strategy_path and os.path.isfile(strategy_path):
        with open(strategy_path, "r", encoding="utf-8") as f:
            strategy = json.load(f)

        strategy["execution_mode"] = execution_mode
        strategy["broker"] = broker
        strategy["user_id"] = int(user_id)

        with open(strategy_path, "w", encoding="utf-8") as f:
            json.dump(strategy, f, indent=4)

        print("\nGenerating Broker Template...\n")

        engine = TemplateEngine()
        python_code_generated = engine.generate(strategy)

        os.makedirs(GENERATED_STRATEGIES_DIR, exist_ok=True)

        filename = (
            f"{_slugify(strategy_name)}_"
            f"{int(time.time())}.py"
        )

        python_file = os.path.join(
            GENERATED_STRATEGIES_DIR,
            filename
        )

        with open(python_file, "w", encoding="utf-8") as f:
            f.write(python_code_generated)

    # Case 2: No valid file path but python_code is provided
    elif python_code:
        os.makedirs(GENERATED_STRATEGIES_DIR, exist_ok=True)

        filename = (
            f"{_slugify(strategy_name)}_"
            f"{int(time.time())}.py"
        )

        python_file = os.path.join(
            GENERATED_STRATEGIES_DIR,
            filename
        )

        # Inject execution_mode, broker, user_id into the code header
        header = (
            f"# Auto-deployed strategy\n"
            f"# Broker: {broker}\n"
            f"# Mode: {execution_mode}\n"
            f"# User: {user_id}\n\n"
        )

        with open(python_file, "w", encoding="utf-8") as f:
            f.write(header + python_code)

        print(f"\nWrote python_code to {python_file}\n")

    # Case 3: strategy_path points to a .json file that doesn't exist yet
    # but we have form data — build a minimal strategy JSON and use template
    else:
        # Build a minimal strategy from request data
        strategy = {
            "name": strategy_name,
            "broker": broker,
            "execution_mode": execution_mode,
            "user_id": int(user_id),
            "symbol": request.data.get("symbol", ""),
            "timeframe": request.data.get("timeframe", "1D"),
            "market": request.data.get("market", "Stocks"),
            "quantity": request.data.get("quantity", 1),
            "stop_loss": request.data.get("stop_loss", ""),
            "take_profit": request.data.get("take_profit", ""),
        }

        # If strategy_path was given but file missing, write JSON there
        if strategy_path:
            os.makedirs(os.path.dirname(strategy_path), exist_ok=True)
            with open(strategy_path, "w", encoding="utf-8") as f:
                json.dump(strategy, f, indent=4)
        else:
            # Write to generated dir
            os.makedirs(GENERATED_STRATEGIES_DIR, exist_ok=True)
            json_filename = (
                f"{_slugify(strategy_name)}_"
                f"{int(time.time())}.json"
            )
            strategy_path = os.path.join(
                GENERATED_STRATEGIES_DIR,
                json_filename
            )
            with open(strategy_path, "w", encoding="utf-8") as f:
                json.dump(strategy, f, indent=4)

        print("\nGenerating Broker Template from form data...\n")

        try:
            engine = TemplateEngine()
            python_code_generated = engine.generate(strategy)
        except Exception as e:
            print(f"Template generation failed: {e}")
            return Response(
                {
                    "success": False,
                    "message": f"Template generation failed: {e}"
                },
                status=400
            )

        os.makedirs(GENERATED_STRATEGIES_DIR, exist_ok=True)

        filename = (
            f"{_slugify(strategy_name)}_"
            f"{int(time.time())}.py"
        )

        python_file = os.path.join(
            GENERATED_STRATEGIES_DIR,
            filename
        )

        with open(python_file, "w", encoding="utf-8") as f:
            f.write(python_code_generated)

    # ---- Kill ALL previous strategy runners so old strategies stop executing trades ----
    stop_all()

    # ---- Launch the strategy runner ----
    runner = os.path.join(
        os.path.dirname(__file__),
        "services",
        "run_strategy.py"
    )

    process = subprocess.Popen(
        [
            sys.executable,
            runner,
            python_file
        ],
        cwd=os.path.dirname(
            os.path.dirname(__file__)
        )
    )

    return Response(
        {
            "success": True,
            "message": "Deployment Started",
            "pid": process.pid,
            "execution_mode": execution_mode,
            "python_file": python_file
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def stop_strategy(request):

    stop_all()

    # Kill all background python strategy runner processes
    for process in psutil.process_iter():
        try:
            cmd = " ".join(process.cmdline())
            if ("run_strategy.py" in cmd or "paper_strategy_runner.py" in cmd) and process.pid != os.getpid():
                process.kill()
        except Exception:
            pass

    # Clear all active open positions in database
    try:
        PaperPosition.objects.filter(closed=False).update(closed=True)
    except Exception:
        pass

    return Response(
        {
            "success": True,
            "message": "Strategy deployment and background processes stopped successfully."
        }
    )