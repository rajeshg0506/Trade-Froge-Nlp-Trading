import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
LOT_SIZE = "Auto" # Auto or a fixed float value (e.g., 0.1)
RISK_PERCENT = 1.0 # 1% risk per trade if LOT_SIZE is Auto
MAGIC_NUMBER = 123456
SL_PERCENT_FROM_ENTRY = 0.005 # 0.5% below entry for Stop Loss
TP_RISK_REWARD_RATIO = 2.0 # Take Profit is 2 times the Stop Loss distance

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"mt5.initialize() failed, error code = {mt5.last_error()}")
        return False
    if not mt5.login():
        print(f"mt5.login() failed, error code = {mt5.last_error()}")
        mt5.shutdown()
        return False
    return True

# --- Data Fetching ---
def get_ohlc_data(symbol, timeframe, bars_count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars_count)
    if rates is None:
        print(f"Failed to get rates for {symbol}, error code {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) < bars_count:
        print(f"Not enough data for {symbol}. Got {len(rates)} bars, need {bars_count}.")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df

# --- Indicator Calculation ---
def calculate_indicators(df):
    if df.empty:
        return df
    df['EMA_200'] = ta.ema(df['close'], length=200)
    df.dropna(inplace=True)
    return df

# --- Signal Generation ---
def check_for_buy_signal(df):
    if df.empty or len(df) < 2:
        return False # Not enough data for signal

    latest_close = df['close'].iloc[-1]
    latest_ema200 = df['EMA_200'].iloc[-1]

    # Buy Condition: Close price > EMA 200
    if latest_close > latest_ema200:
        return True
    return False

# --- Position Management ---
def get_open_positions(symbol, magic_number):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    return [pos for pos in positions if pos.magic == magic_number]

def calculate_lot_size(symbol, risk_percent, sl_points, position_type=mt5.ORDER_TYPE_BUY):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info, error code {mt5.last_error()}")
        return 0.0
    balance = account_info.balance

    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}, error code {mt5.last_error()}")
        return 0.0
    
    if not symbol_info.visible:
        print(f"Symbol {symbol} is not visible, trying to add to Market Watch")
        if not mt5.symbol_select(symbol, True):
            print(f"Failed to select {symbol}, error code {mt5.last_error()}")
            return 0.0
            
    if sl_points <= 0:
        print("Stop Loss points must be positive for lot size calculation.")
        return 0.0

    risk_amount = balance * (risk_percent / 100.0)

    # Get tick value for the symbol
    tick_value = symbol_info.trade_tick_value_profit_buy if position_type == mt5.ORDER_TYPE_BUY else symbol_info.trade_tick_value_profit_sell
    if tick_value == 0.0:
         tick_value = symbol_info.trade_tick_value # Fallback if specific profit tick value is zero

    # Calculate lot size based on risk and stop loss distance
    # For Forex, tick_value is usually for 1 lot, so we need to divide by point to get value per point per lot
    # sl_points is already in points (e.g., 500 for 50 pips on a 5-digit broker)
    # Value of one point for one standard lot: point * tick_value_per_point_per_lot
    
    # Assuming tick_value is already per unit of volume (lot)
    # risk_amount = lot * sl_points * tick_value
    # lot = risk_amount / (sl_points * tick_value)
    
    # Correct calculation: For 1 lot, 1 point movement is worth symbol_info.trade_tick_value (e.g. 10 USD for EURUSD)
    # The actual value per point needs to be derived. symbol_info.point is the fractional part.
    # For XAUUSD, tick_size is 0.01, point is 0.01. So 1 point = 0.01.
    # If SL is 50 points (e.g., 0.50 price movement for XAUUSD) and tick_value is $1 per point per lot.
    # Total value of 1 point movement for 1 lot for XAUUSD is often $10.
    # The correct calculation involves 'contract_size' and 'tick_value'.
    # For XAUUSD, if contract_size is 100, then for 1 lot, a 1 unit price change is $100.
    # A 1 point change (0.01) is $1 per lot.
    # Let's verify trade_tick_value calculation:
    
    # A safer way to calculate risk per lot:
    # price_diff_per_lot = sl_points * symbol_info.point # This is the price difference of SL
    # pip_value = mt5.symbol_info(symbol).trade_tick_value_profit * mt5.symbol_info(symbol).trade_tick_size / mt5.symbol_info(symbol).point
    # Assuming 1 lot has a certain contract size
    # Let's use a simplified approach assuming `trade_tick_value` is per lot per point for most symbols
    
    # To simplify, use the known risk per pip/point for 1 standard lot.
    # For XAUUSD, 1 point = 0.01 price change. A $10 movement per lot per point (0.01) is standard.
    # So, 1 lot, 1 point SL, would cost $10.
    # If sl_points = 50 (e.g., 0.50 price movement), cost per lot = 50 * 10 = $500.
    # Let's calculate based on `tick_value` directly as the cost of 1 tick (point) per lot.
    cost_per_point_per_lot = symbol_info.trade_tick_value / symbol_info.point # This is often $10 for standard symbols like XAUUSD for 1 lot

    cost_per_lot = sl_points * cost_per_point_per_lot

    if cost_per_lot == 0:
        print("Cost per lot is zero, cannot calculate lot size.")
        return 0.0
        
    calculated_lot = risk_amount / cost_per_lot
    
    # Adjust to min/max/step volume
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    calculated_lot = max(min_volume, round(calculated_lot / volume_step) * volume_step)
    calculated_lot = min(max_volume, calculated_lot)

    return calculated_lot

