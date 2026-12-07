from pathlib import Path
import json
import re


class AIExporter:

    def __init__(self):

        self.base = Path("generated")

        self.strategy_folder = self.base / "strategies"

        self.export_folder = self.base / "exports"

        self.strategy_folder.mkdir(
            parents=True,
            exist_ok=True
        )

        self.export_folder.mkdir(
            parents=True,
            exist_ok=True
        )

    # --------------------------------------------------

    def export(
        self,
        parsed_data,
        deployment_target
    ):

        deployment_target = (
            deployment_target
            .strip()
            .lower()
            .replace(" ", "")
        )

        aliases = {

            "metatrader": "mt5",
            "metatrader5": "mt5",

            "zerodhakite": "zerodha",
            "zerodhakiteconnect": "zerodha",
            "kiteconnect": "zerodha",

            "angel one": "angelone",
            "angelonesmartapi": "angelone",
            "smartapi": "angelone",

            "upstoxapi": "upstox",

            "pine": "tradingview",
            "pinescript": "tradingview",

        }

        deployment_target = aliases.get(
            deployment_target,
            deployment_target
        )

        # TradingView still exports Pine

        if deployment_target == "tradingview":

            return self._export_pine(
                parsed_data["pine"]
            )

        # Every broker now exports only strategy JSON

        return self._export_strategy(
            parsed_data
        )

    # --------------------------------------------------

    def _export_strategy(
        self,
        data
    ):

        strategy = data["strategy"]

        filename = self._safe_filename(
            strategy["name"]
        )

        json_file = (
            self.strategy_folder /
            f"{filename}.json"
        )

        with open(
            json_file,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                strategy,
                f,
                indent=4
            )

        return {

            "strategy_file": str(json_file)

        }

    # --------------------------------------------------

    def _export_pine(
        self,
        pine
    ):

        file = (
            self.export_folder /
            "strategy.pine"
        )

        with open(
            file,
            "w",
            encoding="utf-8"
        ) as f:

            f.write(
                pine
            )

        return {

            "export_file": str(file)

        }

    # --------------------------------------------------

    def _safe_filename(
        self,
        name
    ):

        name = re.sub(
            r"[^A-Za-z0-9_-]+",
            "_",
            name
        )

        return name.strip("_")