import sqlite3
from pathlib import Path


class MarketDatabase:

    def __init__(self):

        db_folder = Path(__file__).resolve().parent / "data"
        db_folder.mkdir(exist_ok=True)

        self.db_path = db_folder / "market_data.db"

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row

        self.create_tables()

    def create_tables(self):

        cursor = self.connection.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS candles (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            symbol TEXT NOT NULL,
            exchange TEXT NOT NULL,
            interval TEXT NOT NULL,

            datetime TEXT NOT NULL,

            open REAL,
            high REAL,
            low REAL,
            close REAL,

            volume REAL
        )
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_candles
        ON candles(symbol, interval, datetime)
        """)

        self.connection.commit()

    def execute(self, query, params=()):

        cursor = self.connection.cursor()

        cursor.execute(query, params)

        self.connection.commit()

        return cursor

    def fetchall(self, query, params=()):

        cursor = self.connection.cursor()

        cursor.execute(query, params)

        return cursor.fetchall()

    def fetchone(self, query, params=()):

        cursor = self.connection.cursor()

        cursor.execute(query, params)

        return cursor.fetchone()

    def close(self):

        self.connection.close()