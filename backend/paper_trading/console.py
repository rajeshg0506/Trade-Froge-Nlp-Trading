from datetime import datetime


def _format_price_and_symbol(val, symbol="", market="", broker=""):
    if val is None or val == "":
        return "—"
    try:
        num = float(val)
    except (ValueError, TypeError):
        return str(val)

    sym_upper = str(symbol).upper()
    mkt_lower = str(market).lower()
    brk_lower = str(broker).lower()

    # Currency Symbol ($ for Forex/Crypto/MT5, ₹ for Indian stocks/brokers)
    is_indian = (
        mkt_lower in ["stocks", "equity", "options", "futures"]
        or any(b in brk_lower for b in ["angel", "zerodha", "upstox", "dhan", "fyers", "shoonya"])
        or sym_upper.endswith(".NS")
        or sym_upper.endswith(".BO")
    )
    import sys
    stdout_encoding = getattr(sys.stdout, "encoding", "") or "utf-8"
    try:
        "₹".encode(stdout_encoding)
        curr = "₹" if is_indian else "$"
    except UnicodeEncodeError:
        curr = "Rs." if is_indian else "$"

    # Precision: 5 decimals for Forex/MT5 (e.g. EURUSD 1.15388, SL 1.14000, TP 1.18000), 3 for JPY pairs, 2 for stocks
    is_forex = (
        mkt_lower == "forex"
        or "mt5" in brk_lower
        or "meta" in brk_lower
        or any(pair in sym_upper for pair in ["EURUSD", "GBPUSD", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "USDJPY", "EUR", "GBP"])
    )

    if is_forex:
        if "JPY" in sym_upper:
            price_str = f"{num:.3f}"
        else:
            price_str = f"{num:.5f}"
    else:
        num_str = f"{num:.6f}".rstrip("0").rstrip(".")
        if "." in num_str:
            decimals = len(num_str.split(".")[1])
            if decimals > 2:
                price_str = f"{num:.{min(decimals, 5)}f}"
            else:
                price_str = f"{num:.2f}"
        else:
            price_str = f"{num:.2f}"

    return f"{curr} {price_str}"


