import time
import pandas as pd


class CandleLoader:

    def __init__(self, broker):
        self.broker = broker
        self.last_candle_time = None

        # Cache
        self.cached_candles = None
        self.last_fetch_time = 0

    def load(self, symbol, timeframe, count=300):
        try:
            candles = self.broker.get_candles(
                symbol=symbol,
                timeframe=timeframe,
                count=count
            )

            if candles is None or candles.empty:
                return self.cached_candles

            self.cached_candles = candles
            self.last_fetch_time = time.time()
            return candles

        except Exception as e:
            print("Candle Loader Error:", e)
            return self.cached_candles

    def has_new_candle(self, candles):

        if candles is None or candles.empty:
            return False

        latest = candles.iloc[-1]["datetime"]

        print("=" * 60)
        print("LAST STORED :", self.last_candle_time)
        print("LATEST      :", latest)
        print("ROWS        :", len(candles))
        print("=" * 60)

        if self.last_candle_time is None:
            self.last_candle_time = latest
            print("First candle received")
            return True

        if latest != self.last_candle_time:
            self.last_candle_time = latest
            print("NEW CANDLE FOUND")
            return True

        print("NO NEW CANDLE")
        return False