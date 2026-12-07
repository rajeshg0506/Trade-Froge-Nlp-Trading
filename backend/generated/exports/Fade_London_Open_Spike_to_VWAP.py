import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import pytz
from datetime import datetime, timedelta
import time
import math

# --- Configuration ---
SYMBOL = "GBPJPY"
TIMEFRAME_STR = "M30" # From strategy JSON
TIMEFRAME = mt5.TIMEFRAME_M30 # Mapped internally
LOT = 0.1 # Default, will be overridden by risk management
RISK_PERCENT = 1 # From strategy JSON
STOP_LOSS_POINTS = 300 # From strategy JSON, 30 pips for GBPJPY (assuming 1 point = 0.001)

# London Open UTC hours (inclusive start, exclusive end)
LONDON_OPEN_UTC_START_HOUR = 7
LONDON_OPEN_UTC_END_HOUR = 9

# ATR Period and Multiplier for VWAP bands
ATR_PERIOD = 14
SPIKE_ATR_MULTIPLIER = 1.0

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    print("MT5 initialized successfully.")

    # Check symbol availability
    if not mt5.symbol_select(SYMBOL, True):
        print(f"Failed to select symbol {SYMBOL}: {mt5.last_error()}")
        mt5.shutdown()
        return False
    print(f"Symbol {SYMBOL} selected.")
    return True

# --- Get Historical Data ---
def get_historical_data(symbol, timeframe, bars_count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars_count)
    if rates is None:
        print(f"Failed to get rates for {symbol}, {timeframe}: {mt5.last_error()}")
        return None
    if len(rates) < bars_count:
        print(f"Not enough data for {symbol}, {timeframe}. Got {len(rates)} bars, need {bars_count}.")
        return None
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df

# --- Indicator Calculations ---
def calculate_vwap_and_bands(df):
    if df is None or df.empty:
        return None, None, None, None

    # Calculate VWAP for the current day, resetting daily
    today_start = df.index[-1].floor('D')
    df_today = df[df.index >= today_start].copy() # Use .copy() to avoid SettingWithCopyWarning

    if df_today.empty:
        return None, None, None, None

    df_today['TP'] = (df_today['high'] + df_today['low'] + df_today['close']) / 3
    df_today['TPV'] = df_today['TP'] * df_today['tick_volume']
    
    df_today['cum_TPV'] = df_today['TPV'].cumsum()
    df_today['cum_volume'] = df_today['tick_volume'].cumsum()
    
    # Avoid division by zero for VWAP if cumulative volume is 0
    df_today['VWAP'] = df_today.apply(lambda row: row['cum_TPV'] / row['cum_volume'] if row['cum_volume'] != 0 else row['TP'], axis=1)

    current_vwap = df_today['VWAP'].iloc[-1]

    # Calculate ATR on the full dataframe
    df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=ATR_PERIOD)
    current_atr = df['ATR'].iloc[-1]

    # Calculate VWAP bands
    vwap_lower_band = current_vwap - (SPIKE_ATR_MULTIPLIER * current_atr)
    vwap_upper_band = current_vwap + (SPIKE_ATR_MULTIPLIER * current_atr)

    return current_vwap, current_atr, vwap_lower_band, vwap_upper_band

# --- Position Management ---
def get_open_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    return positions

def close_position(position, price, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": price,
        "deviation": 20, # points
        "magic": 12345,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position.ticket}: {result.retcode} ({result.comment})")
        print(f"Request: {request}")
        print(f"Result: {result}")
    else:
        print(f"Position {position.ticket} closed. Result: {result.comment}")
    return result

# --- Order Sending ---
def send_order(order_type, symbol, lot, entry_price, stop_loss_points, take_profit_points, comment):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Error: Could not get symbol info for {symbol}.")
        return None
    
    point = symbol_info.point
    deviation = 20 # points
    
    sl_price = 0.0

    if order_type == mt5.ORDER_TYPE_BUY:
        sl_price = entry_price - stop_loss_points * point
    elif order_type == mt5.ORDER_TYPE_SELL:
        sl_price = entry_price + stop_loss_points * point

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": entry_price,
        "deviation": deviation,
        "sl": sl_price,
        "tp": 0.0, # TP is managed dynamically in the main loop
        "magic": 12345,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed: {result.retcode} ({result.comment})")
        print(f"Request: {request}")
        print(f"Result: {result}")
    else:
        print(f"Order {comment} sent successfully. Result: {result.comment}")
    return result

