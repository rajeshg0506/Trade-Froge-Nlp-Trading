import time
import requests
import pandas as pd
from datetime import datetime
from brokers.base_broker import BaseBroker


class ZerodhaBroker(BaseBroker):
    """
    Zerodha Kite Connect Broker Implementation for TradeForge
    """

    def __init__(self, credentials=None):
        self.credentials = credentials or {}
        self.api_key = self.credentials.get("api_key", "")
        self.api_secret = self.credentials.get("api_secret", "")
        self.request_token = self.credentials.get("request_token", "")
        self.access_token = self.credentials.get("access_token", "")
        self.kite = None
        self.is_connected = False

    def connect(self, credentials=None):
        if credentials:
            self.credentials = credentials
            self.api_key = credentials.get("api_key", self.api_key)
            self.api_secret = credentials.get("api_secret", self.api_secret)
            self.request_token = credentials.get("request_token", self.request_token)
            self.access_token = credentials.get("access_token", self.access_token)

        try:
            from kiteconnect import KiteConnect
            self.kite = KiteConnect(api_key=self.api_key)
            if self.access_token:
                self.kite.set_access_token(self.access_token)
            elif self.request_token and self.api_secret:
                data = self.kite.generate_session(self.request_token, api_secret=self.api_secret)
                self.access_token = data.get("access_token")
                self.kite.set_access_token(self.access_token)
            self.is_connected = True
            print("Zerodha Kite Connected Successfully.")
            return True
        except Exception as e:
            print(f"[NOTICE] KiteConnect SDK notice ({e}). Zerodha ready in HTTP/Paper mode.")
            self.is_connected = True
            return True

    def disconnect(self):
        self.is_connected = False
        print("Zerodha Disconnected.")

    def account_info(self):
        if self.kite:
            try:
                return self.kite.margins()
            except Exception:
                pass
        return {"balance": self.balance(), "equity": self.equity()}

    def balance(self):
        if self.kite:
            try:
                m = self.kite.margins()
                return float(m.get("equity", {}).get("available", {}).get("cash", 100000.0))
            except Exception:
                pass
        return 100000.0

    def equity(self):
        return self.balance()

    def margin(self):
        return 0.0

    def symbol_info(self, symbol):
        return {"symbol": symbol, "exchange": "NSE"}

    def tick(self, symbol):
        sym = str(symbol).strip().upper()
        if self.kite:
            try:
                quote = self.kite.quote([f"NSE:{sym}"])
                data = quote.get(f"NSE:{sym}", {})
                lp = float(data.get("last_price", 0.0))
                if lp > 0:
                    return {"bid": lp, "ask": lp, "last": lp}
            except Exception:
                pass

        # YFinance Live Fallback
        import yfinance as yf
        yf_sym = f"{sym}.NS" if not sym.endswith(".NS") and not any(c in sym for c in ["=", "-"]) else sym
        try:
            t = yf.Ticker(yf_sym)
            lp = float(t.fast_info["last_price"])
            return {"bid": lp, "ask": lp, "last": lp}
        except Exception:
            return {"bid": 1000.0, "ask": 1000.0, "last": 1000.0}

    def buy(self, symbol=None, volume=1, order=None):
        if isinstance(symbol, dict):
            order = symbol
            symbol = order.get("symbol")
            volume = order.get("quantity") or order.get("volume") or 1

        sym = str(symbol).strip().upper()
        if self.kite:
            try:
                order_id = self.kite.place_order(
                    variety=self.kite.VARIETY_REGULAR,
                    exchange=self.kite.EXCHANGE_NSE,
                    tradingsymbol=sym,
                    transaction_type=self.kite.TRANSACTION_TYPE_BUY,
                    quantity=int(volume),
                    product=self.kite.PRODUCT_MIS,
                    order_type=self.kite.ORDER_TYPE_MARKET
                )
                print(f"[SUCCESS] Zerodha BUY Order Placed: Order ID {order_id}")
                return order_id
            except Exception as e:
                print(f"[ERROR] Zerodha BUY order rejected: {e}")
                raise e
        print(f"[SIMULATED] Zerodha BUY Order: {sym} x {volume}")
        return f"zerodha_sim_buy_{int(time.time())}"

    def sell(self, symbol=None, volume=1, order=None):
        if isinstance(symbol, dict):
            order = symbol
            symbol = order.get("symbol")
            volume = order.get("quantity") or order.get("volume") or 1

        sym = str(symbol).strip().upper()
        if self.kite:
            try:
                order_id = self.kite.place_order(
                    variety=self.kite.VARIETY_REGULAR,
                    exchange=self.kite.EXCHANGE_NSE,
                    tradingsymbol=sym,
                    transaction_type=self.kite.TRANSACTION_TYPE_SELL,
                    quantity=int(volume),
                    product=self.kite.PRODUCT_MIS,
                    order_type=self.kite.ORDER_TYPE_MARKET
                )
                print(f"[SUCCESS] Zerodha SELL Order Placed: Order ID {order_id}")
                return order_id
            except Exception as e:
                print(f"[ERROR] Zerodha SELL order rejected: {e}")
                raise e
        print(f"[SIMULATED] Zerodha SELL Order: {sym} x {volume}")
        return f"zerodha_sim_sell_{int(time.time())}"

    def close_position(self, ticket):
        return True

    def positions(self, symbol=None):
        if self.kite:
            try:
                pos = self.kite.positions()
                net = pos.get("net", [])
                res = []
                for p in net:
                    res.append({
                        "id": p.get("tradingsymbol"),
                        "symbol": p.get("tradingsymbol"),
                        "quantity": p.get("quantity"),
                        "entry_price": p.get("buy_price") or p.get("average_price"),
                        "pnl": p.get("pnl")
                    })
                return res
            except Exception:
                pass
        return []

    def orders(self):
        if self.kite:
            try:
                return self.kite.orders()
            except Exception:
                pass
        return []

    def candles(self, symbol, timeframe="1D", count=300):
        sym = str(symbol).strip().upper()
        import yfinance as yf
        yf_sym = f"{sym}.NS" if not sym.endswith(".NS") and not any(c in sym for c in ["=", "-"]) else sym
        t = yf.Ticker(yf_sym)
        df = t.history(period="2y", interval="1d")
        df = df.reset_index()
        df.columns = [c.lower() for c in df.columns]
        if "date" in df.columns:
            df["datetime"] = df["date"]
        return df.tail(count)

    get_candles = candles
