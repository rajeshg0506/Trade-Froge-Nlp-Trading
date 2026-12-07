import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time
import math

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
EMA_PERIOD = 20

# --- Risk Management ---
RISK_PERCENT = 1.0 # 1% of account balance
STOP_LOSS_POINTS = 300 # In points. 300 points for XAUUSD is 3 USD.
TAKE_PROFIT_POINTS = 0 # 0 means no take profit

# --- Other Parameters ---
MAGIC = 123456
MAX_POSITIONS = 1
LOOK_BACK_BARS = 200 # Number of bars to retrieve for indicator calculation
REFRESH_RATE_SECONDS = 60 # How often to check for signals

def initialize_mt5():
    if not mt5.initialize():
        print(f"[ERROR] MT5 initialization failed: {mt5.last_error()}")
        return False
    print("[INFO] MT5 initialized successfully.")

    # Connect to a specific account (optional, use if not already logged in)
    # if not mt5.login(ACCOUNT_NUMBER, password="PASSWORD"): # Replace with your account details
    #     print(f"[ERROR] Failed to connect to account {ACCOUNT_NUMBER}: {mt5.last_error()}")
    #     mt5.shutdown()
    #     return False

    # Check if symbol is available
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"[ERROR] Symbol {SYMBOL} not found.")
        mt5.shutdown()
        return False
    if not symbol_info.visible:
        print(f"[INFO] Symbol {SYMBOL} is not visible, trying to make it visible.")
        if not mt5.symbol_select(SYMBOL, True):
            print(f"[ERROR] Failed to select {SYMBOL}: {mt5.last_error()}")
            mt5.shutdown()
            return False
    print(f"[INFO] Symbol {SYMBOL} is available and visible.")
    return True

def get_ohlc_data(symbol, timeframe, num_bars):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, num_bars)
    if rates is None or len(rates) == 0:
        print(f"[ERROR] Failed to get rates for {symbol} on {timeframe} at {datetime.now()}. Error: {mt5.last_error()}")
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_indicators(df):
    if df.empty:
        return df
    df['ema20'] = ta.ema(df['close'], length=EMA_PERIOD)
    return df

def calculate_lot_size(symbol_info, tick_info, current_price, stop_loss_points, risk_percent):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"[ERROR] Failed to get account info: {mt5.last_error()}")
        return 0.0

    balance = account_info.balance
    if balance <= 0:
        print("[ERROR] Account balance is zero or negative.")
        return 0.0

    risk_amount = balance * (risk_percent / 100.0)

    point = symbol_info.point
    volume_step = symbol_info.volume_step
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max

    if stop_loss_points == 0:
        print("[INFO] Stop Loss is 0, cannot calculate lot size based on risk percent. Using minimum volume.")
        return min_volume

    # Calculate value of 1 lot movement over SL distance
    # For XAUUSD, point is 0.01. If SL is 300 points, it means 3 USD (300 * 0.01)
    # The profit/loss is calculated as (Price_Close - Price_Open) * CONTRACT_SIZE * LOT_SIZE
    # Here, CONTRACT_SIZE for XAUUSD is typically 100 ounces per lot.
    # So, one full lot changes value by $100 for every $1 change in price.
    # A 300 point (3 USD) SL means a 3 * 100 = 300 USD risk per standard lot.
    
    # The stop_loss_points is given directly, we need to convert it to actual USD risk per lot.
    # Risk per lot for SL: SL_points * point * Contract_Size
    # Contract_Size for XAUUSD (Gold) is typically 100.0
    # This assumes 'point' is the smallest price increment (e.g., 0.01 for XAUUSD)
    # And 'stop_loss_points' is the number of those increments.
    
    # The 'trade_tick_value_profit' and 'trade_tick_value_loss' fields can be used but are complex.
    # A simpler approach: determine the monetary value of one point for a full lot.
    # For XAUUSD, 1 lot = 100 ounces. If price moves by 1 point (0.01 USD), 1 lot changes by 100 * 0.01 = 1 USD.
    # So, 1 point movement on XAUUSD is typically $1 per full lot (100 units).
    # Risk per full lot = STOP_LOSS_POINTS * (value of 1 point for 1 lot)
    
    # The most accurate way is usually via 'tick_value' and 'tick_size' but it varies by broker/asset.
    # Let's approximate based on typical XAUUSD contract specs:
    # 1 standard lot of XAUUSD is 100 units (ounces).
    # If 'point' is 0.01, then 1 unit change in price (1.00 USD) is 100 points.
    # Value of 1 point for 1 lot of XAUUSD = 100 (units) * point = 100 * 0.01 = 1 USD.
    
    # However, MT5 point value for XAUUSD often means 0.01.
    # If SL is 300 points, it's 300 * 0.01 = 3 USD price movement.
    # For a standard lot (100 units), this is 3 USD * 100 units = 300 USD.
    
    # So, loss_per_lot_at_sl = stop_loss_points * point * symbol_info.trade_contract_size
    # Example: 300 points * 0.01 (XAUUSD point) * 100 (contract size) = 300 USD
    
    # To simplify and ensure general applicability, we'll use a direct calculation
    # based on the assumption that a 'point' is a price increment and 'stop_loss_points' is a count of these.
    # A better approach involves `tick_value` and `tick_size` if they are reliably populated for the symbol.
    # Using `symbol_info.trade_contract_size` and `symbol_info.point` is safer.
    
    loss_per_lot_at_sl = stop_loss_points * symbol_info.point * symbol_info.trade_contract_size

    if loss_per_lot_at_sl == 0:
        print(f"[ERROR] Calculated loss per lot at SL is zero. Check symbol_info.point or trade_contract_size. Using min_volume.")
        return min_volume

    calculated_lot = risk_amount / loss_per_lot_at_sl

    # Adjust lot to broker's rules
    lot = round(calculated_lot / volume_step) * volume_step
    lot = max(min_volume, min(lot, max_volume))

    print(f"[INFO] Calculated Lot Size: {lot} (Risk Amount: {risk_amount:.2f} USD, SL Points: {stop_loss_points}, Loss per Lot at SL: {loss_per_lot_at_sl:.2f})")
    return lot