# --- Risk Management: Lot Size Calculation ---
def calculate_lot_size(symbol, risk_percent, stop_loss_points):
    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info for lot calculation.")
        return 0.0

    balance = account_info.balance
    risk_amount = balance * (risk_percent / 100)

    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol} for lot calculation.")
        return 0.0

    # Calculate loss per point for 1 lot in deposit currency
    # For Forex, symbol_info.trade_tick_value typically represents the value of 1 tick for 1 lot in the account currency.
    # For GBPJPY, point=0.001, trade_tick_size=0.001, so trade_tick_value is the value of 1 point for 1 lot.
    tick_value_for_one_point_one_lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size * symbol_info.point
    loss_per_lot_at_sl = stop_loss_points * tick_value_for_one_point_one_lot

    if loss_per_lot_at_sl <= 0:
        print("Calculated loss per lot is zero or negative. Cannot determine lot size.")
        return 0.0

    calculated_lot = risk_amount / loss_per_lot_at_sl
    
    # Adjust lot size to be within min/max and step
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    # Round down to the nearest multiple of volume_step
    calculated_lot = math.floor(calculated_lot / volume_step) * volume_step
    calculated_lot = max(min_volume, min(calculated_lot, max_volume))

    # Ensure lot is not excessively small or zero due to rounding for very small accounts/risk
    if calculated_lot < min_volume:
        print(f"Calculated lot {calculated_lot} is less than min volume {min_volume}. Setting to 0 to prevent issues.")
        return 0.0

    return calculated_lot

# --- Main Trading Logic ---
def trade_logic():
    global LOT 

    # Get latest data
    bars_needed = 200 # Sufficient for VWAP (daily reset) and ATR (14 periods)
    df = get_historical_data(SYMBOL, TIMEFRAME, bars_needed)
    if df is None or df.empty:
        print("Failed to get data or not enough data. Retrying...")
        return

    current_close = df['close'].iloc[-1]
    current_open = df['open'].iloc[-1]
    current_high = df['high'].iloc[-1]
    current_low = df['low'].iloc[-1]
    current_time_utc = datetime.utcfromtimestamp(df.index[-1].timestamp())
    current_hour_utc = current_time_utc.hour

    # Calculate indicators
    vwap, atr, vwap_lower_band, vwap_upper_band = calculate_vwap_and_bands(df)
    if vwap is None or atr is None:
        print("Failed to calculate VWAP or ATR bands. Retrying...")
        return

    print(f"\n--- {current_time_utc} | {SYMBOL} {TIMEFRAME_STR} ---")
    print(f"Close: {current_close:.5f}, Open: {current_open:.5f}, High: {current_high:.5f}, Low: {current_low:.5f}")
    print(f"VWAP: {vwap:.5f}, ATR ({ATR_PERIOD}): {atr:.5f}")
    print(f"VWAP Lower Band ({SPIKE_ATR_MULTIPLIER}*ATR): {vwap_lower_band:.5f}")
    print(f"VWAP Upper Band ({SPIKE_ATR_MULTIPLIER}*ATR): {vwap_upper_band:.5f}")

    # Check for London Open time
    is_london_open = (LONDON_OPEN_UTC_START_HOUR <= current_hour_utc < LONDON_OPEN_UTC_END_HOUR)
    print(f"Current UTC Hour: {current_hour_utc}. London Open active: {is_london_open}")

    # Calculate lot size
    LOT = calculate_lot_size(SYMBOL, RISK_PERCENT, STOP_LOSS_POINTS)
    if LOT == 0:
        print("Lot size calculated to 0. Cannot place trades. Check risk settings or symbol info.")
        return

    # Get open positions
    positions = get_open_positions(SYMBOL)
    has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in positions)
    has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in positions)
    
    # Entry Logic
    buy_signal = False
    sell_signal = False

    # Buy Entry Conditions: Fade bearish spike towards VWAP
    # 1. LONDON_OPEN_TIME is TRUE
    # 2. CLOSE < VWAP
    # 3. CLOSE < VWAP_LOWER_BAND_1_ATR (calculated as vwap - SPIKE_ATR_MULTIPLIER * atr)
    # 4. CLOSE > OPEN (bullish candle)
    if is_london_open and \
       current_close < vwap and \
       current_close < vwap_lower_band and \
       current_close > current_open:
        buy_signal = True
        print(f"Buy Signal Triggered: Close {current_close:.5f} < VWAP {vwap:.5f} AND Close < VWAP_Lower_Band {vwap_lower_band:.5f} AND Bullish Candle.")

    # Sell Entry Conditions: Fade bullish spike towards VWAP
    # 1. LONDON_OPEN_TIME is TRUE
    # 2. CLOSE > VWAP
    # 3. CLOSE > VWAP_UPPER_BAND_1_ATR (calculated as vwap + SPIKE_ATR_MULTIPLIER * atr)
    # 4. CLOSE < OPEN (bearish candle)
    if is_london_open and \
       current_close > vwap and \
       current_close > vwap_upper_band and \
       current_close < current_open:
        sell_signal = True
        print(f"Sell Signal Triggered: Close {current_close:.5f} > VWAP {vwap:.5f} AND Close > VWAP_Upper_Band {vwap_upper_band:.5f} AND Bearish Candle.")

    # Execute trades
    if buy_signal:
        if has_sell_position:
            print(f"Closing existing SELL position before BUY entry at {current_close:.5f}.")
            for pos in positions:
                if pos.type == mt5.ORDER_TYPE_SELL:
                    close_position(pos, mt5.symbol_info_tick(SYMBOL).bid, "Close before Buy")
            time.sleep(1) 
            positions = get_open_positions(SYMBOL)
            has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in positions)

        if not has_buy_position and not has_sell_position:
            entry_price = mt5.symbol_info_tick(SYMBOL).ask
            if entry_price == 0:
                print("Failed to get ask price for buy order. Retrying...")
                return
            send_order(mt5.ORDER_TYPE_BUY, SYMBOL, LOT, entry_price, STOP_LOSS_POINTS, 0, "Fade London Spike Buy")
            time.sleep(1) # Avoid rapid re-entry

    elif sell_signal:
        if has_buy_position:
            print(f"Closing existing BUY position before SELL entry at {current_close:.5f}.")
            for pos in positions:
                if pos.type == mt5.ORDER_TYPE_BUY:
                    close_position(pos, mt5.symbol_info_tick(SYMBOL).ask, "Close before Sell")
            time.sleep(1)
            positions = get_open_positions(SYMBOL)
            has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in positions)

        if not has_sell_position and not has_buy_position:
            entry_price = mt5.symbol_info_tick(SYMBOL).bid
            if entry_price == 0:
                print("Failed to get bid price for sell order. Retrying...")
                return
            send_order(mt5.ORDER_TYPE_SELL, SYMBOL, LOT, entry_price, STOP_LOSS_POINTS, 0, "Fade London Spike Sell")
            time.sleep(1) # Avoid rapid re-entry


