import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import datetime
import time
import numpy as np

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_M5
EMA_PERIOD = 20
RISK_PERCENT = 1.0  # 1% of balance
STOP_LOSS_POINTS = 300  # 300 points
TAKE_PROFIT_POINTS = 0  # 0 for no TP
TRADE_MAGIC = 123456
MAX_RETRIES = 5
RETRY_DELAY = 5 # seconds
LOOKBACK_BARS = 200 # Bars needed for indicator calculation

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MT5, error code:", mt5.last_error())
        return False
    print("MT5 initialized successfully.")
    # Connect to a specific account if needed
    # if not mt5.login(12345678, "password", "broker_server"): 
    #     print("Failed to connect to account, error code:", mt5.last_error())
    #     mt5.shutdown()
    #     return False
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shut down.")

# --- Helper Functions ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}")
        return None
    if not symbol_info.visible:
        if not mt5.symbol_select(symbol, True):
            print(f"Symbol {symbol} not visible and failed to select it, error code: {mt5.last_error()}")
            return None
    return symbol_info

def get_current_tick(symbol):
    for _ in range(MAX_RETRIES):
        tick = mt5.symbol_info_tick(symbol)
        if tick is not None and tick.bid != 0 and tick.ask != 0:
            return tick
        print(f"Failed to get valid tick for {symbol}. Retrying...")
        time.sleep(RETRY_DELAY)
    print(f"Failed to get valid tick for {symbol} after {MAX_RETRIES} retries.")
    return None

def get_candles(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        print(f"Failed to get rates for {symbol}, error code: {mt5.last_error()}")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df

def calculate_indicators(df):
    if len(df) < EMA_PERIOD:
        print("Not enough data for EMA calculation.")
        return None
    df['EMA'] = ta.ema(df['close'], length=EMA_PERIOD)
    return df

def calculate_lot_size(symbol_info, sl_points, risk_percent):
    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info, error code:", mt5.last_error())
        return 0.0
    
    balance = account_info.balance
    risk_amount = balance * (risk_percent / 100)

    point = symbol_info.point
    contract_size = symbol_info.trade_contract_size
    
    if sl_points == 0: # Avoid division by zero if SL is 0, use a default small lot
        print("Stop loss points is 0, cannot calculate risk-based lot. Using minimum volume.")
        return symbol_info.volume_min

    # Calculate the value of 1 point movement for 1 lot (e.g., in USD)
    # For XAUUSD, contract_size is 100, point is 0.01. So 1 lot moves 100 * 0.01 = 1 USD per point.
    # If SL is 300 points, 1 lot loss = 300 USD. 
    # So, if risk_amount is 100 USD, lot = 100/300 = 0.33 lots.
    loss_per_lot = sl_points * point * contract_size
    if loss_per_lot <= 0:
        print("Calculated loss per lot is zero or negative. Cannot calculate lot size.")
        return symbol_info.volume_min

    lot = risk_amount / loss_per_lot

    # Adjust lot size to be within broker's limits
    lot = max(symbol_info.volume_min, min(lot, symbol_info.volume_max))
    lot = round(lot, 2) # Most brokers use 2 decimal places for lots
    
    # Ensure lot is a multiple of volume_step
    if symbol_info.volume_step > 0:
        lot = round(lot / symbol_info.volume_step) * symbol_info.volume_step

    return lot

def get_open_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        print("No positions found or error getting positions, error code:", mt5.last_error())
        return []
    return list(positions)

def close_position(position_ticket, position_type, volume, symbol, tick_price):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": mt5.ORDER_TYPE_SELL if position_type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position_ticket,
        "price": tick_price.bid if position_type == mt5.POSITION_TYPE_BUY else tick_price.ask,
        "deviation": 20,
        "magic": TRADE_MAGIC,
        "comment": "close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, # Or ORDER_FILLING_RETURN or ORDER_FILLING_AON depending on broker
    }
    for _ in range(MAX_RETRIES):
        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"Position {position_ticket} closed successfully: {result}")
            return True
        elif result.retcode == mt5.TRADE_RETCODE_REQUOTE:
            print("Requote received, retrying close order...")
            tick_price = get_current_tick(symbol)
            if tick_price is None: return False
            request["price"] = tick_price.bid if position_type == mt5.POSITION_TYPE_BUY else tick_price.ask
        else:
            print(f"Failed to close position {position_ticket}, error: {result.comment}, retcode: {result.retcode}")
            print(f"Result: {result}")
            return False
        time.sleep(RETRY_DELAY)
    print(f"Failed to close position {position_ticket} after {MAX_RETRIES} retries.")
    return False

