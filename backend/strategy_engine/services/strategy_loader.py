import json
from pathlib import Path

from strategy_engine.services.validator import StrategyValidator


class StrategyLoader:

    def __init__(self):

        self.validator = StrategyValidator()

    def load(self, file_path):

        file_path = Path(file_path)

        if not file_path.exists():

            raise FileNotFoundError(file_path)

        with open(file_path, "r", encoding="utf-8") as file:

            strategy = json.load(file)

        valid, errors = self.validator.validate(strategy)

        if not valid:

            raise Exception(
                "Invalid Strategy\n\n" +
                "\n".join(errors)
            )

        return strategy

    def save(self, strategy, output_file):

        output_file = Path(output_file)

        output_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            output_file,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                strategy,
                file,
                indent=4
            )

        return str(output_file)