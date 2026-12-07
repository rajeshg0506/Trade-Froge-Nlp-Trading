import MetaTrader5 as mt5
import pandas as pd
import time
import pytz
from datetime import datetime

# --- Configuration ---
SYMBOL = "XAUUSD"
TIMEFRAME_MT5 = mt5.TIMEFRAME_D1
TIMEFRAME_PERIOD_SECONDS = 24 * 60 * 60 # For D1 timeframe
RISK_PERCENT = 1.0 # 1% risk per trade
MAX_POSITIONS = 1
MAGIC_NUMBER = 123456789
SL_PIPS = 50 # Default Stop Loss in pips, not specified in strategy, but needed for execution
TP_PIPS = 100 # Default Take Profit in pips, not specified in strategy, but needed for execution

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    
    # Connect to a specific account if needed
    # if not mt5.login(ACCOUNT_NUMBER, password="PASSWORD"): # Replace with your account details
    #     print(f"Failed to login to MT5 account: {mt5.last_error()}")
    #     mt5.shutdown()
    #     return False

    print("MT5 initialized successfully.")
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shut down.")

# --- Helper Functions ---
def get_symbol_info(symbol):
    info = mt5.symbol_info(symbol)
    if info is None:
        print(f"Failed to get symbol info for {symbol}")
        return None
    if not info.visible:
        print(f"Symbol {symbol} is not visible, trying to select it...")
        if not mt5.symbol_select(symbol, True):
            print(f"Failed to select {symbol}")
            return None
        info = mt5.symbol_info(symbol)
    return info

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        print(f"Error getting rates for {symbol}, {timeframe}: {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) < count:
        print(f"Not enough historical data for {symbol}. Needed {count}, got {len(rates)}.")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_ema(df, period, price_column='close'):
    return df[price_column].ewm(span=period, adjust=False).mean()

def get_open_positions(magic_number=None):
    positions = mt5.positions_get()
    if positions is None:
        print(f"No positions found or error: {mt5.last_error()}")
        return []
    if magic_number is not None:
        return [pos for pos in positions if pos.magic == magic_number and pos.symbol == SYMBOL]
    return [pos for pos in positions if pos.symbol == SYMBOL]

def calculate_lot_size(symbol_info, price_entry, stop_loss_level, risk_percent):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info: {mt5.last_error()}")
        return 0.0
    balance = account_info.balance
    
    risk_amount = balance * (risk_percent / 100.0)
    
    if symbol_info is None:
        print("Symbol info is not available for lot calculation.")
        return 0.0

    # Calculate stop loss distance in points
    if price_entry == stop_loss_level:
        print("Entry price equals stop loss level, cannot calculate lot size.")
        return 0.0
        
    point = symbol_info.point
    price_difference_points = abs(price_entry - stop_loss_level) / point
    
    if price_difference_points == 0:
        print("Stop loss distance is zero, cannot calculate lot size.")
        return 0.0

    # Value of one tick for one lot in account currency (example for Forex)
    # For XAUUSD, assume it's quoted against USD, so a point value is usually fixed per lot.
    # For other symbols, this might need adjustment based on contract_size and tick_value
    # Example: tick_value = symbol_info.trade_tick_value
    # For XAUUSD, a 'point' is 0.01, and a standard lot (100 oz) value per point is usually $1.
    # So, 1 pip (0.10) is $10.  Here, point is 0.01, so 1 lot (100oz) * 0.01 change = $1 change.
    # If price moves 1 point (0.01), for 1 lot (100 units), value change is 100 * 0.01 = 1 unit currency.
    # So, value_per_point_per_lot = symbol_info.trade_contract_size * symbol_info.point
    # Assuming symbol_info.trade_tick_value is correct for the specific broker setup.
    
    # A more general approach uses trade_tick_value, trade_tick_size and point
    # For XAUUSD, typical point is 0.01. A standard lot is 100 units.
    # A 1 pip (0.10 USD) move for 1 standard lot is $10.
    # Stop_loss_pips is in pips. Convert to points for calculation. (1 pip = 10 points for XAUUSD)

    sl_points_from_pips = SL_PIPS * (10 if symbol_info.digits == 2 else (1 if symbol_info.digits == 3 else 1))
    if symbol_info.digits == 2: # e.g. XAUUSD
        sl_points_from_pips = SL_PIPS * 10 # 1 pip = 10 points
    elif symbol_info.digits == 3: # e.g. some JPY pairs
        sl_points_from_pips = SL_PIPS # 1 pip = 1 point
    else: # most 4/5 digit pairs
        sl_points_from_pips = SL_PIPS * 10 # 1 pip = 10 points
        
    if price_difference_points == 0:
        price_difference_points = sl_points_from_pips # Use default SL pips for calculation if actual SL is 0 for some reason
        if price_difference_points == 0:
            print("Calculated SL points is 0, unable to determine lot size.")
            return 0.0

    value_per_point_per_lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size * symbol_info.point

    if value_per_point_per_lot == 0:
        print("Value per point per lot is zero, cannot calculate lot size.")
        return 0.0
        
    # lot = risk_amount / (price_difference_points * value_per_point_per_lot)
    # Re-calculate lot based on actual SL level provided
    lot = risk_amount / (abs(price_entry - stop_loss_level) * (symbol_info.trade_contract_size if symbol_info.trade_contract_size > 0 else 1) * point)
    
    # Ensure lot size adheres to symbol's min, max, and step volume
    lot = max(symbol_info.volume_min, round(lot / symbol_info.volume_step) * symbol_info.volume_step)
    lot = min(lot, symbol_info.volume_max)

    return lot if lot >= symbol_info.volume_min else 0.0

def close_position(position_ticket):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": position_ticket,
        "symbol": SYMBOL,
        "volume": mt5.positions_get(ticket=position_ticket)[0].volume, # Ensure correct volume
        "type": mt5.ORDER_TYPE_SELL if mt5.positions_get(ticket=position_ticket)[0].type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": mt5.symbol_info_tick(SYMBOL).bid if mt5.positions_get(ticket=position_ticket)[0].type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(SYMBOL).ask,
        "deviation": 20, # Slippage in points
        "magic": MAGIC_NUMBER,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_RETURN # Or ORDER_FILLING_FOK, ORDER_FILLING_IOC
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position_ticket}: retcode={result.retcode}, error={mt5.last_error()}")
        print(f"Request: {request}")
        print(f"Result: {result}")
        return False
    print(f"Position {position_ticket} closed successfully. Result: {result}")
    return True

