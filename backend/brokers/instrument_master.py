import json
import os


class InstrumentMaster:

    def __init__(self):

        self.instruments = {}

        file_path = os.path.join(
            os.path.dirname(__file__),
            "OpenAPIScripMaster.json"
        )

        print("Loading Angel One Instrument Master...")

        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        print(f"Loaded {len(data)} instruments")

        for item in data:

            symbol = item.get("symbol", "").upper()

            if symbol:
                self.instruments[symbol] = item

    # --------------------------------------------------

    def get(self, symbol):
        symbol = str(symbol).upper().strip()

        candidates = []

        # 1. Exact match
        if symbol in self.instruments:
            candidates.append(self.instruments[symbol])

        # 2. Try -EQ suffix
        eq = symbol + "-EQ"
        if eq in self.instruments:
            candidates.append(self.instruments[eq])

        # 3. Try Futures contract search if FUT in symbol or requested
        clean_sym = symbol.replace("-FUT", "").replace("FUT", "").strip()
        for item in self.instruments.values():
            item_sym = item.get("symbol", "").upper()
            if clean_sym and item.get("name", "").upper() == clean_sym and "FUT" in item_sym and item.get("exch_seg") == "NFO":
                candidates.append(item)
                break

        # 4. Search by company name
        for item in self.instruments.values():
            if item.get("name", "").upper() == symbol:
                candidates.append(item)

        # Prefer NFO for Futures/Options, then NSE
        for item in candidates:
            if item.get("exch_seg") in ("NFO", "NSE"):
                return item

        if candidates:
            return candidates[0]

        return None