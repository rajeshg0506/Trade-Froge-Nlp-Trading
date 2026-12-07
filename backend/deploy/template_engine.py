from pathlib import Path
import json
import importlib


class TemplateEngine:

    def __init__(self):

        self.template_folder = Path(__file__).parent / "templates"

    # ------------------------------------------------------

    def generate(self, strategy_json):

        if isinstance(strategy_json, str):

            with open(strategy_json, "r", encoding="utf-8") as f:

                strategy = json.load(f)

        else:

            strategy = strategy_json

        broker = (
            strategy
            .get("broker", "mt5")
            .strip()
            .lower()
            .replace(" ", "")
        )

        module_name = broker

        try:

            module = importlib.import_module(
                f"deploy.templates.{module_name}"
            )

        except Exception:

            raise Exception(
                f"No template found for broker '{broker}'"
            )

        return module.generate(strategy)