def check_for_reverse_and_close(signal_type):
    positions = get_open_positions(MAGIC_NUMBER)
    for pos in positions:
        if signal_type == "BUY" and pos.type == mt5.ORDER_TYPE_SELL:
            print(f"Closing existing SELL position {pos.ticket} before opening BUY.")
            close_position(pos.ticket)
        elif signal_type == "SELL" and pos.type == mt5.ORDER_TYPE_BUY:
            print(f"Closing existing BUY position {pos.ticket} before opening SELL.")
            close_position(pos.ticket)

def place_order(order_type, lot_size, sl_pips=0, tp_pips=0):
    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None: return

    point = symbol_info.point
    symbol_tick = mt5.symbol_info_tick(SYMBOL)
    
    if order_type == mt5.ORDER_TYPE_BUY:
        price = symbol_tick.ask
        stop_loss = price - sl_pips * point * (10 if symbol_info.digits == 2 else 1) # Adjust for XAUUSD point value
        take_profit = price + tp_pips * point * (10 if symbol_info.digits == 2 else 1) # Adjust for XAUUSD point value
    else: # Sell order
        price = symbol_tick.bid
        stop_loss = price + sl_pips * point * (10 if symbol_info.digits == 2 else 1)
        take_profit = price - tp_pips * point * (10 if symbol_info.digits == 2 else 1)

    # Recalculate lot size if SL_PIPS is set, to get a precise value based on the SL level
    if SL_PIPS > 0:
        calculated_lot = calculate_lot_size(symbol_info, price, stop_loss, RISK_PERCENT)
        if calculated_lot == 0:
            print("Calculated lot size is zero, not placing order.")
            return
        lot_size = calculated_lot
        
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": lot_size,
        "type": order_type,
        "price": price,
        "deviation": 20, # Slippage in points
        "sl": stop_loss if sl_pips > 0 else 0.0,
        "tp": take_profit if tp_pips > 0 else 0.0,
        "magic": MAGIC_NUMBER,
        "comment": "Python Algo Trade",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_RETURN # Or ORDER_FILLING_FOK, ORDER_FILLING_IOC
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to send order: retcode={result.retcode}, error={mt5.last_error()}")
        print(f"Request: {request}")
        print(f"Result: {result}")
    else:
        print(f"Order sent successfully. Ticket: {result.order}, Position: {result.deal}, Volume: {lot_size}, Price: {price}, SL: {stop_loss}, TP: {take_profit}")
    return result