# --- Order Execution ---
def place_trade(symbol, trade_type, lot, price, sl_level, tp_level, magic_number):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": trade_type,
        "price": price,
        "sl": sl_level,
        "tp": tp_level,
        "deviation": 10, # Max price deviation from current price
        "magic": magic_number,
        "comment": "TradeForge Strategy",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILL_FOK, # Fill or Kill, or ORDER_FILL_RETURN
    }
    
    # Check for correct filling type
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is not None:
        if (symbol_info.filling_mode & mt5.SYMBOL_FILLING_FOK) == 0:
            request["type_filling"] = mt5.ORDER_FILL_RETURN # Use RETURN if FOK is not supported
        if (symbol_info.filling_mode & mt5.SYMBOL_FILLING_RETURN) == 0:
             request["type_filling"] = mt5.ORDER_FILL_FOK # Fallback to FOK

    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed: {result.comment}, retcode={result.retcode}")
        print(f"Request: {request}")
        print(f"Result: {result}")
        return None
    
    print(f"Order placed successfully: {result.comment}, position ID: {result.order}")
    return result

def close_position(position_id):
    position = mt5.positions_get(ticket=position_id)
    if position is None or len(position) == 0:
        print(f"Position {position_id} not found.")
        return False
    position = position[0]

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": 10,
        "magic": MAGIC_NUMBER,
        "comment": "Close Position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILL_RETURN,
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Position close failed: {result.comment}, retcode={result.retcode}")
        return False
    print(f"Position {position_id} closed successfully.")
    return True

# --- Main Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    while True:
        print(f"[{datetime.now()}] Checking for trades...")

        # Fetch data and calculate indicators
        # Need enough bars for EMA_200, typically 200 + a buffer (e.g., 50) for calculations and dropna
        df = get_ohlc_data(SYMBOL, TIMEFRAME, 250)
        if df.empty:
            time.sleep(60) # Wait a minute before retrying
            continue

        df = calculate_indicators(df)
        if df.empty:
            print("Not enough data after indicator calculation. Skipping current cycle.")
            time.sleep(60)
            continue

        # Get current tick for accurate price and spread
        tick = mt5.symbol_info_tick(SYMBOL)
        if tick is None:
            print(f"Failed to get tick for {SYMBOL}, error code {mt5.last_error()}")
            time.sleep(60)
            continue

        current_bid = tick.bid
        current_ask = tick.ask
        current_price = (current_bid + current_ask) / 2 # Mid price for SL/TP calculation
        
        # Check existing positions
        open_positions = get_open_positions(SYMBOL, MAGIC_NUMBER)
        has_buy_position = any(pos.type == mt5.ORDER_TYPE_BUY for pos in open_positions)

        # Check for Buy Signal
        buy_signal = check_for_buy_signal(df)

        if buy_signal and not has_buy_position:
            print("Buy signal detected!")
            
            # Calculate dynamic Stop Loss and Take Profit levels
            sl_price = current_ask * (1 - SL_PERCENT_FROM_ENTRY)
            
            # Calculate SL in points for lot size calculation
            symbol_info = mt5.symbol_info(SYMBOL)
            if symbol_info is None: # Redundant check but good for safety
                 print(f"Failed to get symbol info for {SYMBOL}, error code {mt5.last_error()}")
                 time.sleep(60)
                 continue

            # Ensure point is not zero to prevent division by zero
            if symbol_info.point == 0:
                print(f"Symbol {SYMBOL} has a point value of zero. Cannot calculate SL in points or lot size.")
                time.sleep(60)
                continue

            sl_points = abs(current_ask - sl_price) / symbol_info.point
            
            if sl_points <= 0:
                print("Calculated stop loss points are zero or negative. Adjusting SL for safety.")
                # Fallback to a minimum SL if calculation results in zero or negative
                sl_points = 50 # Example: 50 points (0.5 pips for 5-digit, 5 pips for 4-digit)
                sl_price = current_ask - (sl_points * symbol_info.point)

            tp_price = current_ask + (current_ask - sl_price) * TP_RISK_REWARD_RATIO
            
            # Determine lot size
            if LOT_SIZE == "Auto":
                lot = calculate_lot_size(SYMBOL, RISK_PERCENT, sl_points, mt5.ORDER_TYPE_BUY)
                if lot == 0.0:
                    print("Failed to calculate lot size. Skipping trade.")
                    time.sleep(60) # Wait for next cycle
                    continue
            else:
                lot = LOT_SIZE
            
            # Place the buy trade
            print(f"Attempting to place BUY order for {lot} lots at {current_ask} with SL {sl_price} and TP {tp_price}")
            place_trade(SYMBOL, mt5.ORDER_TYPE_BUY, lot, current_ask, sl_price, tp_price, MAGIC_NUMBER)

        # No specific sell entry or exit rules beyond SL/TP for this strategy.
        # If the strategy were to have a 'reverse' logic (e.g., price below EMA200 means close long and open short),
        # that would be implemented here.
        # For now, just manage existing positions with SL/TP.

        time.sleep(60) # Check every 60 seconds

# --- Entry Point ---
if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        print("Strategy stopped by user.")
    except Exception as e:
        print(f"An unhandled error occurred: {e}")
    finally:
        if mt5.is_connected():
            mt5.shutdown()
            print("MetaTrader5 connection shut down.")
