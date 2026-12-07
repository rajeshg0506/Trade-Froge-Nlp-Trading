import pandas as pd

from .database import MarketDatabase


class MarketDataCache:

    def __init__(self):
        self.db = MarketDatabase()

    # -------------------------------------------------------
    # Check if candles exist
    # -------------------------------------------------------

    def has_data(
        self,
        symbol,
        exchange,
        interval,
    ):

        row = self.db.fetchone(
            """
            SELECT COUNT(*) AS count
            FROM candles
            WHERE symbol=?
            AND exchange=?
            AND interval=?
            """,
            (
                symbol,
                exchange,
                interval,
            ),
        )

        return row["count"] > 0

    # -------------------------------------------------------
    # Save candles
    # -------------------------------------------------------

    def save_candles(
        self,
        symbol,
        exchange,
        interval,
        dataframe,
    ):

        cursor = self.db.connection.cursor()

        for row in dataframe.to_dict("records"):

            cursor.execute(
                """
                INSERT OR REPLACE INTO candles(

                    symbol,
                    exchange,
                    interval,
                    datetime,

                    open,
                    high,
                    low,
                    close,

                    volume

                )

                VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    symbol,
                    exchange,
                    interval,

                    row.get("datetime"),

                    row.get("open"),
                    row.get("high"),
                    row.get("low"),
                    row.get("close"),

                    row.get("volume"),
                ),
            )

        self.db.connection.commit()

    # -------------------------------------------------------
    # Load candles
    # -------------------------------------------------------

    def load_candles(
        self,
        symbol,
        exchange,
        interval,
    ):

        rows = self.db.fetchall(
            """
            SELECT
                datetime,
                open,
                high,
                low,
                close,
                volume

            FROM candles

            WHERE symbol=?
            AND exchange=?
            AND interval=?

            ORDER BY datetime
            """,
            (
                symbol,
                exchange,
                interval,
            ),
        )

        if not rows:
            return None

        df = pd.DataFrame(
            rows,
            columns=[
                "datetime",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ],
        )

        df["datetime"] = pd.to_datetime(df["datetime"])

        return df