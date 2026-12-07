import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time

# Initialize MT5 connection
if not mt5.initialize():
    raise RuntimeError(f"MT5 initialization failed, error code = {mt5.last_error()}")

symbol = "XAUUSD"
timeframe = mt5.TIMEFRAME_D1
lot_size_percent = 0.01  # 1% of account equity per trade
risk_percent = 1  # 1% risk per trade

# Helper functions

def get_candles(sym, tf, n=500):
    rates = mt5.copy_rates_from_pos(sym, tf, 0, n)
    if rates is None or len(rates) == 0:
        raise RuntimeError("Failed to retrieve candle data")
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

def calculate_ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

def get_account_info():
    info = mt5.account_info()
    if info is None:
        raise RuntimeError("Unable to get account info")
    return info

def compute_lot_size(equity, risk_percent, stop_loss_pips, price):
    # Simple risk money calculation
    risk_money = equity * (risk_percent / 100)
    # Assuming 1 pip = 0.01 for XAUUSD (adjust as needed)
    lot = risk_money / (stop_loss_pips * 0.01 * 100000)  # 100k standard lot
    return max(lot, 0.01)

def has_open_position(sym, direction):
    positions = mt5.positions_get(symbol=sym)
    if positions is None:
        return False
    for p in positions:
        if direction == "buy" and p.type == mt5.ORDER_TYPE_BUY:
            return True
        if direction == "sell" and p.type == mt5.ORDER_TYPE_SELL:
            return True
    return False

try:
    last_candle_time = None

    while True:
        # Download recent candles
        df = get_candles(symbol, timeframe)

        if df is None or df.empty:
            print("No candle data")
            time.sleep(30)
            continue

        latest_time = df.iloc[-1]["time"]

        if latest_time != last_candle_time:
            last_candle_time = latest_time
            df['EMA200'] = calculate_ema(df['close'], 200)
            latest = df.iloc[-1]
            price = latest['close']
            ema200 = latest['EMA200']

            # Entry condition: price > EMA200
            if price > ema200 and not has_open_position(symbol, "buy"):
                account = get_account_info()
                equity = account.equity
                # For simplicity, use fixed lot size based on percent of equity
                lot = equity * (lot_size_percent / 100) / price
                lot = round(lot, 2)
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": symbol,
                    "volume": lot,
                    "type": mt5.ORDER_TYPE_BUY,
                    "price": mt5.symbol_info_tick(symbol).ask,
                    "deviation": 10,
                    "magic": 123456,
                    "comment": "EMA200 Long",
                    "type_time": mt5.ORDER_TIME_GTC,
                    "type_filling": mt5.ORDER_FILLING_RETURN,
                }
                result = mt5.order_send(request)
                if result.retcode != mt5.TRADE_RETCODE_DONE:
                    print(f"Order send failed, retcode={result.retcode}")
                else:
                    print(f"Buy order executed, ticket={result.order}")
        else:
            print("No new candle")

        time.sleep(15)
except KeyboardInterrupt:
    print("Interrupted by user")
finally:
    mt5.shutdown()