def get_open_positions(magic=None, symbol=None):
    positions = mt5.positions_get()
    if positions is None:
        print(f"[ERROR] Failed to get positions: {mt5.last_error()}")
        return []
    
    filtered_positions = []
    for pos in positions:
        if (magic is None or pos.magic == magic) and \
           (symbol is None or pos.symbol == symbol):
            filtered_positions.append(pos)
    return filtered_positions

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": 20,
        "magic": MAGIC,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"[ERROR] Failed to close position {position.ticket}: {result.retcode} ({mt5.last_error()}). Request: {request}")
        print(f"[ERROR] Result: {result}")
        return False
    print(f"[INFO] Position {position.ticket} closed successfully.")
    return True

def send_order(order_type, symbol, volume, price, sl_price, tp_price):
    if order_type == mt5.ORDER_TYPE_BUY:
        action = mt5.TRADE_ACTION_DEAL
        price_type = mt5.ORDER_TYPE_BUY
        comment = "Buy signal"
    elif order_type == mt5.ORDER_TYPE_SELL:
        action = mt5.TRADE_ACTION_DEAL
        price_type = mt5.ORDER_TYPE_SELL
        comment = "Sell signal"
    else:
        print(f"[ERROR] Invalid order type: {order_type}")
        return None

    deviation = 20 # Slippage in points
    request = {
        "action": action,
        "symbol": symbol,
        "volume": volume,
        "type": price_type,
        "price": price,
        "sl": sl_price,
        "tp": tp_price,
        "deviation": deviation,
        "magic": MAGIC,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill for market orders
    }

    result = mt5.order_send(request)
    if result is None:
        print(f"[ERROR] Order send failed (result is None): {mt5.last_error()}")
    elif result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"[ERROR] Order send failed: {result.retcode} ({mt5.last_error()}). Request: {request}")
        print(f"[ERROR] Result: {result}")
    else:
        print(f"[INFO] Order sent successfully. Ticket: {result.order}, Type: {'BUY' if order_type == mt5.ORDER_TYPE_BUY else 'SELL'}, Volume: {volume}, Price: {price}, SL: {sl_price}, TP: {tp_price}")
    return result

def calculate_sl_tp_prices(current_price, order_type, symbol_info, stop_loss_points, take_profit_points):
    point = symbol_info.point
    sl_price = 0.0
    tp_price = 0.0

    if order_type == mt5.ORDER_TYPE_BUY:
        if stop_loss_points > 0:
            sl_price = current_price - stop_loss_points * point
        if take_profit_points > 0:
            tp_price = current_price + take_profit_points * point
    elif order_type == mt5.ORDER_TYPE_SELL:
        if stop_loss_points > 0:
            sl_price = current_price + stop_loss_points * point
        if take_profit_points > 0:
            tp_price = current_price - take_profit_points * point
            
    # Ensure SL/TP are valid prices
    sl_price = round(sl_price / point) * point # Snap to point precision
    tp_price = round(tp_price / point) * point # Snap to point precision

    return sl_price, tp_price

