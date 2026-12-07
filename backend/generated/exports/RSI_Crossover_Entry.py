import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import datetime
import time
import math
from talib import RSI # For RSI calculation

# --- Configuration ---
SYMBOL = "XAUUSD"
SYMBOL_TIMEFRAME_STRING = "M30" # From JSON
RSI_PERIOD = 14 # Default RSI period
RSI_BUY_LEVEL = 30
RSI_SELL_LEVEL = 70
LOT_RISK_PERCENT = 1.0 # 1% risk
STOP_LOSS_POINTS = 300 # 300 points SL
TAKE_PROFIT_POINTS = 0 # 0 means no TP set
MAGIC = 1234567 # Unique identifier for trades opened by this EA

# Map timeframe string to MT5 constant
TIMEFRAME_MAP = {
    "M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30, "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1, "W1": mt5.TIMEFRAME_W1, "MN1": mt5.TIMEFRAME_MN1
}
MT5_TIMEFRAME = TIMEFRAME_MAP.get(SYMBOL_TIMEFRAME_STRING, None)

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MT5")
        return False
    print("MT5 initialized successfully.")
    return True

# --- Helper Functions ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}, error: {mt5.last_error()}")
        return None
    if not symbol_info.visible:
        if not mt5.symbol_select(symbol, True):
            print(f"Symbol {symbol} not visible and failed to select.")
            return None
    return symbol_info

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        print(f"Failed to get rates for {symbol}, error: {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) < count:
        print(f"Warning: Not enough data for {symbol}. Got {len(rates)} bars, need {count}.")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_rsi(df, period):
    df['RSI'] = RSI(df['close'].values, timeperiod=period)
    return df

def calculate_lot_size(symbol_info, sl_points, risk_percent):
    if symbol_info is None or sl_points <= 0 or risk_percent <= 0:
        print("Invalid input for lot size calculation.")
        return 0.0

    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info, error: {mt5.last_error()}")
        return 0.0

    balance = account_info.balance
    risk_amount = balance * (risk_percent / 100.0)

    risk_per_point_per_lot = symbol_info.trade_tick_value * symbol_info.trade_contract_size

    if risk_per_point_per_lot == 0:
        print("Error: Risk per point per lot is zero, cannot calculate lot size. Check symbol_info values.")
        return 0.0

    risk_per_lot_currency = sl_points * risk_per_point_per_lot

    if risk_per_lot_currency == 0:
        print("Error: Risk per lot currency is zero, cannot calculate lot size.")
        return 0.0

    calculated_lot = risk_amount / risk_per_lot_currency

    # Ensure lot size adheres to broker's min/max/step requirements
    lot = max(symbol_info.volume_min, round(calculated_lot / symbol_info.volume_step) * symbol_info.volume_step)
    lot = min(lot, symbol_info.volume_max)
    
    # Final check if lot is too small after rounding or if minimum volume is too high
    if lot < symbol_info.volume_min:
        print(f"Calculated lot {calculated_lot:.2f} adjusted to minimum volume {symbol_info.volume_min}")
        lot = symbol_info.volume_min

    # Ensure lot doesn't exceed maximum volume
    if lot > symbol_info.volume_max:
        print(f"Calculated lot {lot:.2f} exceeds maximum volume {symbol_info.volume_max}. Adjusting to max volume.")
        lot = symbol_info.volume_max

    print(f"Account Balance: {balance:.2f}, Risk Amount: {risk_amount:.2f}, Risk per Lot: {risk_per_lot_currency:.2f}, Calculated Lot: {lot:.2f}")
    return lot

def get_current_positions(symbol, magic):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    return [pos for pos in positions if pos.magic == magic]

def close_position(position):
    tick = mt5.symbol_info_tick(position.symbol)
    if position.type == mt5.ORDER_TYPE_BUY:
        price = tick.bid
        order_type = mt5.ORDER_TYPE_SELL
    else: # position.type == mt5.ORDER_TYPE_SELL
        price = tick.ask
        order_type = mt5.ORDER_TYPE_BUY

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": order_type,
        "position": position.ticket,
        "price": price,
        "deviation": 20,
        "magic": position.magic,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position.ticket}. Retcode: {result.retcode}, Comment: {result.comment}")
        return False
    print(f"Position {position.ticket} ({position.type_description} {position.volume}) closed successfully.")
    return True

def send_order(symbol, order_type, lot, price, sl, tp, magic, comment):
    deviation = 20 # Slippage in points

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "magic": magic,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }

    if sl > 0:
        request["sl"] = sl
    if tp > 0:
        request["tp"] = tp
    
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed for {symbol} {comment}. Retcode: {result.retcode}, Comment: {result.comment}")
        return None
    print(f"Order sent successfully for {symbol} {comment}. Ticket: {result.order}, Price: {price:.5f}, SL: {sl:.5f if sl > 0 else 'N/A'}, TP: {tp:.5f if tp > 0 else 'N/A'}")
    return result

