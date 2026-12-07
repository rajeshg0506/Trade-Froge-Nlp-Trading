import json
from datetime import datetime, timedelta
from pathlib import Path

import yfinance as yf
import pandas as pd
import requests

from brokers.broker_factory import BrokerFactory
from config.debug import DEBUG
from .cache import MarketDataCache


class MarketDataService:

    def __init__(self):

        self.broker = BrokerFactory.create("angelone")

        self.cache = MarketDataCache()

        self.data_file = (
            Path(__file__).resolve().parent.parent
            / "data"
            / "instruments.json"
        )

    def _map_interval(self, interval):

        mapping = {
            "ONE_MINUTE": "1m",
            "THREE_MINUTE": "2m",
            "FIVE_MINUTE": "5m",
            "FIFTEEN_MINUTE": "15m",
            "THIRTY_MINUTE": "30m",
            "ONE_HOUR": "60m",
            "ONE_DAY": "1d",
        }

        return mapping.get(interval, "1d")

    # ==========================================================
    # Instrument Master
    # ==========================================================

    def download_instruments(self):
        """
        Download Angel One Instrument Master.
        """

        url = (
            "https://margincalculator.angelbroking.com/"
            "OpenAPI_File/files/OpenAPIScripMaster.json"
        )

        response = requests.get(url, timeout=30)
        response.raise_for_status()

        instruments = response.json()

        self.data_file.parent.mkdir(parents=True, exist_ok=True)

        with open(self.data_file, "w", encoding="utf-8") as file:
            json.dump(instruments, file)

        return len(instruments)

    # ==========================================================
    # Search
    # ==========================================================

    def search_symbol(self, symbol):

        with open(self.data_file, "r", encoding="utf-8") as file:
            instruments = json.load(file)

        symbol = symbol.upper()

        results = []

        for instrument in instruments:

            trading_symbol = instrument.get("symbol", "").upper()

            if symbol in trading_symbol:

                results.append(
                    {
                        "symbol": instrument.get("symbol"),
                        "name": instrument.get("name"),
                        "exchange": instrument.get("exch_seg"),
                        "token": instrument.get("token"),
                        "instrumenttype": instrument.get("instrumenttype"),
                    }
                )

        return results

    # ==========================================================
    # Search NSE Equity
    # ==========================================================

    def search_equity(self, symbol):

        with open(self.data_file, "r", encoding="utf-8") as file:
            instruments = json.load(file)

        symbol = symbol.upper()

        for instrument in instruments:

            if (
                instrument.get("exch_seg") == "NSE"
                and instrument.get("symbol", "").upper() == f"{symbol}-EQ"
            ):

                return {
                    "symbol": instrument.get("symbol"),
                    "name": instrument.get("name"),
                    "exchange": instrument.get("exch_seg"),
                    "token": instrument.get("token"),
                }

        return None

    # ==========================================================
    # LTP
    # ==========================================================

    def get_ltp(self, symbol):

        stock = self.search_equity(symbol)

        if stock is None:
            raise Exception(f"{symbol} not found.")

        return self.broker.get_ltp(
            exchange=stock["exchange"],
            tradingsymbol=stock["symbol"],
            symboltoken=stock["token"],
        )

    # ==========================================================
    # Historical Data
    # ==========================================================

    def get_historical_data(
        self,
        symbol,
        interval="ONE_DAY",
        days=365,
    ):
        """
        Return historical candles.

        Flow:
            1. Check SQLite cache
            2. Download if missing
            3. Save to cache
            4. Return DataFrame
        """

        stock = self.search_equity(symbol)

        if stock is None:
            raise Exception(f"{symbol} not found.")

        # ------------------------------------------------------
        # Check Cache
        # ------------------------------------------------------

        cached = self.cache.load_candles(
            symbol=symbol,
            exchange=stock["exchange"],
            interval=interval,
        )

        if cached is not None and not cached.empty:

            print(f"Loaded {symbol} from cache")

            return cached

        print(f"{symbol} not found in cache.")
        print("Downloading from Angel One...")

        # ------------------------------------------------------
        # Download
        # ------------------------------------------------------

        ticker = f"{symbol}.NS"
        yf_interval = self._map_interval(interval)

        df = yf.download(
            ticker,
            period=f"{days}d",
            interval=yf_interval,
            progress=False,
            auto_adjust=False,
        )

        if df.empty:
            raise Exception(f"No data found for {symbol}")

        # Convert MultiIndex columns to single level
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        # Reset index
        df = df.reset_index()

        # Rename columns
        df.rename(
            columns={
                "Date": "datetime",
                "Datetime": "datetime",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            },
            inplace=True,
        )

        # Keep only required columns
        df = df[
            [
                "datetime",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ]
        ]

        # Convert datetime to string
        df["datetime"] = df["datetime"].astype(str)

        if DEBUG:
            print(df.head())
            print(df.columns)
            print(type(df.columns))

        # ------------------------------------------------------
        # Save Cache
        # ------------------------------------------------------

        self.cache.save_candles(
            symbol=symbol,
            exchange=stock["exchange"],
            interval=interval,
            dataframe=df,
        )

        print(f"{symbol} saved to cache.")

        return df