def main_strategy_loop():
    if not initialize_mt5():
        return

    print("[INFO] Starting strategy loop...")

    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"[ERROR] Could not get symbol info for {SYMBOL}.")
        mt5.shutdown()
        return

    try:
        while True:
            print(f"[INFO] {datetime.now()}: Checking for signals on {SYMBOL} {mt5.timeframe_to_string(TIMEFRAME)}...")

            df = get_ohlc_data(SYMBOL, TIMEFRAME, LOOK_BACK_BARS)
            if df.empty or len(df) < EMA_PERIOD:
                print(f"[WARNING] Not enough data for indicators. Need at least {EMA_PERIOD} bars, got {len(df)}. Retrying in {REFRESH_RATE_SECONDS} seconds.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue
            
            df = calculate_indicators(df)
            
            current_close = df['close'].iloc[-1]
            current_ema20 = df['ema20'].iloc[-1]

            if pd.isna(current_ema20):
                print(f"[WARNING] EMA20 is NaN. Not enough historical data for calculation. Retrying in {REFRESH_RATE_SECONDS} seconds.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            buy_signal = current_close > current_ema20
            sell_signal = current_close < current_ema20
            
            # Get current market prices for SL/TP calculation
            tick = mt5.symbol_info_tick(SYMBOL)
            if tick is None:
                print(f"[ERROR] Failed to get tick info for {SYMBOL}. {mt5.last_error()}")
                time.sleep(REFRESH_RATE_SECONDS)
                continue
            current_bid = tick.bid
            current_ask = tick.ask

            positions = get_open_positions(magic=MAGIC, symbol=SYMBOL)
            has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in positions)
            has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in positions)

            # --- Entry Logic ---
            if buy_signal:
                if not has_buy_position:
                    print(f"[SIGNAL] Buy signal detected (Close: {current_close}, EMA20: {current_ema20}).")
                    if has_sell_position:
                        print("[INFO] Closing existing sell position before opening buy.")
                        for pos in positions:
                            if pos.type == mt5.ORDER_TYPE_SELL:
                                close_position(pos)
                                has_sell_position = False # Mark as closed for current loop
                                time.sleep(1) # Give some time for order processing
                    
                    if len(get_open_positions(magic=MAGIC, symbol=SYMBOL)) < MAX_POSITIONS: # Re-check after potential closes
                        lot = calculate_lot_size(symbol_info, tick, current_ask, STOP_LOSS_POINTS, RISK_PERCENT)
                        if lot > 0:
                            sl_price, tp_price = calculate_sl_tp_prices(current_ask, mt5.ORDER_TYPE_BUY, symbol_info, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                            send_order(mt5.ORDER_TYPE_BUY, SYMBOL, lot, current_ask, sl_price, tp_price)
                        else:
                            print("[WARNING] Lot size calculated as 0, skipping buy order.")
                    else:
                        print("[INFO] Max positions reached, skipping new buy order.")
                else:
                    print("[INFO] Already in a buy position. No new buy order.")
            
            elif sell_signal:
                if not has_sell_position:
                    print(f"[SIGNAL] Sell signal detected (Close: {current_close}, EMA20: {current_ema20}).")
                    if has_buy_position:
                        print("[INFO] Closing existing buy position before opening sell.")
                        for pos in positions:
                            if pos.type == mt5.ORDER_TYPE_BUY:
                                close_position(pos)
                                has_buy_position = False # Mark as closed for current loop
                                time.sleep(1) # Give some time for order processing
                    
                    if len(get_open_positions(magic=MAGIC, symbol=SYMBOL)) < MAX_POSITIONS: # Re-check after potential closes
                        lot = calculate_lot_size(symbol_info, tick, current_bid, STOP_LOSS_POINTS, RISK_PERCENT)
                        if lot > 0:
                            sl_price, tp_price = calculate_sl_tp_prices(current_bid, mt5.ORDER_TYPE_SELL, symbol_info, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                            send_order(mt5.ORDER_TYPE_SELL, SYMBOL, lot, current_bid, sl_price, tp_price)
                        else:
                            print("[WARNING] Lot size calculated as 0, skipping sell order.")
                    else:
                        print("[INFO] Max positions reached, skipping new sell order.")
                else:
                    print("[INFO] Already in a sell position. No new sell order.")

            # --- Exit Logic (Close on reverse signal, handled by entry logic) ---
            # The entry logic handles closing opposing positions, effectively acting as a reverse signal exit.

            time.sleep(REFRESH_RATE_SECONDS)

    except KeyboardInterrupt:
        print("[INFO] Strategy stopped by user.")
    except Exception as e:
        print(f"[CRITICAL ERROR] An unhandled error occurred: {e}")
    finally:
        print("[INFO] Shutting down MT5 terminal.")
        mt5.shutdown()

if __name__ == "__main__":
    main_strategy_loop()