# --- Main Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    if MT5_TIMEFRAME is None:
        print(f"Invalid timeframe: {SYMBOL_TIMEFRAME_STRING}. Shutting down.")
        mt5.shutdown()
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        mt5.shutdown()
        return

    point = symbol_info.point
    
    while True:
        try:
            # Get latest data, need enough for RSI period
            data = get_historical_data(SYMBOL, MT5_TIMEFRAME, RSI_PERIOD + 10) 
            if data.empty or len(data) < RSI_PERIOD + 1:
                print("Not enough data to calculate indicators. Waiting...")
                time.sleep(60)
                continue

            data = calculate_rsi(data, RSI_PERIOD)
            
            latest_rsi = data['RSI'].iloc[-1]
            
            tick = mt5.symbol_info_tick(SYMBOL)
            if tick is None or (tick.last == 0 and tick.bid == 0 and tick.ask == 0):
                print("Failed to get current tick data. Skipping iteration.")
                time.sleep(10)
                continue

            current_bid = tick.bid
            current_ask = tick.ask
            
            print(f"{datetime.datetime.now()} - {SYMBOL} ({SYMBOL_TIMEFRAME_STRING}): Current BID={current_bid:.5f}, ASK={current_ask:.5f}, RSI={latest_rsi:.2f}")

            # Calculate lot size based on current parameters
            calculated_lot = calculate_lot_size(symbol_info, STOP_LOSS_POINTS, LOT_RISK_PERCENT)
            if calculated_lot == 0:
                print("Calculated lot size is zero or too small. Skipping trade execution.")
                time.sleep(60)
                continue

            # Check for existing positions from this EA
            current_positions = get_current_positions(SYMBOL, MAGIC)
            has_buy_pos = any(p.type == mt5.ORDER_TYPE_BUY for p in current_positions)
            has_sell_pos = any(p.type == mt5.ORDER_TYPE_SELL for p in current_positions)

            # --- Buy Logic ---
            if latest_rsi > RSI_BUY_LEVEL:
                if not has_buy_pos:
                    print(f"BUY signal detected (RSI {latest_rsi:.2f} > {RSI_BUY_LEVEL}).")
                    # Close any opposing sell positions before opening a buy
                    if has_sell_pos:
                        print("Closing existing SELL positions before opening BUY.")
                        for pos in [p for p in current_positions if p.type == mt5.ORDER_TYPE_SELL]:
                            close_position(pos)
                        time.sleep(1) # Give a moment for positions to update
                        current_positions = get_current_positions(SYMBOL, MAGIC)
                        has_sell_pos = any(p.type == mt5.ORDER_TYPE_SELL for p in current_positions)
                        if has_sell_pos:
                            print("Still have SELL positions after attempt to close, deferring BUY order.")
                            time.sleep(60)
                            continue

                    # Calculate SL and TP prices for Buy based on current_ask
                    sl_price_buy = current_ask - STOP_LOSS_POINTS * point if STOP_LOSS_POINTS > 0 else 0.0
                    tp_price_buy = current_ask + TAKE_PROFIT_POINTS * point if TAKE_PROFIT_POINTS > 0 else 0.0

                    send_order(
                        SYMBOL, mt5.ORDER_TYPE_BUY, calculated_lot, current_ask,
                        sl_price_buy, tp_price_buy, MAGIC, "RSI Buy Signal"
                    )
                else:
                    print(f"BUY signal (RSI {latest_rsi:.2f} > {RSI_BUY_LEVEL}), but already have an open BUY position.")

            # --- Sell Logic ---
            elif latest_rsi < RSI_SELL_LEVEL:
                if not has_sell_pos:
                    print(f"SELL signal detected (RSI {latest_rsi:.2f} < {RSI_SELL_LEVEL}).")
                    # Close any opposing buy positions before opening a sell
                    if has_buy_pos:
                        print("Closing existing BUY positions before opening SELL.")
                        for pos in [p for p in current_positions if p.type == mt5.ORDER_TYPE_BUY]:
                            close_position(pos)
                        time.sleep(1) # Give a moment for positions to update
                        current_positions = get_current_positions(SYMBOL, MAGIC)
                        has_buy_pos = any(p.type == mt5.ORDER_TYPE_BUY for p in current_positions)
                        if has_buy_pos:
                            print("Still have BUY positions after attempt to close, deferring SELL order.")
                            time.sleep(60)
                            continue

                    # Calculate SL and TP prices for Sell based on current_bid
                    sl_price_sell = current_bid + STOP_LOSS_POINTS * point if STOP_LOSS_POINTS > 0 else 0.0
                    tp_price_sell = current_bid - TAKE_PROFIT_POINTS * point if TAKE_PROFIT_POINTS > 0 else 0.0

                    send_order(
                        SYMBOL, mt5.ORDER_TYPE_SELL, calculated_lot, current_bid,
                        sl_price_sell, tp_price_sell, MAGIC, "RSI Sell Signal"
                    )
                else:
                    print(f"SELL signal (RSI {latest_rsi:.2f} < {RSI_SELL_LEVEL}), but already have an open SELL position.")
            else:
                print("No active trade signal.")

        except Exception as e:
            print(f"An error occurred: {e}")
            import traceback
            traceback.print_exc()

        time.sleep(30) # Wait for 30 seconds before next check

    mt5.shutdown()

if __name__ == "__main__":
    run_strategy()
