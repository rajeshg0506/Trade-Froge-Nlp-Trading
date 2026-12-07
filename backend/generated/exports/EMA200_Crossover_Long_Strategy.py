import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import time
from datetime import datetime

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1 # D1 for 1 Day
HISTORY_BARS = 250  # Needed for EMA200 calculation (200 + some buffer)
REFRESH_RATE_SECONDS = 300 # Check every 5 minutes (adjust for D1 timeframe)

# Risk Management
RISK_PER_TRADE_PERCENT = 1.0 # Risk 1% of equity per trade
STOP_LOSS_FACTOR = 0.01      # 1% of entry price for stop loss
TAKE_PROFIT_FACTOR = 0.02    # 2% of entry price for take profit

# Indicator Periods
EMA_PERIOD = 200

def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MT5, error code:", mt5.last_error())
        return False
    if not mt5.login(): # If credentials are not stored, uncomment and add login details
        print("Failed to connect to MT5 account, error code:", mt5.last_error())
        mt5.shutdown()
        return False
    print("MT5 initialized and connected.")
    return True

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        print(f"No rates data for {symbol}, {timeframe}")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_indicators(df):
    df['ema200'] = ta.ema(df['close'], length=EMA_PERIOD)
    return df

def calculate_lot_size(symbol, risk_percent, stop_loss_factor, entry_price):
    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info.")
        return 0.0

    equity = account_info.equity
    risk_amount_usd = equity * (risk_percent / 100.0)

    # Calculate stop loss distance in points
    stop_loss_price = entry_price * (1 - stop_loss_factor)
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}.")
        return 0.0
    
    point = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    
    if point == 0 or tick_value == 0: # Avoid division by zero
        print("Invalid point or tick_value for symbol.")
        return 0.0

    distance_in_points = abs(entry_price - stop_loss_price) / point
    
    if distance_in_points == 0:
        print("Stop loss distance is zero, cannot calculate lot size.")
        return 0.0

    # Risk per lot in USD
    # For XAUUSD, 1 lot = 100 units. tick_value is for 1 unit, so we need contract size.
    # Or better, risk_per_lot = distance_in_points * tick_value * (contract_size / 1 lot equivalent) -> this becomes complicated quickly.
    # Let's use simpler approach: how many USD for 1 point move for 1 lot.
    # For XAUUSD, typically 1 point is $1 per lot (if 1 point = 0.01). If symbol.point = 0.01, tick_value is price change per unit. 
    # A safer approach for XAUUSD where point is typically $0.01: 
    # 1 lot of XAUUSD is 100 ounces. If price moves 1$, 1 lot moves 100$.
    # If SL is 1% of entry (e.g., 20$ at 2000$), then risk per lot is 100 units * 20$ = 2000$.
    # This is not correct. Risk per lot is `distance_in_points * tick_value * contract_size_per_lot`

    # The standard way to calculate risk_per_lot is: (SL_in_points * mt5.symbol_info(symbol).trade_tick_value) 
    # This `trade_tick_value` is the monetary value of a tick for ONE unit of volume.
    # We need to consider the contract size to get risk_per_lot.
    contract_size = symbol_info.trade_contract_size if symbol_info.trade_contract_size > 0 else 100.0 # Default to 100 for XAUUSD
    
    # This calculation assumes tick_value is per 1 unit of contract, not per lot.
    # So, for 1 lot (e.g. 100 units), the value is tick_value * contract_size
    risk_per_lot_usd = distance_in_points * tick_value * contract_size

    if risk_per_lot_usd == 0:
        print("Risk per lot is zero, cannot calculate lot size.")
        return 0.0

    lot_size = risk_amount_usd / risk_per_lot_usd

    # Adjust lot size to be within allowed min/max/step
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    lot_size = max(min_volume, round(lot_size / volume_step) * volume_step)
    lot_size = min(max_volume, lot_size)

    return lot_size

def get_open_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    return list(positions)

def send_order(symbol, order_type, volume, price, stop_loss, take_profit, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": order_type,
        "price": price,
        "sl": stop_loss,
        "tp": take_profit,
        "deviation": mt5.symbol_info(symbol).spread * 10, # Allow some deviation
        "magic": 202305, # Unique identifier for strategy
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC, # Good till cancel
        "type_filling": mt5.ORDER_FILLING_FOK, # Fill or Kill
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed: {mt5.last_error()}. Retcode: {result.retcode}")
        print(f"Request: {request}")
        print(f"Result: {result}")
        return False
    else:
        print(f"Order successful! Type: {order_type}, Volume: {volume}, Price: {price}")
        return True

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": position.ticket,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.POSITION_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": mt5.symbol_info(position.symbol).spread * 10,
        "magic": 202305,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Position close failed: {mt5.last_error()}. Retcode: {result.retcode}")
        print(f"Request: {request}")
        print(f"Result: {result}")
        return False
    else:
        print(f"Position {position.ticket} closed successfully.")
        return True

def main_loop():
    if not initialize_mt5():
        return

    try:
        while True:
            df = get_historical_data(SYMBOL, TIMEFRAME, HISTORY_BARS)
            if df.empty or 'close' not in df.columns or len(df) < EMA_PERIOD:
                print("Not enough data to calculate indicators.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            df = calculate_indicators(df)

            # Ensure indicators are calculated and available
            if df['ema200'].isnull().iloc[-1]:
                print("EMA200 not yet calculated for the latest bar.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            current_close = df['close'].iloc[-1]
            current_ema200 = df['ema200'].iloc[-1]
            
            if current_ema200 is None:
                print("EMA200 is None for the latest bar.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            buy_signal = current_close > current_ema200
            close_long_signal = current_close < current_ema200

            open_positions = get_open_positions(SYMBOL)
            has_long_position = any(p.type == mt5.POSITION_TYPE_BUY for p in open_positions)

            tick = mt5.symbol_info_tick(SYMBOL)
            if tick is None:
                print(f"Failed to get tick info for {SYMBOL}.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue
            
            ask_price = tick.ask
            bid_price = tick.bid
            
            # --- Entry Logic (Buy) ---
            if buy_signal and not has_long_position:
                print(f"BUY Signal detected: Close ({current_close}) > EMA200 ({current_ema200})")
                lot_size = calculate_lot_size(SYMBOL, RISK_PER_TRADE_PERCENT, STOP_LOSS_FACTOR, ask_price)
                if lot_size > 0:
                    stop_loss_price = ask_price * (1 - STOP_LOSS_FACTOR)
                    take_profit_price = ask_price * (1 + TAKE_PROFIT_FACTOR)
                    send_order(SYMBOL, mt5.ORDER_TYPE_BUY, lot_size, ask_price, stop_loss_price, take_profit_price, "EMA200 Buy")
                else:
                    print("Calculated lot size is zero or invalid. Cannot place order.")

            # --- Exit Logic (Long Positions) ---
            if close_long_signal and has_long_position:
                print(f"CLOSE LONG Signal detected: Close ({current_close}) < EMA200 ({current_ema200})")
                for pos in open_positions:
                    if pos.type == mt5.POSITION_TYPE_BUY:
                        close_position(pos)
                        break # Close only one position if multiple exist, adjust if strategy allows multiple

            time.sleep(REFRESH_RATE_SECONDS)

    except Exception as e:
        print(f"An error occurred in the main loop: {e}")
    finally:
        print("Shutting down MT5...")
        mt5.shutdown()

if __name__ == "__main__":
    main_loop()
