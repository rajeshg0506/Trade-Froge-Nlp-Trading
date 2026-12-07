import MetaTrader5 as mt5
import pandas as pd
import talib as ta
import time
from datetime import datetime

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME_STR = "M15"
TIMEFRAME_MT5 = mt5.TIMEFRAME_M15
RSI_PERIOD = 14
BUY_RSI_THRESHOLD = 30
SELL_RSI_THRESHOLD = 70

# --- Risk Management ---
RISK_PERCENT = 1.0 # 1% of equity per trade
STOP_LOSS_POINTS = 300 # 300 points (30 pips for 5-digit symbols)
TAKE_PROFIT_POINTS = 0 # 0 means no take profit set, rely on strategy or manual exit
MAX_DEVIATION = 10 # Slippage in points
MAGIC_NUMBER = 123456

# --- Global variables for logging ---
last_buy_signal_time = None
last_sell_signal_time = None

# --- Helper Functions ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}")
        return None
    
    return {
        "digits": symbol_info.digits,
        "point": symbol_info.point,
        "trade_tick_value": symbol_info.trade_tick_value,
        "trade_tick_size": symbol_info.trade_tick_size,
        "volume_min": symbol_info.volume_min,
        "volume_max": symbol_info.volume_max,
        "volume_step": symbol_info.volume_step,
        "currency_base": symbol_info.currency_base,
        "currency_profit": symbol_info.currency_profit
    }

def calculate_lot_size(symbol_info, risk_percent, stop_loss_points, current_price):
    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info")
        return 0.0
    
    equity = account_info.equity
    risk_amount = equity * (risk_percent / 100)
    
    if stop_loss_points <= 0:
        print("Stop loss points must be greater than 0 for lot calculation.")
        return 0.0
    
    # Calculate stop loss in currency terms per lot
    # For XAUUSD, 1 lot is 100 ounces. Point value needs careful calculation.
    # Assuming 1 point = 0.00001 for 5-digit instruments
    # For XAUUSD, point size might be 0.01 for a 2-digit after decimal price
    # Let's use the current price difference for 1 lot
    
    # Value of 1 lot movement by 1 point
    # For XAUUSD, 1 lot = 100 oz. If price moves $1, profit is $100.
    # If point size is 0.01, then 1 point move is $0.01.
    # 1 lot, 1 point move = 100 * 0.01 = $1
    # So, stop_loss_points * (value of 1 point move for 1 lot)
    
    # If symbol_info.trade_tick_value gives value of 1 tick for 1 lot
    # 1 tick value for 1 lot usually in the deposit currency
    # We need the value of 1 stop_loss_point for 1 lot
    
    # Option 1: Calculate stop loss in monetary terms per standard lot (1.0 lot)
    # stop_loss_usd_per_lot = stop_loss_points * symbol_info['point'] * (100 if symbol_info['currency_base'] == 'XAU' else 1)
    # This is often complex and varies per instrument.
    
    # A safer general approach: calculate lot based on the actual price movement
    # For a BUY order, SL = current_price - (stop_loss_points * symbol_info['point'])
    # The actual pip value varies per currency pair, and particularly for commodities.
    # Best to assume SL_POINTS are in native price ticks/points. 
    # For XAUUSD, a 'point' is 0.01, so 300 points is $3.00.
    # A 1 lot trade in XAUUSD means $1/point movement per 100 ounces.
    # So, 300 points * 100 oz * 0.01 = $300 risk per 1 lot
    
    # Assuming `symbol_info['point']` is the minimum price step (e.g., 0.01 for XAUUSD)
    # And `stop_loss_points` is the number of these steps.
    # For XAUUSD, 1 lot = 100 units (ounces). A 1 point move (0.01 USD) for 1 lot is 100 * 0.01 = 1 USD.
    # So, 300 points SL for 1 lot means 300 * 1 USD = 300 USD.
    
    loss_per_lot = stop_loss_points * (symbol_info['trade_tick_value'] / symbol_info['trade_tick_size'])

    if loss_per_lot == 0:
        print("Calculated loss per lot is zero, cannot determine lot size.")
        return 0.0

    lots = risk_amount / loss_per_lot
    
    # Adjust lot size to volume step and min/max
    lots = round(lots / symbol_info['volume_step']) * symbol_info['volume_step']
    lots = max(symbol_info['volume_min'], min(lots, symbol_info['volume_max']))
    
    return lots

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) < RSI_PERIOD + 1:
        print(f"Error getting historical data for {symbol}, timeframe {timeframe}. Needed at least {RSI_PERIOD + 1} bars, got {len(rates) if rates is not None else 0}")
        return pd.DataFrame()
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df

def calculate_rsi(df, period):
    if 'close' not in df.columns:
        print("DataFrame must contain a 'close' column for RSI calculation.")
        return pd.Series()
    
    rsi = ta.RSI(df['close'].values, timeperiod=period)
    return pd.Series(rsi, index=df.index)

def get_open_positions(symbol, order_type=None):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    
    open_positions = []
    for pos in positions:
        if order_type is None or pos.type == order_type:
            open_positions.append(pos)
    return open_positions

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": MAX_DEVIATION,
        "magic": MAGIC_NUMBER,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC # FOK or IOC can be used depending on broker
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position.ticket}: retcode={result.retcode}, error={mt5.last_error()}")
        if result.request:
            print(f"Request: {result.request}")
    else:
        print(f"Position {position.ticket} closed successfully: {result}")
    return result

