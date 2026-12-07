try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None
import pandas as pd


def _to_dict(obj):
    """
    Recursively converts MT5 namedtuple, tuple, list, or C-structure objects
    into pure Python primitive types (dict, list, int, float, str, bool).

    IMPORTANT: _asdict check MUST come before the tuple/list check because
    MT5 named tuples (Tick, AccountInfo, SymbolInfo, TradePosition, etc.)
    inherit from tuple. Without this order, they get converted to plain
    lists instead of dicts, causing 'list indices must be integers' errors.
    """
    if obj is None:
        return None
    if isinstance(obj, dict):
        return {k: _to_dict(v) for k, v in obj.items()}
    # Named tuples MUST be checked before plain tuple/list
    if hasattr(obj, "_asdict"):
        return _to_dict(obj._asdict())
    if isinstance(obj, (list, tuple)):
        return [_to_dict(item) for item in obj]
    return obj


class MT5Broker:

    def __init__(self):
        self.broker_name = "mt5"
        self.display_name = "MetaTrader 5"
        self.connected = False
        self.login = None
        self.password = None
        self.server = None

    # --------------------------------------------------
    # CONNECTION
    # --------------------------------------------------

    def connect(self, credentials=None):
        if mt5 is None:
            raise RuntimeError("MetaTrader5 is only supported on Windows.")

        if credentials is None:
            credentials = {}

        login = credentials.get("login")
        password = credentials.get("password")
        server = credentials.get("server")

        if not mt5.initialize():
            raise Exception(f"MT5 Initialize Failed: {mt5.last_error()}")

        if login and password and server:
            self.login = int(login)
            self.password = str(password)
            self.server = str(server)

            authorized = mt5.login(
                login=self.login,
                password=self.password,
                server=self.server
            )

            if not authorized:
                raise Exception(f"MT5 Login Failed: {mt5.last_error()}")

        self.connected = True
        return self.account_info()

    def disconnect(self):
        if mt5 is not None:
            mt5.shutdown()
        self.connected = False

    # --------------------------------------------------
    # ACCOUNT & MARKET INFO
    # --------------------------------------------------

    def account_info(self):
        if mt5 is None:
            raise RuntimeError("MetaTrader5 is only supported on Windows.")
        info = mt5.account_info()
        if info is None:
            raise Exception(f"Unable to fetch account info: {mt5.last_error()}")
        return _to_dict(info)

    def get_account_info(self):
        return self.account_info()

    def balance(self):
        info = self.account_info()
        return float(info.get("balance", 0.0))

    def get_balance(self):
        return self.balance()

    def equity(self):
        info = self.account_info()
        return float(info.get("equity", 0.0))

    def get_equity(self):
        return self.equity()

    def margin(self):
        info = self.account_info()
        return float(info.get("margin", 0.0))

    def get_margin(self):
        return self.margin()

    # --------------------------------------------------
    # POSITIONS & ORDERS
    # --------------------------------------------------

    def positions(self, symbol=None):
        if not self.connected:
            try:
                mt5.initialize()
                self.connected = True
            except Exception:
                pass
        else:
            try:
                mt5.initialize()
            except Exception:
                pass

        raw_pos = mt5.positions_get()
        if not raw_pos and symbol:
            raw_pos = mt5.positions_get(symbol=symbol)

        if raw_pos is None:
            return []

        result = []
        for pos in raw_pos:
            pos_dict = _to_dict(pos)
            pos_sym = str(pos_dict.get("symbol", "")).upper()
            if symbol and symbol.upper() not in pos_sym and pos_sym not in symbol.upper():
                continue

            pos_type = int(pos_dict.get("type", 0))
            side = "SELL" if pos_type == 1 else "BUY"

            entry_price = float(pos_dict.get("price_open", 0))
            current_price = float(pos_dict.get("price_current", 0))
            profit_val = float(pos_dict.get("profit", 0))
            volume_val = float(pos_dict.get("volume", 0))

            pos_dict["side"] = side
            pos_dict["type"] = pos_type
            pos_dict["entry_price"] = entry_price
            pos_dict["price_open"] = entry_price
            pos_dict["current_price"] = current_price
            pos_dict["price_current"] = current_price
            pos_dict["pnl"] = round(profit_val, 2)
            pos_dict["profit"] = round(profit_val, 2)
            pos_dict["quantity"] = volume_val
            pos_dict["volume"] = volume_val
            raw_sl = pos_dict.get("sl", None)
            raw_tp = pos_dict.get("tp", None)
            pos_dict["stop_loss"] = float(raw_sl) if raw_sl is not None else None
            pos_dict["take_profit"] = float(raw_tp) if raw_tp is not None else None
            pos_dict["sl"] = pos_dict["stop_loss"]
            pos_dict["tp"] = pos_dict["take_profit"]
            result.append(pos_dict)

        return result

    def get_positions(self, symbol=None):
        return self.positions(symbol)

    def orders(self, symbol=None):
        if symbol:
            raw_orders = mt5.orders_get(symbol=symbol)
        else:
            raw_orders = mt5.orders_get()

        if raw_orders is None:
            return []

        return [_to_dict(o) for o in raw_orders]

    def get_orders(self, symbol=None):
        return self.orders(symbol)

    def history(self, date_from=None, date_to=None, group=None):
        if date_from is not None and date_to is not None:
            deals = mt5.history_deals_get(date_from, date_to, group=group or "")
        else:
            deals = mt5.history_deals_get()

        if deals is None:
            return []

        return [_to_dict(d) for d in deals]

    def get_history(self, date_from=None, date_to=None, group=None):
        return self.history(date_from, date_to, group)

    def terminal_info(self):
        info = mt5.terminal_info()
        if info is None:
            return {}
        return _to_dict(info)

    def version(self):
        return mt5.version()

    # --------------------------------------------------
    # SYMBOLS & TICKS
    # --------------------------------------------------

    def symbol_info(self, symbol):
        info = mt5.symbol_info(symbol)
        if info is None:
            raise Exception(f"Symbol '{symbol}' not found: {mt5.last_error()}")
        return _to_dict(info)

    def get_symbol_info(self, symbol):
        return self.symbol_info(symbol)

    def symbols(self):
        syms = mt5.symbols_get()
        if syms is None:
            return []
        return [_to_dict(s) for s in syms]

    def tick(self, symbol):
        t = mt5.symbol_info_tick(symbol)
        if t is None:
            raise Exception(f"Unable to fetch tick for '{symbol}': {mt5.last_error()}")
        return _to_dict(t)

    def get_tick(self, symbol):
        return self.tick(symbol)

    # --------------------------------------------------
    # CANDLES
    # --------------------------------------------------

    def get_candles(self, symbol, timeframe, count=300):
        if not self.connected:
            try:
                mt5.initialize()
                self.connected = True
            except Exception:
                pass

        timeframe_map = {
            "M1": mt5.TIMEFRAME_M1,
            "1M": mt5.TIMEFRAME_M1,
            "M5": mt5.TIMEFRAME_M5,
            "5M": mt5.TIMEFRAME_M5,
            "M15": mt5.TIMEFRAME_M15,
            "15M": mt5.TIMEFRAME_M15,
            "M30": mt5.TIMEFRAME_M30,
            "30M": mt5.TIMEFRAME_M30,
            "H1": mt5.TIMEFRAME_H1,
            "1H": mt5.TIMEFRAME_H1,
            "H4": mt5.TIMEFRAME_H4,
            "4H": mt5.TIMEFRAME_H4,
            "D1": mt5.TIMEFRAME_D1,
            "1D": mt5.TIMEFRAME_D1,
        }

        tf = timeframe_map.get(str(timeframe).upper())
        if tf is None:
            print(f"[WARN] Unsupported timeframe: {timeframe}")
            return pd.DataFrame()

        # Ensure symbol is selected in MT5 Market Watch
        if not self._ensure_symbol(symbol):
            print(f"\n" + "=" * 60)
            print(f"[WARN] SYMBOL NOT AVAILABLE IN MT5: '{symbol}'")
            print("=" * 60)
            print(f"  MT5 connects to Forex/Crypto brokers (symbols: XAUUSD, EURUSD, GBPUSD).")
            print(f"  Indian stocks (RELIANCE, TCS, INFY) must be deployed using ANGEL ONE or ZERODHA.")
            print("=" * 60 + "\n")
            return pd.DataFrame()

        try:
            rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        except Exception as e:
            print(f"[WARN] MT5 copy_rates_from_pos exception for {symbol}: {e}")
            return pd.DataFrame()

        if rates is None or len(rates) == 0:
            print(f"[WARN] Failed to copy rates for {symbol} from MT5 terminal: {mt5.last_error()}")
            return pd.DataFrame()

        df = pd.DataFrame(rates)
        if df.empty:
            return df

        df.rename(
            columns={
                "time": "datetime",
                "tick_volume": "volume"
            },
            inplace=True
        )

        if "volume" not in df.columns:
            df["volume"] = df.get("real_volume", 0)

        df["datetime"] = pd.to_datetime(df["datetime"], unit="s")
        return df

    def candles(self, symbol, timeframe, count=300):
        return self.get_candles(symbol, timeframe, count)

    # --------------------------------------------------
    # ORDER PLACEMENT & POSITION CLOSING
    # --------------------------------------------------

    def _get_filling_type(self, symbol):
        info = mt5.symbol_info(symbol)
        if info is None:
            return mt5.ORDER_FILLING_IOC
        filling_mode = getattr(info, "filling_mode", 0)
        if filling_mode & 1:
            return mt5.ORDER_FILLING_FOK
        elif filling_mode & 2:
            return mt5.ORDER_FILLING_IOC
        elif filling_mode & 4:
            return mt5.ORDER_FILLING_RETURN
        return mt5.ORDER_FILLING_IOC

    def _ensure_symbol(self, symbol):
        """Ensure symbol is selected and visible in Market Watch."""
        info = mt5.symbol_info(symbol)
        if info is None:
            print(f"  [FAIL] Symbol '{symbol}' not found")
            return False
        if not info.visible:
            print(f"  [WARN] Symbol '{symbol}' not visible, selecting...")
            if not mt5.symbol_select(symbol, True):
                print(f"  [FAIL] Failed to select symbol '{symbol}'")
                return False
            print(f"  [OK] Symbol '{symbol}' selected")
        else:
            print(f"  [OK] Symbol '{symbol}' visible")
        return True

    def _validate_and_send(self, order, order_type_str):
        """
        Full pre-trade validation + order send with auto filling mode fallback.
        order_type_str: 'BUY' or 'SELL'
        """
        # --- Extract order params ---
        symbol = order.symbol if hasattr(order, "symbol") else order.get("symbol")
        quantity = float(order.quantity if hasattr(order, "quantity") else order.get("quantity", 0.01))
        stop_loss = float(order.stop_loss if hasattr(order, "stop_loss") else order.get("stop_loss", 0.0))
        take_profit = float(order.take_profit if hasattr(order, "take_profit") else order.get("take_profit", 0.0))
        comment = str(order.comment if hasattr(order, "comment") else order.get("comment", f"TradeForge {order_type_str}"))
        magic = int(order.magic if hasattr(order, "magic") else order.get("magic", 123456))

        print()
        print("=" * 60)
        print(f"  MT5 ORDER EXECUTION — {order_type_str}")
        print("=" * 60)

        # --- 1. Broker connected ---
        if not self.connected:
            print("  ✗ Broker not connected")
            raise Exception("Broker not connected")
        print("  [OK] Broker connected")

        # --- 2. Symbol exists & visible ---
        if not self._ensure_symbol(symbol):
            raise Exception(f"Symbol '{symbol}' not available")

        # --- 3. Symbol info ---
        sym_info = _to_dict(mt5.symbol_info(symbol))
        print(f"  [OK] Symbol info loaded")
        print(f"    Point         : {sym_info.get('point')}")
        print(f"    Volume Min    : {sym_info.get('volume_min')}")
        print(f"    Volume Max    : {sym_info.get('volume_max')}")
        print(f"    Volume Step   : {sym_info.get('volume_step')}")
        print(f"    Trade Mode    : {sym_info.get('trade_mode')}")

        # --- 4. Tick available ---
        t = self.tick(symbol)
        ask_price = float(t["ask"])
        bid_price = float(t["bid"])
        spread = round(ask_price - bid_price, 6)
        print(f"  [OK] Tick received")
        print(f"    Ask           : {ask_price}")
        print(f"    Bid           : {bid_price}")
        print(f"    Spread        : {spread}")

        # --- 5. Choose entry price ---
        if order_type_str == "BUY":
            entry_price = ask_price
            mt5_order_type = mt5.ORDER_TYPE_BUY
        else:
            entry_price = bid_price
            mt5_order_type = mt5.ORDER_TYPE_SELL

        # --- 6. Lot size validation ---
        vol_min = float(sym_info.get("volume_min", 0.01))
        vol_max = float(sym_info.get("volume_max", 100.0))
        vol_step = float(sym_info.get("volume_step", 0.01))
        if quantity < vol_min:
            print(f"  [WARN] Lot {quantity} < min {vol_min}, adjusting to {vol_min}")
            quantity = vol_min
        if quantity > vol_max:
            print(f"  [WARN] Lot {quantity} > max {vol_max}, adjusting to {vol_max}")
            quantity = vol_max
        if vol_step > 0:
            quantity = round(round(quantity / vol_step) * vol_step, 8)
        print(f"  [OK] Lot size valid : {quantity}")

        # --- 7. SL / TP ---
        print(f"  [OK] Stop Loss      : {stop_loss}")
        print(f"  [OK] Take Profit    : {take_profit}")

        # --- 8. Filling mode ---
        filling = self._get_filling_type(symbol)
        filling_names = {
            mt5.ORDER_FILLING_FOK: "FOK",
            mt5.ORDER_FILLING_IOC: "IOC",
            mt5.ORDER_FILLING_RETURN: "RETURN",
        }
        print(f"  [OK] Filling mode   : {filling_names.get(filling, filling)}")

        # --- 9. Build request ---
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": quantity,
            "type": mt5_order_type,
            "price": entry_price,
            "sl": stop_loss,
            "tp": take_profit,
            "deviation": 20,
            "magic": magic,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling,
        }

        print()
        print("  [OK] Request created:")
        for k, v in request.items():
            print(f"    {k:15s}: {v}")
        print()

        # --- 10. Send order with filling mode fallback ---
        filling_modes = [
            (mt5.ORDER_FILLING_FOK, "FOK"),
            (mt5.ORDER_FILLING_IOC, "IOC"),
            (mt5.ORDER_FILLING_RETURN, "RETURN"),
        ]

        # Try preferred filling first, then fallback to others
        preferred = [(filling, filling_names.get(filling, str(filling)))]
        fallbacks = [(f, n) for f, n in filling_modes if f != filling]
        attempts = preferred + fallbacks

        result = None
        for fill_mode, fill_name in attempts:
            request["type_filling"] = fill_mode
            print(f"  -> Sending order (filling: {fill_name})...")
            result = mt5.order_send(request)

            if result is None:
                err = mt5.last_error()
                print(f"  [FAIL] order_send() returned None")
                print(f"    mt5.last_error(): {err}")
                continue

            result_dict = _to_dict(result)
            retcode = result_dict.get("retcode")

            if retcode == mt5.TRADE_RETCODE_DONE:
                print()
                print("  " + "=" * 56)
                print(f"  [OK] ORDER SENT SUCCESSFULLY")
                print("  " + "=" * 56)
                print(f"    Retcode  : {retcode}")
                print(f"    Comment  : {result_dict.get('comment')}")
                print(f"    Order    : {result_dict.get('order')}")
                print(f"    Deal     : {result_dict.get('deal')}")
                print(f"    Price    : {result_dict.get('price')}")
                print(f"    Volume   : {result_dict.get('volume')}")
                print("  " + "=" * 56)
                return result_dict

            # If invalid filling, try next
            if retcode == mt5.TRADE_RETCODE_INVALID_FILL:
                print(f"  [WARN] Filling {fill_name} rejected (retcode={retcode}), trying next...")
                continue

            # Other failure — don't retry
            print()
            print("  " + "=" * 56)
            print(f"  [FAIL] ORDER FAILED")
            print("  " + "=" * 56)
            print(f"    Retcode  : {retcode}")
            print(f"    Comment  : {result_dict.get('comment')}")
            print(f"    Order    : {result_dict.get('order')}")
            print(f"    Deal     : {result_dict.get('deal')}")
            print(f"    Request  : {result_dict.get('request')}")
            err = mt5.last_error()
            print(f"    Last Err : {err}")
            print("  " + "=" * 56)
            return result_dict

        # All filling modes failed
        raise Exception(f"Order send failed after trying all filling modes. Last error: {mt5.last_error()}")

    def buy(self, order):
        return self._validate_and_send(order, "BUY")

    def sell(self, order):
        return self._validate_and_send(order, "SELL")

    def buy_order(self, order):
        return self.buy(order)

    def place_buy(self, order):
        return self.buy(order)

    def sell_order(self, order):
        return self.sell(order)

    def place_sell(self, order):
        return self.sell(order)

    def close_position(self, target):
        """
        Closes an open MT5 position.
        `target` can be:
        - a ticket integer (e.g. 123456)
        - a symbol string (e.g. "EURUSD")
        - a position dict (e.g. {"ticket": 123456, "symbol": "EURUSD", "type": 0, "volume": 0.1})
        """
        ticket = None
        symbol = None
        pos_type = None
        volume = None

        if isinstance(target, dict):
            ticket = target.get("ticket")
            symbol = target.get("symbol")
            pos_type = target.get("type")
            volume = target.get("volume")
        elif isinstance(target, int):
            ticket = target
        elif isinstance(target, str):
            symbol = target
        elif hasattr(target, "ticket"):
            ticket = getattr(target, "ticket")
            symbol = getattr(target, "symbol", None)
            pos_type = getattr(target, "type", None)
            volume = getattr(target, "volume", None)

        open_positions = []
        if ticket is not None:
            raw = mt5.positions_get(ticket=ticket)
            if raw:
                open_positions = [_to_dict(p) for p in raw]
        elif symbol is not None:
            open_positions = self.positions(symbol=symbol)

        if not open_positions:
            print(f"No position found to close for target: {target}")
            return {"retcode": -1, "comment": "No position found"}

        pos_dict = open_positions[0]
        ticket = pos_dict["ticket"]
        symbol = pos_dict["symbol"]
        pos_type = pos_dict["type"]  # 0 = BUY, 1 = SELL
        volume = pos_dict["volume"]

        t = self.tick(symbol)
        if pos_type == 0:  # BUY position -> close with SELL at BID
            close_order_type = mt5.ORDER_TYPE_SELL
            close_price = float(t["bid"])
        else:  # SELL position -> close with BUY at ASK
            close_order_type = mt5.ORDER_TYPE_BUY
            close_price = float(t["ask"])

        filling = self._get_filling_type(symbol)

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(volume),
            "type": close_order_type,
            "position": int(ticket),
            "price": close_price,
            "deviation": 20,
            "magic": pos_dict.get("magic", 123456),
            "comment": f"Close Position {ticket}",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling,
        }

        result = mt5.order_send(request)
        if result is None:
            raise Exception(f"Failed to send close position order for ticket {ticket}: {mt5.last_error()}")

        result_dict = _to_dict(result)
        return result_dict

    def close_order(self, ticket):
        return self.close_position(ticket)