class PaperConsole:

    LINE = "=" * 60

    @classmethod
    def _resolve_broker_name(cls, broker_name=None, strategy=None):
        strat_broker = ""
        if isinstance(strategy, dict):
            strat_broker = strategy.get("broker") or strategy.get("brokerKey") or strategy.get("deployment") or ""

        b_raw = str(broker_name or strat_broker or "MT5").upper().strip()
        if "ANGEL" in b_raw:
            return "ANGEL ONE"
        elif "ZERO" in b_raw or "KITE" in b_raw:
            return "ZERODHA"
        elif "UPSTOX" in b_raw:
            return "UPSTOX"
        elif "DHAN" in b_raw:
            return "DHAN"
        elif "FYERS" in b_raw:
            return "FYERS"
        elif "MT" in b_raw or "META" in b_raw:
            return "METATRADER 5"
        return b_raw or "ANGEL ONE"

    @classmethod
    def header(cls, strategy):
        disp_broker = cls._resolve_broker_name(strategy=strategy)

        print("\n" + cls.LINE)
        print("         TRADEFORGE PAPER TRADING")
        print(cls.LINE)

        print(f"Broker        : {disp_broker}")
        print(f"Mode          : PAPER")
        print(f"Strategy      : {strategy.get('name','AI Strategy')}")
        print(f"Symbol        : {strategy.get('symbol')}")
        print(f"Timeframe     : {strategy.get('timeframe')}")

        print(cls.LINE)

    @classmethod
    def market_open(cls):

        print("\n" + cls.LINE)
        print("MARKET STATUS")
        print(cls.LINE)
        print("Status        : OPEN")
        print("Time          :", datetime.now().strftime("%d-%m-%Y %H:%M:%S"))
        print(cls.LINE)

    @classmethod
    def market_closed(cls):

        print("\n" + cls.LINE)
        print("MARKET STATUS")
        print(cls.LINE)
        print("Status        : CLOSED")
        print("Waiting for market...")
        print(cls.LINE)

    @classmethod
    def waiting_signal(cls):

        print("\n" + cls.LINE)
        print("LIVE PAPER POSITION")
        print(cls.LINE)
        print("Status        : No Active Position")
        print("Waiting for BUY / SELL Signal...")
        print(cls.LINE)

    @classmethod
    def buy_signal(cls, price, symbol="", market="", broker=""):
        p_fmt = _format_price_and_symbol(price, symbol, market, broker)
        print("\n" + cls.LINE)
        print("BUY SIGNAL")
        print(cls.LINE)
        print(f"Entry Price   : {p_fmt}")
        print(cls.LINE)

    @classmethod
    def sell_signal(cls, price, symbol="", market="", broker=""):
        p_fmt = _format_price_and_symbol(price, symbol, market, broker)
        print("\n" + cls.LINE)
        print("SELL SIGNAL")
        print(cls.LINE)
        print(f"Entry Price   : {p_fmt}")
        print(cls.LINE)

    @classmethod
    def position(
        cls,
        position,
        current_price,
        pnl,
        pnl_percent,
        sl_distance,
        tp_distance,
        broker_name=None,
        strategy=None
    ):
        disp_broker = cls._resolve_broker_name(broker_name, strategy)
        market = strategy.get("market", "") if strategy else ""
        symbol = getattr(position, "symbol", "")

        entry_fmt = _format_price_and_symbol(position.entry_price, symbol, market, disp_broker)
        curr_fmt = _format_price_and_symbol(current_price, symbol, market, disp_broker)
        sl_fmt = _format_price_and_symbol(position.stop_loss, symbol, market, disp_broker)
        tp_fmt = _format_price_and_symbol(position.take_profit, symbol, market, disp_broker)
        sl_dist_fmt = _format_price_and_symbol(sl_distance, symbol, market, disp_broker)
        tp_dist_fmt = _format_price_and_symbol(tp_distance, symbol, market, disp_broker)

        is_indian = "ANGEL" in disp_broker or "ZERO" in disp_broker or "UPSTOX" in disp_broker or str(market).lower() in ["stocks", "equity", "options", "futures"]
        import sys
        stdout_encoding = getattr(sys.stdout, "encoding", "") or "utf-8"
        try:
            "₹".encode(stdout_encoding)
            curr_sym = "₹" if is_indian else "$"
        except UnicodeEncodeError:
            curr_sym = "Rs." if is_indian else "$"

        print("\n" + cls.LINE)
        print(f"               {disp_broker} LIVE PAPER POSITION")
        print(cls.LINE)

        print(f"Timestamp     : {datetime.now().strftime('%d-%m-%Y %H:%M:%S')}")
        print(f"Broker        : {disp_broker}")
        print(f"Mode          : PAPER TRADING")
        print(f"Symbol        : {position.symbol}")
        print(f"Side          : {position.side.upper()}")
        print(f"Quantity      : {position.quantity}")

        print(f"Entry Price   : {entry_fmt}")
        print(f"Current Price : {curr_fmt}")

        pnl_sign = "+" if pnl >= 0 else ""
        print(f"Unrealized P/L: {pnl_sign}{curr_sym} {pnl:.2f} ({pnl_sign}{pnl_percent:.2f}%)")

        print(f"Stop Loss (SL): {sl_fmt} (Dist: {sl_dist_fmt})")
        print(f"Take Profit   : {tp_fmt} (Dist: {tp_dist_fmt})")

        if pnl > 0:
            print("Position PnL  : PROFIT")
        elif pnl < 0:
            print("Position PnL  : LOSS")
        else:
            print("Position PnL  : BREAKEVEN")

        print("Next Update   : Checking live quote in 60s...")
        print(cls.LINE)

    @classmethod
    def trade_closed(cls, pnl, symbol="", market="", broker=""):
        is_indian = any(b in str(broker).lower() for b in ["angel", "zerodha", "upstox"]) or str(market).lower() in ["stocks", "equity", "options", "futures"]
        curr_sym = "₹" if is_indian else "$"

        print("\n" + cls.LINE)
        print("POSITION CLOSED")
        print(cls.LINE)

        if pnl >= 0:
            print("Result        : PROFIT")
        else:
            print("Result        : LOSS")

        print(f"P/L           : {curr_sym}{pnl:.2f}")

        print(cls.LINE)