def place_order(symbol, order_type, lot, price, sl_price, tp_price, deviation, magic, comment):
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
        "type_filling": mt5.ORDER_FILLING_FOC # FOK or IOC can be used depending on broker
    }
    
    if sl_price > 0:
        request["sl"] = sl_price
    if tp_price > 0:
        request["tp"] = tp_price

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to send order for {symbol}, type {order_type_to_string(order_type)}: retcode={result.retcode}, error={mt5.last_error()}")
        if result.request:
            print(f"Request: {result.request}")
    else:
        print(f"Order for {symbol} placed successfully: {result}")
    return result

def order_type_to_string(order_type):
    if order_type == mt5.ORDER_TYPE_BUY:
        return "BUY"
    elif order_type == mt5.ORDER_TYPE_SELL:
        return "SELL"
    return "UNKNOWN"

# --- Main Trading Logic ---
def trade_logic():
    global last_buy_signal_time, last_sell_signal_time

    print(f"\n{datetime.now()}: Checking for signals on {SYMBOL} {TIMEFRAME_STR}...")
    
    # Get symbol info for precise calculations
    s_info = get_symbol_info(SYMBOL)
    if s_info is None:
        return

    # Fetch historical data
    df = get_historical_data(SYMBOL, TIMEFRAME_MT5, RSI_PERIOD + 10) # Get enough bars for RSI
    if df.empty or len(df) < RSI_PERIOD + 1:
        print("Not enough data to calculate indicators.")
        return

    # Calculate RSI
    rsi_series = calculate_rsi(df, RSI_PERIOD)
    if rsi_series.empty:
        print("RSI calculation failed.")
        return
    
    current_rsi = rsi_series.iloc[-1] # Get the latest RSI value
    current_tick = mt5.symbol_info_tick(SYMBOL)
    if current_tick is None:
        print(f"Failed to get current tick for {SYMBOL}")
        return
    
    bid_price = current_tick.bid
    ask_price = current_tick.ask

    open_buy_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_BUY)
    open_sell_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_SELL)
    
    print(f"Current RSI: {current_rsi:.2f}, Bid: {bid_price}, Ask: {ask_price}")

    # --- Buy Logic ---
    if current_rsi < BUY_RSI_THRESHOLD:
        print(f"BUY signal detected (RSI {current_rsi:.2f} < {BUY_RSI_THRESHOLD})")
        
        # Close any open sell positions before buying
        if open_sell_positions:
            print(f"Closing {len(open_sell_positions)} existing SELL position(s) before opening BUY.")
            for pos in open_sell_positions:
                close_position(pos)
            # Wait a moment for positions to close
            time.sleep(1)
            open_sell_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_SELL) # Re-check
            if open_sell_positions: # If still open, retry next cycle
                print("Sell positions still open after attempt to close. Skipping buy this cycle.")
                return

        if not open_buy_positions:
            lot = calculate_lot_size(s_info, RISK_PERCENT, STOP_LOSS_POINTS, ask_price)
            if lot == 0.0:
                print("Calculated lot size is zero. Skipping BUY order.")
                return
            
            sl_price = ask_price - (STOP_LOSS_POINTS * s_info['point'])
            tp_price = ask_price + (TAKE_PROFIT_POINTS * s_info['point']) if TAKE_PROFIT_POINTS > 0 else 0
            
            place_order(SYMBOL, mt5.ORDER_TYPE_BUY, lot, ask_price, sl_price, tp_price, MAX_DEVIATION, MAGIC_NUMBER, "RSI_BUY")
            last_buy_signal_time = datetime.now()
        else:
            print("Already have BUY positions open. No new BUY order.")
    
    # --- Sell Logic ---
    elif current_rsi > SELL_RSI_THRESHOLD:
        print(f"SELL signal detected (RSI {current_rsi:.2f} > {SELL_RSI_THRESHOLD})")

        # Close any open buy positions before selling
        if open_buy_positions:
            print(f"Closing {len(open_buy_positions)} existing BUY position(s) before opening SELL.")
            for pos in open_buy_positions:
                close_position(pos)
            # Wait a moment for positions to close
            time.sleep(1)
            open_buy_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_BUY) # Re-check
            if open_buy_positions: # If still open, retry next cycle
                print("Buy positions still open after attempt to close. Skipping sell this cycle.")
                return

        if not open_sell_positions:
            lot = calculate_lot_size(s_info, RISK_PERCENT, STOP_LOSS_POINTS, bid_price)
            if lot == 0.0:
                print("Calculated lot size is zero. Skipping SELL order.")
                return
            
            sl_price = bid_price + (STOP_LOSS_POINTS * s_info['point'])
            tp_price = bid_price - (TAKE_PROFIT_POINTS * s_info['point']) if TAKE_PROFIT_POINTS > 0 else 0
            
            place_order(SYMBOL, mt5.ORDER_TYPE_SELL, lot, bid_price, sl_price, tp_price, MAX_DEVIATION, MAGIC_NUMBER, "RSI_SELL")
            last_sell_signal_time = datetime.now()
        else:
            print("Already have SELL positions open. No new SELL order.")
    else:
        print("No active BUY or SELL signal.")


# --- Main Execution Loop ---
def main():
    if not mt5.initialize():
        print("mt5.initialize() failed, error code =", mt5.last_error())
        return
    
    print("MetaTrader5 initialized successfully.")
    
    # Check if symbol is available
    if not mt5.symbol_select(SYMBOL, True):
        print(f"Failed to select {SYMBOL}, check if symbol name is correct and visible in Market Watch.")
        mt5.shutdown()
        return
    
    while True:
        try:
            trade_logic()
            time.sleep(5) # Check every 5 seconds
        except Exception as e:
            print(f"An error occurred in the main loop: {e}")
            time.sleep(10) # Wait longer after an error

if __name__ == "__main__":
    main()
    print("Script finished. Shutting down MetaTrader5.")
    mt5.shutdown()