def send_order(symbol_info, order_type, lot_size, sl_points, tp_points):
    tick = get_current_tick(symbol_info.name)
    if tick is None:
        return False

    price = tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid
    point = symbol_info.point

    sl_price = 0.0
    if sl_points > 0:
        sl_price = price - sl_points * point if order_type == mt5.ORDER_TYPE_BUY else price + sl_points * point

    tp_price = 0.0
    if tp_points > 0:
        tp_price = price + tp_points * point if order_type == mt5.ORDER_TYPE_BUY else price - tp_points * point
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_info.name,
        "volume": lot_size,
        "type": order_type,
        "price": price,
        "deviation": 20,
        "magic": TRADE_MAGIC,
        "comment": "EMA 20 Crossover",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, # Or ORDER_FILLING_RETURN or ORDER_FILLING_AON
    }
    if sl_price != 0.0: request["sl"] = sl_price
    if tp_price != 0.0: request["tp"] = tp_price

    for _ in range(MAX_RETRIES):
        result = mt5.order_send(request)
        if result.retcode == mt5.TRADE_RETCODE_DONE:
            print(f"Order placed successfully: {result}")
            return True
        elif result.retcode == mt5.TRADE_RETCODE_REQUOTE:
            print("Requote received, retrying order...")
            tick = get_current_tick(symbol_info.name)
            if tick is None: return False
            request["price"] = tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid
            if sl_price != 0.0: request["sl"] = request["price"] - sl_points * point if order_type == mt5.ORDER_TYPE_BUY else request["price"] + sl_points * point
            if tp_price != 0.0: request["tp"] = request["price"] + tp_points * point if order_type == mt5.ORDER_TYPE_BUY else request["price"] - tp_points * point
        else:
            print(f"Failed to place order, error: {result.comment}, retcode: {result.retcode}")
            print(f"Result: {result}")
            return False
        time.sleep(RETRY_DELAY)
    print(f"Failed to place order after {MAX_RETRIES} retries.")
    return False

# --- Main Strategy Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        shutdown_mt5()
        return

    while True:
        current_time = datetime.datetime.now()
        print(f"\n{current_time}: Checking for signals on {SYMBOL} {mt5.TIMEFRAME_NAMES[TIMEFRAME]}")

        df = get_candles(SYMBOL, TIMEFRAME, LOOKBACK_BARS)
        if df.empty or len(df) < EMA_PERIOD + 1: # +1 for the current candle to be complete
            print("Not enough historical data to proceed. Waiting...")
            time.sleep(60) # Wait 1 minute before retrying
            continue
        
        df = calculate_indicators(df)
        if df is None or df['EMA'].isnull().iloc[-1]:
            print("Indicator calculation failed or not enough data for current bar. Waiting...")
            time.sleep(60) # Wait 1 minute before retrying
            continue

        # Use the completed candle for signal (last fully closed bar)
        latest_close = df['close'].iloc[-2] # Second to last bar for completed candle
        latest_ema = df['EMA'].iloc[-2]

        buy_signal = latest_close > latest_ema
        sell_signal = latest_close < latest_ema

        open_positions = get_open_positions(SYMBOL)
        has_buy_position = any(p.type == mt5.POSITION_TYPE_BUY for p in open_positions)
        has_sell_position = any(p.type == mt5.POSITION_TYPE_SELL for p in open_positions)

        lot_size = calculate_lot_size(symbol_info, STOP_LOSS_POINTS, RISK_PERCENT)
        if lot_size <= 0:
            print("Calculated lot size is zero or invalid. Cannot place orders.")
            time.sleep(60)
            continue

        # --- Entry Logic ---
        if buy_signal:
            if not has_buy_position:
                if has_sell_position:
                    print("Buy signal detected but a sell position exists. Attempting to close sell position...")
                    for pos in open_positions:
                        if pos.type == mt5.POSITION_TYPE_SELL:
                            tick = get_current_tick(SYMBOL)
                            if tick and close_position(pos.ticket, pos.type, pos.volume, pos.symbol, tick):
                                has_sell_position = False # Mark as closed
                                break # Assuming only one position of a type allowed
                    # If sell position closed or none existed, proceed to open buy
                    if not has_sell_position:
                        print("Opening BUY order...")
                        send_order(symbol_info, mt5.ORDER_TYPE_BUY, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                else:
                    print("Opening BUY order...")
                    send_order(symbol_info, mt5.ORDER_TYPE_BUY, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
            else:
                print("Buy signal detected, but a BUY position already exists. No new trade.")
        
        elif sell_signal:
            if not has_sell_position:
                if has_buy_position:
                    print("Sell signal detected but a buy position exists. Attempting to close buy position...")
                    for pos in open_positions:
                        if pos.type == mt5.POSITION_TYPE_BUY:
                            tick = get_current_tick(SYMBOL)
                            if tick and close_position(pos.ticket, pos.type, pos.volume, pos.symbol, tick):
                                has_buy_position = False # Mark as closed
                                break # Assuming only one position of a type allowed
                    # If buy position closed or none existed, proceed to open sell
                    if not has_buy_position:
                        print("Opening SELL order...")
                        send_order(symbol_info, mt5.ORDER_TYPE_SELL, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                else:
                    print("Opening SELL order...")
                    send_order(symbol_info, mt5.ORDER_TYPE_SELL, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
            else:
                print("Sell signal detected, but a SELL position already exists. No new trade.")

        # --- Exit Logic (handled by reverse signal implicitly with close before reverse) ---
        # Explicit check for reverse signal to ensure positions are closed if an opposing signal comes
        # This is already handled in the entry logic by closing opposing positions.
        # If a position exists and no new *opposing* signal comes, it holds.
        # If a position exists and a *matching* signal comes, no action (no duplicate). 
        # The `close_position` function inside the entry logic acts as the exit strategy.

        time.sleep(10) # Check every 10 seconds, adjust based on timeframe and latency needs


if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        print("Strategy interrupted by user.")
    except Exception as e:
        print(f"An unhandled error occurred: {e}")
    finally:
        shutdown_mt5()
