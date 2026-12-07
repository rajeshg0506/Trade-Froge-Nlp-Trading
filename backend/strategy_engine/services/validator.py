class StrategyValidator:

    REQUIRED_FIELDS = [
        "strategy_name",
        "market",
        "broker",
        "symbol",
        "timeframe",
        "risk",
        "entry",
        "exit"
    ]

    def validate(self, strategy):

        errors = []

        # ------------------------
        # Required fields
        # ------------------------

        for field in self.REQUIRED_FIELDS:

            if field not in strategy:

                errors.append(f"Missing field: {field}")

        if errors:
            return False, errors

        # ------------------------
        # Entry
        # ------------------------

        if "buy" not in strategy["entry"]:
            errors.append("entry.buy missing")

        if "sell" not in strategy["entry"]:
            errors.append("entry.sell missing")

        if not isinstance(strategy["entry"]["buy"], list):
            errors.append("entry.buy must be a list")

        if not isinstance(strategy["entry"]["sell"], list):
            errors.append("entry.sell must be a list")

        # ------------------------
        # Exit
        # ------------------------

        if "buy" not in strategy["exit"]:
            errors.append("exit.buy missing")

        if "sell" not in strategy["exit"]:
            errors.append("exit.sell missing")

        if not isinstance(strategy["exit"]["buy"], list):
            errors.append("exit.buy must be a list")

        if not isinstance(strategy["exit"]["sell"], list):
            errors.append("exit.sell must be a list")

        # ------------------------
        # Risk
        # ------------------------

        risk = strategy["risk"]

        required_risk = [

            "risk_percent",

            "stop_loss",

            "take_profit"

        ]

        for field in required_risk:

            if field not in risk:

                errors.append(f"risk.{field} missing")

        # ------------------------
        # Numeric checks
        # ------------------------

        try:

            float(risk["risk_percent"])

        except Exception:

            errors.append("risk_percent must be numeric")

        try:

            float(risk["stop_loss"])

        except Exception:

            errors.append("stop_loss must be numeric")

        try:

            float(risk["take_profit"])

        except Exception:

            errors.append("take_profit must be numeric")

        # ------------------------
        # Indicator validation
        # ------------------------

        for side in ["buy", "sell"]:

            for rule in strategy["entry"][side]:

                if "indicator" not in rule:

                    errors.append(
                        f"{side} rule missing indicator"
                    )

                if "operator" not in rule:

                    errors.append(
                        f"{side} rule missing operator"
                    )

        if errors:

            return False, errors

        return True, []