# --- Trading Logic ---
def trade_logic():
    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        return

    # 1. Get historical data
    # Need enough data for 200 EMA. Fetch 200 + 100 for safety.
    df = get_historical_data(SYMBOL, TIMEFRAME_MT5, 300)
    if df.empty or len(df) < 200:
        print("Not enough data to calculate EMA. Waiting...")
        return

    # 2. Calculate EMA(200)
    df['ema_200'] = calculate_ema(df, 200)

    # Ensure we have a valid EMA value for the current (last) candle
    if df['ema_200'].isnull().all():
        print("EMA 200 could not be calculated. Waiting...")
        return

    current_close = df['close'].iloc[-1]
    current_ema_200 = df['ema_200'].iloc[-1]

    # 3. Check for open positions
    current_positions = get_open_positions(MAGIC_NUMBER)
    num_buy_positions = len([pos for pos in current_positions if pos.type == mt5.ORDER_TYPE_BUY])

    # 4. Generate signals
    buy_signal = current_close > current_ema_200

    # --- Entry Logic ---
    if buy_signal:
        if num_buy_positions < MAX_POSITIONS:
            print(f"BUY Signal: Close ({current_close}) > EMA_200 ({current_ema_200})")
            # Check for and close opposite (SELL) positions before opening a BUY trade
            check_for_reverse_and_close("BUY")
            
            # Place BUY order
            print(f"Placing BUY order for {SYMBOL}...")
            place_order(mt5.ORDER_TYPE_BUY, 0.0, SL_PIPS, TP_PIPS)
        else:
            print(f"BUY signal active, but already have {num_buy_positions} BUY position(s). No new trade.")
    else:
        # No active buy signal, no action for buy
        pass

    # No sell entry logic specified in the strategy


# --- Main Loop ---
if __name__ == "__main__":
    if not initialize_mt5():
        exit()

    # Synchronize to start of the next period for consistent candle data
    timezone = pytz.timezone("Etc/UTC") # Or your broker's timezone

    while True:
        try:
            now = datetime.now(timezone)
            seconds_since_last_candle = now.timestamp() % TIMEFRAME_PERIOD_SECONDS
            seconds_to_wait = TIMEFRAME_PERIOD_SECONDS - seconds_since_last_candle

            # If we are very close to the period start, process immediately, else wait
            if seconds_to_wait < 5 or seconds_to_wait > TIMEFRAME_PERIOD_SECONDS - 5: # Small buffer around period start/end
                print(f"Executing trade logic at {now.strftime('%Y-%m-%d %H:%M:%S')}...")
                trade_logic()
                # After execution, wait for the next full period to avoid re-processing same candle
                time.sleep(TIMEFRAME_PERIOD_SECONDS - (datetime.now(timezone).timestamp() % TIMEFRAME_PERIOD_SECONDS) + 5)
            else:
                print(f"Waiting for next candle period. Sleeping for {int(seconds_to_wait)} seconds...")
                time.sleep(seconds_to_wait)

        except KeyboardInterrupt:
            print("Script interrupted by user.")
            break
        except Exception as e:
            print(f"An error occurred in the main loop: {e}")
            time.sleep(60) # Wait before retrying after an error

    shutdown_mt5()