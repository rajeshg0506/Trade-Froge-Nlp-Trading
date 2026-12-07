import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import time

SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
RISK_PERCENT = 1.0  # percent of equity per trade

# initialize MT5
if not mt5.initialize():
    raise RuntimeError(f"initialize() failed, error code = {mt5.last_error()}")

# helper to get OHLCV dataframe

def get_rates(symbol, timeframe, n=500):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, n)
    if rates is None:
        raise RuntimeError(f"Failed to get rates for {symbol}")
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df

# EMA calculation

def ema(series, period):
    return series.ewm(span=period, adjust=False).mean()

# calculate lot size based on risk percent and stop loss distance (ATR based)

def calculate_lot(symbol, risk_percent, stop_loss_points):
    account_info = mt5.account_info()
    equity = account_info.equity
    risk_amount = equity * risk_percent / 100.0
    # get contract size and point value
    symbol_info = mt5.symbol_info(symbol)
    if not symbol_info.visible:
        mt5.symbol_select(symbol, True)
    contract_size = symbol_info.trade_contract_size
    point = symbol_info.point
    # lot = risk_amount / (stop_loss_points * point * contract_size)
    lot = risk_amount / (stop_loss_points * point * contract_size)
    # round to minimal lot step
    lot_step = symbol_info.volume_step
    lot = max(symbol_info.volume_min, min(symbol_info.volume_max, round(lot / lot_step) * lot_step))
    return lot

while True:
    try:
        df = get_rates(SYMBOL, TIMEFRAME, 300)
        df['ema200'] = ema(df['close'], 200)
        latest = df.iloc[-1]
        close = latest['close']
        ema200 = latest['ema200']
        # check existing positions
        positions = mt5.positions_get(symbol=SYMBOL)
        has_long = any(p.type == mt5.ORDER_TYPE_BUY for p in positions) if positions else False
        # ENTRY CONDITION
        if close > ema200 and not has_long:
            # estimate stop loss using 2*ATR(14)
            df['tr'] = np.maximum(df['high'] - df['low'], np.abs(df['high'] - df['close'].shift()), np.abs(df['low'] - df['close'].shift()))
            atr = df['tr'].rolling(14).mean().iloc[-1]
            sl_price = close - 2 * atr
            tp_price = 0  # no TP defined
            sl_points = (close - sl_price) / mt5.symbol_info(SYMBOL).point
            lot = calculate_lot(SYMBOL, RISK_PERCENT, sl_points)
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": SYMBOL,
                "volume": lot,
                "type": mt5.ORDER_TYPE_BUY,
                "price": mt5.symbol_info_tick(SYMBOL).ask,
                "sl": sl_price,
                "tp": tp_price,
                "deviation": 10,
                "magic": 123456,
                "comment": "EMA200 Long",
                "type_filling": mt5.ORDER_FILLING_RETURN,
            }
            result = mt5.order_send(request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                print(f"Order send failed, retcode={result.retcode}")
        # EXIT CONDITION
        if close < ema200 and has_long:
            # close all long positions
            for pos in positions:
                if pos.type == mt5.ORDER_TYPE_BUY:
                    close_request = {
                        "action": mt5.TRADE_ACTION_DEAL,
                        "symbol": SYMBOL,
                        "volume": pos.volume,
                        "type": mt5.ORDER_TYPE_SELL,
                        "position": pos.ticket,
                        "price": mt5.symbol_info_tick(SYMBOL).bid,
                        "deviation": 10,
                        "magic": 123456,
                        "comment": "Close EMA200 Long",
                        "type_filling": mt5.ORDER_FILLING_IOC,
                    }
                    close_result = mt5.order_send(close_request)
                    if close_result.retcode != mt5.TRADE_RETCODE_DONE:
                        print(f"Close order failed, retcode={close_result.retcode}")
        time.sleep(60)  # check once per minute
    except Exception as e:
        print(f"Error: {e}")
        time.sleep(60)