# --- Main Loop ---
def main():
    if not initialize_mt5():
        return

    # Map timeframe string to mt5 object
    global TIMEFRAME
    timeframe_map = {
        "M1": mt5.TIMEFRAME_M1, "M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30, "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1, "W1": mt5.TIMEFRAME_W1, "MN1": mt5.TIMEFRAME_MN1
    }
    TIMEFRAME = timeframe_map[TIMEFRAME_STR]

    last_bar_time = None
    tick_check_interval = 30 # Check for TP/SL and new bars every X seconds
    
    while True:
        try:
            current_rates = mt5.copy_rates_from_pos(SYMBOL, TIMEFRAME, 0, 1)
            if current_rates is None or len(current_rates) == 0:
                print(f"Failed to get current rates for {SYMBOL}, {TIMEFRAME_STR}: {mt5.last_error()}")
                time.sleep(tick_check_interval)
                continue

            current_bar_open_time = pd.to_datetime(current_rates[0]['time'], unit='s')

            if last_bar_time is None or current_bar_open_time > last_bar_time:
                print(f"New bar detected: {current_bar_open_time}")
                trade_logic()
                last_bar_time = current_bar_open_time
            else:
                # If no new bar, continuously check for dynamic TP/SL
                positions = get_open_positions(SYMBOL)
                if positions:
                    tick = mt5.symbol_info_tick(SYMBOL)
                    if tick is None or tick.bid == 0 or tick.ask == 0:
                        print(f"Failed to get current tick data for {SYMBOL}: {mt5.last_error()}")
                        time.sleep(tick_check_interval)
                        continue

                    # Re-calculate VWAP for TP check, ensuring it's for the current partial bar
                    # For M30, VWAP resets daily. If we are in the middle of a bar, VWAP calculation
                    # should consider all bars up to the last completed bar + the current partial bar.
                    # Getting 100 bars should include today's bars.
                    df_for_vwap_tp = get_historical_data(SYMBOL, TIMEFRAME, bars_count=100)
                    if df_for_vwap_tp is None:
                        time.sleep(tick_check_interval)
                        continue
                    current_vwap_for_tp, _, _, _ = calculate_vwap_and_bands(df_for_vwap_tp)
                    if current_vwap_for_tp is None:
                        time.sleep(tick_check_interval)
                        continue

                    for pos in positions:
                        # Close Buy at VWAP if current bid is >= VWAP
                        # JSON exit rule for buy: VWAP, left:BID, operator: >=
                        if pos.type == mt5.ORDER_TYPE_BUY and tick.bid >= current_vwap_for_tp:
                            print(f"Closing Buy position {pos.ticket} (TP at VWAP). Current Bid: {tick.bid:.5f}, VWAP: {current_vwap_for_tp:.5f}")
                            close_position(pos, tick.bid, "TP at VWAP (Buy)")
                        # Close Sell at VWAP if current ask is <= VWAP
                        # JSON exit rule for sell: VWAP, left:ASK, operator: <=
                        elif pos.type == mt5.ORDER_TYPE_SELL and tick.ask <= current_vwap_for_tp:
                            print(f"Closing Sell position {pos.ticket} (TP at VWAP). Current Ask: {tick.ask:.5f}, VWAP: {current_vwap_for_tp:.5f}")
                            close_position(pos, tick.ask, "TP at VWAP (Sell)")
                
                time.sleep(tick_check_interval)
        except Exception as e:
            print(f"An unexpected error occurred in main loop: {e}")
            time.sleep(60)

# --- Shutdown ---
def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shut down.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Script interrupted by user.")
    finally:
        shutdown_mt5()