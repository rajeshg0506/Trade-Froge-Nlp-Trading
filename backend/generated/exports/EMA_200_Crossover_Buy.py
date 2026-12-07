import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1 # 1D
EMA_PERIOD = 200

# Risk Management
RISK_PERCENT = 1.0 # 1% of balance
STOP_LOSS_PIPS = 0 # 0 means no stop loss set by strategy
TAKE_PROFIT_PIPS = 0 # 0 means no take profit set by strategy
MAX_POSITIONS = 1 # Maximum allowed open positions for this strategy

# Order Parameters
MAGIC_NUMBER = 123456789
COMMENT = "TradeForge_Strategy_EMA200Buy"

# --- MT5 Helper Functions ---

def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MT5")
        mt5.shutdown()
        return False
    print("MT5 initialized successfully.")
    # Optionally connect to a specific account
    # if not mt5.login(12345678, "your_password", "your_server"):
    #     print(f"Failed to connect to account: {mt5.last_error()}")
    #     mt5.shutdown()
    #     return False
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shutdown.")

def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}, error: {mt5.last_error()}")
        return None
    if not symbol_info.visible:
        if not mt5.symbol_select(symbol, True):
            print(f"Failed to select {symbol}, check if available in Market Watch. Error: {mt5.last_error()}")
            return None
        symbol_info = mt5.symbol_info(symbol)
    return symbol_info

def get_account_info():
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info. Error: {mt5.last_error()}")
        return None
    return account_info

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        print(f"Failed to get historical data for {symbol} on {timeframe}, error: {mt5.last_error()}")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_lot_size(symbol_info, account_info, risk_percent, stop_loss_pips):
    if symbol_info is None or account_info is None:
        return 0.0

    # If no stop loss is defined (0 pips), a traditional risk-based lot calculation isn't applicable.
    # In this case, we use the minimum allowed volume for the symbol.
    if stop_loss_pips == 0:
        lot = symbol_info.volume_min
        print(f"Warning: Stop loss is 0. Using minimum lot size ({lot}) as risk-based calculation is not possible.")
        return lot

    # Calculate lot size based on risk percentage and stop loss distance
    account_balance = account_info.balance
    risk_amount = account_balance * (risk_percent / 100)

    # Assuming 'stop_loss_pips' is the distance in points for the given symbol.
    # For XAUUSD (Gold), typically 1 point = $0.01. So, a move of 1 point costs $1 per lot (100 oz contract).
    # The 'value_per_point_per_lot' for XAUUSD in a USD account is usually 1.0 (USD per 1 point per 1 standard lot).
    value_per_point_per_lot = 1.0 

    # Calculate the monetary risk per lot
    loss_per_lot_at_sl = stop_loss_pips * value_per_point_per_lot

    if loss_per_lot_at_sl <= 0:
        print(f"Warning: Calculated loss per lot at SL is non-positive ({loss_per_lot_at_sl}). Using minimum lot size.")
        return symbol_info.volume_min

    calculated_lot = risk_amount / loss_per_lot_at_sl

    # Ensure lot size adheres to symbol specifications (min, max, step)
    lot = max(symbol_info.volume_min, round(calculated_lot / symbol_info.volume_step) * symbol_info.volume_step)
    lot = min(lot, symbol_info.volume_max)
    
    return lot

def get_open_positions(magic, symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        print(f"No positions found, error: {mt5.last_error()}")
        return []
    
    strategy_positions = [pos for pos in positions if pos.magic == magic]
    return strategy_positions

def send_order(symbol_info, order_type, lot, price, sl_pips, tp_pips, comment, magic):
    point = symbol_info.point
    
    # Prepare request with common fields
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_info.name,
        "volume": lot,
        "type": order_type,
        "price": price,
        "deviation": 20, # Max price deviation in points
        "magic": magic,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_RETURN, # Broker specific, adjust if needed
    }

    # Add SL and TP prices if they are defined (not 0)
    if order_type == mt5.ORDER_TYPE_BUY:
        if sl_pips > 0: request["sl"] = price - sl_pips * point
        if tp_pips > 0: request["tp"] = price + tp_pips * point
    elif order_type == mt5.ORDER_TYPE_SELL:
        if sl_pips > 0: request["sl"] = price + sl_pips * point
        if tp_pips > 0: request["tp"] = price - tp_pips * point

    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed. Retcode: {result.retcode}, Comment: {result.comment}")
        print(f"Request: {request}")
        if result.request:
            print(f"Request info: {result.request}")
    else:
        print(f"Order placed successfully. Deal: {result.deal}, Position: {result.order}")
    return result

# --- Main Trading Logic ---

def trade_logic():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        shutdown_mt5()
        return

    account_info = get_account_info()
    if account_info is None:
        shutdown_mt5()
        return

    print(f"Monitoring {SYMBOL} on {str(TIMEFRAME).split('.')[-1]} timeframe...")

    while True:
        try:
            # Fetch enough data for EMA calculation (EMA_PERIOD + enough bars for calculation start)
            df = get_historical_data(SYMBOL, TIMEFRAME, EMA_PERIOD + 10)
            if df.empty or len(df) < EMA_PERIOD + 1:
                print(f"Not enough historical data for {SYMBOL} on {TIMEFRAME}. Need at least {EMA_PERIOD + 1} bars. Retrying in 60 seconds...")
                time.sleep(60)
                continue

            # Calculate EMA
            df['EMA'] = ta.ema(df['close'], length=EMA_PERIOD)
            
            # Ensure EMA is calculated for the latest bar
            if df['EMA'].isnull().iloc[-1]:
                print("EMA not calculated for the latest bar. Not enough data or calculation issue. Retrying in 10 seconds...")
                time.sleep(10)
                continue

            latest_close = df['close'].iloc[-1]
            latest_ema = df['EMA'].iloc[-1]
            current_tick = mt5.symbol_info_tick(SYMBOL)
            if current_tick is None:
                print(f"Failed to get current tick for {SYMBOL}. Retrying in 10 seconds...")
                time.sleep(10)
                continue
            current_ask_price = current_tick.ask
            current_bid_price = current_tick.bid

            open_positions = get_open_positions(MAGIC_NUMBER, SYMBOL)
            num_buy_positions = len([pos for pos in open_positions if pos.type == mt5.ORDER_TYPE_BUY])

            # --- Entry Logic: Buy ---
            # Buy when the close price is above the 200-period EMA
            if latest_close > latest_ema:
                if num_buy_positions < MAX_POSITIONS:
                    lot_size = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, STOP_LOSS_PIPS)
                    if lot_size > 0:
                        print(f"BUY Signal: Close ({latest_close:.5f}) > EMA({EMA_PERIOD}) ({latest_ema:.5f}). Placing BUY order for {lot_size} lots.")
                        send_order(symbol_info, mt5.ORDER_TYPE_BUY, lot_size, current_ask_price, STOP_LOSS_PIPS, TAKE_PROFIT_PIPS, COMMENT, MAGIC_NUMBER)
                    else:
                        print("Calculated lot size is zero or invalid, not placing buy order.")
                else:
                    print(f"BUY Signal detected, but already have {num_buy_positions} BUY positions. Waiting...")
            else:
                print(f"No BUY Signal: Close ({latest_close:.5f}) <= EMA({EMA_PERIOD}) ({latest_ema:.5f}).")

        except Exception as e:
            print(f"An error occurred in trade_logic loop: {e}")
            # Consider adding more specific error handling or logging here

        time.sleep(10) # Check every 10 seconds, adjust as needed based on timeframe

    shutdown_mt5()

# --- Entry Point ---
if __name__ == "__main__":
    trade_logic()
