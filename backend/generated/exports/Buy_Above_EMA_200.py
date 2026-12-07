import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime, timedelta
import time

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
TIMEFRAME_NAME = "D1"
LOT_SIZE_RISK_PERCENT = 1.0 # 1% risk per trade
MAX_POSITIONS = 1

# Default SL/TP if not defined in strategy (in points for lot calculation)
# For XAUUSD, 100 points = 10 pips
DEFAULT_STOP_LOSS_POINTS = 300 # 30 pips
DEFAULT_TAKE_PROFIT_POINTS = 600 # 60 pips (1:2 R:R)

# --- MT5 Initialization and Login ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    # Connect to a specific account if needed
    # if not mt5.login(ACCOUNT_NUMBER, password=PASSWORD, server=SERVER):
    #     print(f"Failed to connect to account {ACCOUNT_NUMBER}: {mt5.last_error()}")
    #     mt5.shutdown()
    #     return False
    print("MT5 initialized and connected.")
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shutdown.")

# --- Symbol Information ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}, error code: {mt5.last_error()}")
        return None
    if not symbol_info.visible:
        print(f"Symbol {symbol} is not visible, trying to select it...")
        if not mt5.symbol_select(symbol, True):
            print(f"Failed to select symbol {symbol}, error code: {mt5.last_error()}")
            return None
        symbol_info = mt5.symbol_info(symbol) # Re-get info after selection
        if symbol_info is None:
            return None
    
    print(f"Symbol Info for {symbol}:")
    print(f"  Digits: {symbol_info.digits}")
    print(f"  Point: {symbol_info.point}")
    print(f"  Trade contract size: {symbol_info.trade_contract_size}")
    print(f"  Volume Min: {symbol_info.volume_min}")
    print(f"  Volume Max: {symbol_info.volume_max}")
    print(f"  Volume Step: {symbol_info.volume_step}")
    return symbol_info

# --- Data Retrieval ---
def get_historical_data(symbol, timeframe, num_candles):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, num_candles)
    if rates is None:
        print(f"Failed to get rates for {symbol} on {timeframe}, error code: {mt5.last_error()}")
        return pd.DataFrame()
    if not rates.size:
        print(f"No rates retrieved for {symbol} on {timeframe}.")
        return pd.DataFrame()
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

# --- Indicator Calculations ---
def calculate_indicators(df):
    # EMA 200
    df['EMA_200'] = ta.ema(df['close'], length=200)
    return df

# --- Lot Size Calculation ---
def calculate_lot_size(symbol_info, current_price, stop_loss_points):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info: {mt5.last_error()}")
        return 0.0
    
    balance = account_info.balance
    if balance <= 0:
        print("Account balance is zero or negative.")
        return 0.0
    
    risk_amount = balance * (LOT_SIZE_RISK_PERCENT / 100)
    
    # Convert stop_loss_points to price difference
    # For XAUUSD, a point is 0.01. So, 200 points = 2.00 USD.
    # For Forex pairs like EURUSD, a point is 0.00001. So, 200 points = 0.00200 USD.
    stop_loss_price_diff = stop_loss_points * symbol_info.point
    
    if stop_loss_price_diff == 0:
        print("Stop loss price difference is zero, cannot calculate lot size.")
        return 0.0

    # Calculate value of 1 lot (e.g., 100,000 for standard forex, or contract size for XAUUSD)
    # For XAUUSD, contract size is 100. So 1 lot = 100 oz of Gold.
    # Profit/Loss per lot per point = symbol_info.trade_contract_size * symbol_info.point
    # Cost of 1 lot if SL hit = symbol_info.trade_contract_size * stop_loss_price_diff
    
    # Risk per lot in currency terms
    risk_per_lot = symbol_info.trade_contract_size * stop_loss_price_diff
    
    if risk_per_lot <= 0:
        print("Risk per lot is zero or negative.")
        return 0.0
    
    # Calculate raw lot size
    lots = risk_amount / risk_per_lot

    # Adjust lot size to MT5's volume rules
    lots = round(lots / symbol_info.volume_step) * symbol_info.volume_step
    
    # Ensure lot size is within min/max
    lots = max(symbol_info.volume_min, min(lots, symbol_info.volume_max))
    
    return round(lots, 2) # Round to 2 decimal places for typical lot sizes

# --- Position Management ---
def get_open_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        return []
    return list(positions)

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).ask if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).bid,
        "deviation": 20, # Slippage in points
        "magic": 202307,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position.ticket}: {result.comment}, retcode: {result.retcode}")
    else:
        print(f"Position {position.ticket} closed successfully.")
    return result

# --- Order Execution ---
def send_order(symbol_info, order_type, lots, current_price, stop_loss_price, take_profit_price):
    point = symbol_info.point
    deviation = 20 # Slippage in points
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_info.name,
        "volume": lots,
        "type": order_type,
        "price": current_price,
        "deviation": deviation,
        "magic": 202307,
        "comment": "TradeForge",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill (or IOC/RETURN)
    }

    if stop_loss_price > 0:
        request["sl"] = stop_loss_price
    if take_profit_price > 0:
        request["tp"] = take_profit_price

    print(f"Sending order: {request}")
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed: {result.comment}, retcode: {result.retcode}")
        if result.request:
            print(f"Request details: {result.request}")
        if result.deal:
            print(f"Deal details: {result.deal}")
        if result.order:
            print(f"Order details: {result.order}")
    else:
        print(f"Order placed successfully! Deal: {result.deal}, Order: {result.order}")
    return result

# --- Main Strategy Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        shutdown_mt5()
        return

    # Main trading loop
    while True:
        print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Checking for signals on {SYMBOL} {TIMEFRAME_NAME}...")
        
        # Get historical data for indicator calculation
        # Need enough candles for EMA_200 + a few for buffer
        df = get_historical_data(SYMBOL, TIMEFRAME, 250)
        if df.empty or len(df) < 201: # 200 for EMA + 1 for current bar
            print("Not enough historical data to calculate indicators. Waiting...")
            time.sleep(60)
            continue

        # Calculate indicators
        df = calculate_indicators(df)
        
        # Get the latest complete candle data (second to last row for closed candle)
        last_closed_candle = df.iloc[-2]
        current_price = mt5.symbol_info_tick(SYMBOL).last if mt5.symbol_info_tick(SYMBOL).last > 0 else mt5.symbol_info_tick(SYMBOL).bid
        if current_price == 0:
            print("Could not get current price. Skipping.")
            time.sleep(10)
            continue

        ema_200 = last_closed_candle['EMA_200']
        close_price = last_closed_candle['close']

        if pd.isna(ema_200):
            print("EMA_200 is not available yet. Waiting for more data.")
            time.sleep(60)
            continue

        print(f"Latest Close: {close_price:.{symbol_info.digits}f}, EMA_200: {ema_200:.{symbol_info.digits}f}")

        buy_signal = False
        if close_price > ema_200:
            buy_signal = True
            print("Buy signal detected: Close price is above EMA 200.")

        open_positions = get_open_positions(SYMBOL)
        current_buy_positions = [pos for pos in open_positions if pos.type == mt5.ORDER_TYPE_BUY]
        current_sell_positions = [pos for pos in open_positions if pos.type == mt5.ORDER_TYPE_SELL]

        # --- Entry Logic ---
        if buy_signal:
            if len(current_buy_positions) < MAX_POSITIONS:
                print("No active BUY positions or max positions not reached. Attempting to open BUY trade.")

                # Ensure no opposing SELL positions before opening BUY
                if current_sell_positions:
                    print(f"Closing {len(current_sell_positions)} opposing SELL positions before opening BUY.")
                    for pos in current_sell_positions:
                        close_position(pos)
                    time.sleep(2) # Give some time for orders to process
                    # Re-check positions after closing
                    open_positions = get_open_positions(SYMBOL)
                    current_sell_positions = [pos for pos in open_positions if pos.type == mt5.ORDER_TYPE_SELL]
                    if current_sell_positions: # If still open, something went wrong, retry next cycle
                        print("Failed to close all SELL positions. Retrying in next cycle.")
                        time.sleep(60) 
                        continue

                # Calculate SL/TP for the new order
                # Using current_price for SL/TP calculation base
                stop_loss_price = current_price - (DEFAULT_STOP_LOSS_POINTS * symbol_info.point)
                take_profit_price = current_price + (DEFAULT_TAKE_PROFIT_POINTS * symbol_info.point)

                # Recalculate lot size based on potential stop loss in points
                lots = calculate_lot_size(symbol_info, current_price, DEFAULT_STOP_LOSS_POINTS)
                
                if lots > 0:
                    send_order(symbol_info, mt5.ORDER_TYPE_BUY, lots, current_price, stop_loss_price, take_profit_price)
                else:
                    print("Calculated lot size is 0 or less. Not opening trade.")
            else:
                print("Already have active BUY positions. No new entry.")
        else:
            print("No buy signal.")
        
        # Sleep for a period before checking again (e.g., 1 hour for daily timeframe)
        time.sleep(3600) 

    shutdown_mt5()

# --- Run the strategy ---
if __name__ == "__main__":
    run_strategy()
