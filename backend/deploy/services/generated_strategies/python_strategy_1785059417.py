import logging
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import math
from kiteconnect import KiteConnect
import sys

# --- Configuration ---
# IMPORTANT: Fill these details before running the strategy
API_KEY = "YOUR_API_KEY"
API_SECRET = "YOUR_API_SECRET"
ACCESS_TOKEN = "YOUR_ACCESS_TOKEN" # Obtain this from a separate login flow or Kite Connect login URL

SYMBOL = "RELIANCE"
TIMEFRAME = "day" # KiteConnect uses "day" for 1D candles
EMA_PERIOD = 50

# Trading Parameters
PAPER_TRADING = True # Set to False for live trading. If True, no orders will be placed.
CAPITAL = 100000.0 # Example capital for position sizing calculations
RISK_PER_TRADE_PERCENT = 0.01 # 1% of CAPITAL to risk per trade
POSITION_SIZE_PERCENT = 0.01 # 1% of CAPITAL value to allocate to position
STOP_LOSS_PERCENTAGE_OF_ENTRY = 0.005 # 0.5% below entry price
TAKE_PROFIT_PERCENTAGE_OF_ENTRY = 0.01 # 1% above entry price
TRADE_QUANTITY_TICK_SIZE = 1 # Minimum tradable quantity for the symbol

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[
                        logging.FileHandler("tradeforge_strategy.log", mode='a'), # Append logs
                        logging.StreamHandler(sys.stdout)
                    ])
logger = logging.getLogger()

# --- Global Variables ---
kite = None
instrument_token = None
# State variables for position management
long_position_exists = False
current_position_quantity = 0
current_position_avg_price = 0.0
active_sl_order_id = None
active_tp_order_id = None
last_trade_timestamp = None # To prevent rapid re-entry/exit if condition fluctuates

# --- KiteConnect Initialization & Authentication ---
def initialize_kite():
    global kite
    global ACCESS_TOKEN
    try:
        kite = KiteConnect(api_key=API_KEY)
        if not ACCESS_TOKEN or ACCESS_TOKEN == "YOUR_ACCESS_TOKEN":
            # This part is for initial token generation or if ACCESS_TOKEN expires.
            # In a deployed strategy, ACCESS_TOKEN is usually pre-obtained and set.
            # If you need to generate a new token:
            logger.info(f"Please visit this URL to generate access token: {kite.login_url()}")
            request_token = input("Enter the request token obtained from the URL: ")
            data = kite.generate_session(request_token, api_secret=API_SECRET)
            ACCESS_TOKEN = data["access_token"]
            logger.info(f"Generated new ACCESS_TOKEN: {ACCESS_TOKEN}. Please update ACCESS_TOKEN in your script for future runs.")
        
        kite.set_access_token(ACCESS_TOKEN)
        logger.info("KiteConnect initialized successfully.")
        return True
    except Exception as e:
        logger.error(f"Error initializing KiteConnect: {e}")
        return False

# --- Instrument Lookup ---
def get_instrument_token(symbol):
    global instrument_token
    try:
        instruments = kite.instruments(exchange="NSE") # Assuming NSE for Stocks
        for inst in instruments:
            if inst['tradingsymbol'] == symbol and inst['exchange'] == "NSE":
                instrument_token = inst['instrument_token']
                logger.info(f"Found instrument token for {symbol}: {instrument_token}")
                return instrument_token
        logger.error(f"Instrument token not found for {symbol} on NSE.")
        return None
    except Exception as e:
        logger.error(f"Error fetching instruments: {e}")
        return None

# --- Historical Candle Download ---
def get_historical_data(inst_token, timeframe, num_days=100):
    """
    Downloads historical data for the given instrument and timeframe.
    Fetches more days than required for EMA calculation buffer.
    """
    try:
        to_date = datetime.now()
        from_date = to_date - timedelta(days=num_days + EMA_PERIOD * 2) # Fetch enough data for EMA
        
        data = kite.historical_data(inst_token, from_date.strftime("%Y-%m-%d"), to_date.strftime("%Y-%m-%d"), timeframe)
        df = pd.DataFrame(data)
        if df.empty:
            logger.warning(f"No historical data for {inst_token} in the last {num_days} days.")
            return None
        df.set_index('date', inplace=True)
        df.sort_index(inplace=True)
        return df
    except Exception as e:
        logger.error(f"Error fetching historical data: {e}")
        return None

# --- Indicator Calculation (EMA) ---
def calculate_ema(df, period):
    """
    Calculates Exponential Moving Average (EMA) for the given DataFrame.
    Returns the EMA value of the last complete candle.
    """
    if df is None or df.empty or 'close' not in df.columns:
        logger.warning("Invalid DataFrame for EMA calculation.")
        return None
    
    # Ensure there are enough data points for the EMA calculation
    if len(df) < period:
        logger.warning(f"Not enough data points ({len(df)}) for EMA period {period}.")
        return None

    df['EMA'] = df['close'].ewm(span=period, adjust=False).mean()
    return df['EMA'].iloc[-1] # Return the EMA value for the last complete candle

# --- Live LTP Fetching ---
def get_ltp(inst_token):
    """Fetches the Last Traded Price for the given instrument token."""
    try:
        ltp_data = kite.ltp(inst_token)
        if ltp_data and inst_token in ltp_data:
            return ltp_data[inst_token]['last_price']
        return None
    except Exception as e:
        logger.error(f"Error fetching LTP for {inst_token}: {e}")
        return None

# --- Position Checking ---
def get_current_positions():
    """Fetches current positions and updates global state."""
    global long_position_exists, current_position_quantity, current_position_avg_price
    
    try:
        positions = kite.positions()
        current_quantity_check = 0
        current_avg_price_check = 0.0

        for pos in positions.get('overall', []): # Check 'overall' for holdings and intraday
            if pos['instrument_token'] == instrument_token:
                current_quantity_check = pos['quantity']
                current_avg_price_check = pos['average_price']
                break
        
        if current_quantity_check > 0:
            long_position_exists = True
            current_position_quantity = current_quantity_check
            current_position_avg_price = current_avg_price_check
            logger.info(f"Current long position for {SYMBOL}: {current_position_quantity} shares at avg price {current_position_avg_price:.2f}.")
        elif current_quantity_check < 0:
            logger.warning(f"Unexpected short position for {SYMBOL}: {current_quantity_check} shares. This strategy only supports long positions. Attempting to close it.")
            # For robustness, try to close unexpected short positions
            place_order(SYMBOL, "BUY", abs(current_quantity_check), "MARKET", product="CNC")
            long_position_exists = False
            current_position_quantity = 0
            current_position_avg_price = 0.0
        else:
            long_position_exists = False
            current_position_quantity = 0
            current_position_avg_price = 0.0
            logger.info(f"No active long position for {SYMBOL}.")
            
        return long_position_exists, current_position_quantity, current_position_avg_price
            
    except Exception as e:
        logger.error(f"Error fetching positions: {e}")
        return False, 0, 0.0

# --- Order Management ---
def get_pending_orders():
    """Checks for pending SL/TP orders based on their stored IDs."""
    global active_sl_order_id, active_tp_order_id
    current_pending_sl = False
    current_pending_tp = False
    
    try:
        orders = kite.orders()
        found_sl_id = False
        found_tp_id = False

        for order in orders:
            if order['status'] in ['OPEN', 'PENDING']:
                if active_sl_order_id and order['order_id'] == active_sl_order_id:
                    current_pending_sl = True
                    found_sl_id = True
                if active_tp_order_id and order['order_id'] == active_tp_order_id:
                    current_pending_tp = True
                    found_tp_id = True
        
        # If order IDs were set but are no longer found or active, clear them
        if active_sl_order_id and not found_sl_id:
            logger.info(f"SL order {active_sl_order_id} no longer pending or completed. Clearing ID.")
            active_sl_order_id = None
        if active_tp_order_id and not found_tp_id:
            logger.info(f"TP order {active_tp_order_id} no longer pending or completed. Clearing ID.")
            active_tp_order_id = None

        return current_pending_sl, current_pending_tp

    except Exception as e:
        logger.error(f"Error fetching pending orders: {e}")
        return False, False

def cancel_pending_orders():
    """Cancels all currently tracked SL and TP orders."""
    global active_sl_order_id, active_tp_order_id
    
    if active_sl_order_id:
        try:
            kite.cancel_order(order_id=active_sl_order_id, variety="regular")
            logger.info(f"Cancelled SL order: {active_sl_order_id}")
            active_sl_order_id = None
        except Exception as e:
            logger.error(f"Error cancelling SL order {active_sl_order_id}: {e}")
    
    if active_tp_order_id:
        try:
            kite.cancel_order(order_id=active_tp_order_id, variety="regular")
            logger.info(f"Cancelled TP order: {active_tp_order_id}")
            active_tp_order_id = None
        except Exception as e:
            logger.error(f"Error cancelling TP order {active_tp_order_id}: {e}")

# --- Rounding to Nearest Tick ---
def round_to_nearest_tick(price, tick_size=0.05):
    """Rounds a price to the nearest multiple of tick_size (e.g., 0.05 for most NSE stocks)."""
    return round(round(price / tick_size) * tick_size, 2)

# --- Order Placement Wrapper ---
def place_order(symbol, transaction_type, quantity, order_type, price=None, trigger_price=None, product="CNC", variety="regular"):
    """
    Wrapper function to place orders with error handling and paper trading mode.
    Note: For SL orders, `order_type` should be "SL" and `price` (limit price) and `trigger_price` are required.
    For SL-M orders, `order_type` should be "SL-M" and only `trigger_price` is required.
    For LIMIT orders, `order_type` is "LIMIT" and `price` is required.
    For MARKET orders, `order_type` is "MARKET".
    """
    if PAPER_TRADING:
        log_msg = f"[PAPER TRADE] Intended order: {transaction_type} {quantity} {symbol} at {order_type}"
        if price: log_msg += f" price {price}"
        if trigger_price: log_msg += f" trigger {trigger_price}"
        logger.info(log_msg)
        return {"status": "success", "order_id": f"PAPER_ORDER_ID_{int(time.time())}"} # Simulate success with unique ID
    
    try:
        order_params = {
            "variety": variety,
            "exchange": "NSE", # Assuming NSE for stocks
            "tradingsymbol": symbol,
            "transaction_type": transaction_type,
            "quantity": int(quantity),
            "product": product,
            "order_type": order_type,
        }

        if order_type == "LIMIT" or order_type == "SL":
            if price is None: raise ValueError("Price is required for LIMIT or SL orders.")
            order_params["price"] = round_to_nearest_tick(price)

        if order_type == "SL" or order_type == "SL-M":
            if trigger_price is None: raise ValueError("Trigger price is required for SL or SL-M orders.")
            order_params["trigger_price"] = round_to_nearest_tick(trigger_price)

        # Clean up None values (though should be handled by logic above)
        order_params = {k: v for k, v in order_params.items() if v is not None}
        
        order_id = kite.place_order(**order_params)
        logger.info(f"Order placed successfully: {order_id} - {transaction_type} {quantity} {symbol} ({order_type})")
        return {"status": "success", "order_id": order_id}
    except Exception as e:
        logger.error(f"Error placing order for {symbol}: {e} - Params: {order_params}")
        return {"status": "error", "message": str(e)}

# --- Position Sizing and Risk Management ---
def calculate_trade_quantity(entry_price):
    """
    Calculates the quantity to trade based on capital, risk per trade,
    position size percentage, and entry price.
    """
    if entry_price <= 0:
        logger.error("Entry price must be positive for quantity calculation.")
        return 0

    # Calculate max quantity based on risk per trade
    # This strategy uses a fixed stop-loss percentage from entry
    stop_loss_price_for_calc = entry_price * (1 - STOP_LOSS_PERCENTAGE_OF_ENTRY)
    risk_per_share = entry_price - stop_loss_price_for_calc
    
    if risk_per_share <= 0:
        logger.warning(f"Risk per share ({risk_per_share:.2f}) is non-positive or too small. Defaulting to position size only for quantity calculation.")
        max_quantity_by_risk = float('inf') # Effectively removes risk-based cap
    else:
        max_risk_amount_allowed = CAPITAL * RISK_PER_TRADE_PERCENT
        max_quantity_by_risk = math.floor(max_risk_amount_allowed / risk_per_share)
        logger.info(f"Max quantity by risk ({max_risk_amount_allowed:.2f} / {risk_per_share:.2f}): {max_quantity_by_risk}")

    # Calculate max quantity based on position size percentage (max capital allocated to trade)
    max_investment_allowed = CAPITAL * POSITION_SIZE_PERCENT
    max_quantity_by_investment = math.floor(max_investment_allowed / entry_price)
    logger.info(f"Max quantity by investment ({max_investment_allowed:.2f} / {entry_price:.2f}): {max_quantity_by_investment}")

    final_quantity = min(max_quantity_by_risk, max_quantity_by_investment)
    
    # Ensure quantity is a multiple of TRADE_QUANTITY_TICK_SIZE
    final_quantity = math.floor(final_quantity / TRADE_QUANTITY_TICK_SIZE) * TRADE_QUANTITY_TICK_SIZE
    
    if final_quantity <= 0:
        logger.warning(f"Calculated quantity is zero or negative ({final_quantity}). Not placing trade.")
    
    return int(final_quantity)

# --- Main Strategy Loop ---
def run_strategy():
    global long_position_exists, current_position_quantity, current_position_avg_price
    global active_sl_order_id, active_tp_order_id, last_trade_timestamp

    if not initialize_kite():
        logger.critical("Failed to initialize KiteConnect. Exiting strategy.")
        return

    if not get_instrument_token(SYMBOL):
        logger.critical(f"Failed to find instrument token for {SYMBOL}. Exiting strategy.")
        return

    running = True
    while running:
        try:
            current_time = datetime.now()
            
            # Operate only during Indian market hours (example: 9:15 AM to 3:30 PM IST)
            if not (current_time.hour == 9 and current_time.minute >= 15) and \
               not (current_time.hour > 9 and current_time.hour < 15) and \
               not (current_time.hour == 15 and current_time.minute <= 30):
                logger.info("Market is closed or not within active trading hours. Waiting...")
                time.sleep(300) # Sleep for 5 minutes
                continue

            # Fetch historical data and calculate EMA
            df_hist = get_historical_data(instrument_token, TIMEFRAME)
            if df_hist is None or df_hist.empty:
                logger.warning("Could not get historical data. Skipping iteration.")
                time.sleep(60)
                continue
            
            latest_ema = calculate_ema(df_hist, EMA_PERIOD)
            if latest_ema is None:
                logger.warning("Could not calculate EMA. Skipping iteration.")
                time.sleep(60)
                continue
            
            # Use the close of the last complete daily candle for signal generation
            last_close_price = df_hist['close'].iloc[-1] 
            
            ltp = get_ltp(instrument_token)
            if ltp is None:
                logger.warning("Could not get LTP. Skipping iteration.")
                time.sleep(30)
                continue

            logger.info(f"Current LTP for {SYMBOL}: {ltp:.2f} | Last Close: {last_close_price:.2f} | EMA({EMA_PERIOD}): {latest_ema:.2f}")

            # Update position and order status
            _, _, _ = get_current_positions() # Updates global vars: long_position_exists, current_position_quantity, current_position_avg_price
            pending_sl, pending_tp = get_pending_orders() # Updates global vars: active_sl_order_id, active_tp_order_id

            # --- Signal Generation & Order Execution ---
            
            # BUY Signal: Last daily close is above EMA 50
            buy_signal_active = last_close_price > latest_ema

            if buy_signal_active:
                if not long_position_exists:
                    # Prevent rapid re-entry within a cooldown period (e.g., 5 minutes)
                    if last_trade_timestamp is None or (current_time - last_trade_timestamp).total_seconds() > 300:
                        logger.info(f"BUY signal active: Last Close ({last_close_price:.2f}) > EMA({EMA_PERIOD}) ({latest_ema:.2f}). Preparing to BUY.")
                        
                        quantity_to_trade = calculate_trade_quantity(ltp)
                        if quantity_to_trade > 0:
                            # Place BUY MARKET order
                            buy_order_result = place_order(SYMBOL, "BUY", quantity_to_trade, "MARKET", product="CNC")
                            if buy_order_result['status'] == 'success':
                                logger.info(f"Successfully placed BUY order for {quantity_to_trade} shares of {SYMBOL}.")
                                last_trade_timestamp = current_time # Reset cooldown timer

                                # It's best to wait for the position to reflect before placing SL/TP
                                # For simplicity, we assume market order fills immediately and use LTP as entry for SL/TP
                                # A more robust solution would poll `get_positions` until the quantity reflects.
                                # For now, we'll assume LTP as fill price.
                                entry_price_for_sl_tp = ltp 
                                
                                # Calculate SL and TP prices
                                sl_price = round_to_nearest_tick(entry_price_for_sl_tp * (1 - STOP_LOSS_PERCENTAGE_OF_ENTRY))
                                tp_price = round_to_nearest_tick(entry_price_for_sl_tp * (1 + TAKE_PROFIT_PERCENTAGE_OF_ENTRY))
                                
                                # Place SL order (SELL SL order) - Trigger and Limit price same for simple SL
                                sl_order_result = place_order(SYMBOL, "SELL", quantity_to_trade, "SL", price=sl_price, trigger_price=sl_price, product="CNC", variety="regular")
                                if sl_order_result['status'] == 'success':
                                    active_sl_order_id = sl_order_result['order_id']
                                    logger.info(f"Successfully placed SL order at {sl_price} (trigger: {sl_price})")
                                else:
                                    logger.error(f"Failed to place SL order: {sl_order_result['message']}")

                                # Place TP order (SELL LIMIT order)
                                tp_order_result = place_order(SYMBOL, "SELL", quantity_to_trade, "LIMIT", price=tp_price, product="CNC", variety="regular")
                                if tp_order_result['status'] == 'success':
                                    active_tp_order_id = tp_order_result['order_id']
                                    logger.info(f"Successfully placed TP order at {tp_price}")
                                else:
                                    logger.error(f"Failed to place TP order: {tp_order_result['message']}")
                            else:
                                logger.error(f"Failed to place BUY order: {buy_order_result['message']}")
                        else:
                            logger.warning("Calculated quantity is zero, not placing BUY order.")
                    else:
                        logger.info("Buy signal active, but waiting for cooldown period to prevent duplicate entry.")
                else:
                    logger.info(f"Long position already exists for {SYMBOL}. Monitoring SL/TP. Quantity: {current_position_quantity}")
                    # If position exists but SL/TP orders are missing, re-place them
                    if not pending_sl and current_position_quantity > 0:
                        logger.warning("SL order not found for existing position. Attempting to place a new one.")
                        sl_price = round_to_nearest_tick(current_position_avg_price * (1 - STOP_LOSS_PERCENTAGE_OF_ENTRY))
                        sl_order_result = place_order(SYMBOL, "SELL", current_position_quantity, "SL", price=sl_price, trigger_price=sl_price, product="CNC", variety="regular")
                        if sl_order_result['status'] == 'success':
                            active_sl_order_id = sl_order_result['order_id']
                            logger.info(f"Re-placed SL order at {sl_price} (trigger: {sl_price})")
                        else:
                            logger.error(f"Failed to re-place SL order: {sl_order_result['message']}")
                    
                    if not pending_tp and current_position_quantity > 0:
                        logger.warning("TP order not found for existing position. Attempting to place a new one.")
                        tp_price = round_to_nearest_tick(current_position_avg_price * (1 + TAKE_PROFIT_PERCENTAGE_OF_ENTRY))
                        tp_order_result = place_order(SYMBOL, "SELL", current_position_quantity, "LIMIT", price=tp_price, product="CNC", variety="regular")
                        if tp_order_result['status'] == 'success':
                            active_tp_order_id = tp_order_result['order_id']
                            logger.info(f"Re-placed TP order at {tp_price}")
                        else:
                            logger.error(f"Failed to re-place TP order: {tp_order_result['message']}")

            # SELL Signal: Last daily close falls below EMA 50
            elif not buy_signal_active: # If buy condition is no longer active
                if long_position_exists:
                    # Prevent rapid exit/re-entry within a cooldown period
                    if last_trade_timestamp is None or (current_time - last_trade_timestamp).total_seconds() > 300:
                        logger.info(f"SELL signal active: Last Close ({last_close_price:.2f}) < EMA({EMA_PERIOD}) ({latest_ema:.2f}). Exiting position.")
                        
                        cancel_pending_orders() # Cancel existing SL/TP orders before exiting
                        
                        # Place SELL MARKET order to exit position
                        exit_order_result = place_order(SYMBOL, "SELL", current_position_quantity, "MARKET", product="CNC")
                        if exit_order_result['status'] == 'success':
                            logger.info(f"Successfully placed SELL order to exit {current_position_quantity} shares of {SYMBOL}.")
                            last_trade_timestamp = current_time # Reset cooldown timer
                            # Global position flags will be updated in next get_current_positions() call
                        else:
                            logger.error(f"Failed to place SELL order for exit: {exit_order_result['message']}")
                    else:
                        logger.info("Sell signal active, but waiting for cooldown period to prevent rapid re-entry/exit.")
                else:
                    logger.info(f"No long position for {SYMBOL}, and daily BUY signal is not active.")
            
            else:
                logger.info(f"No clear BUY/SELL signal for {SYMBOL} at current LTP ({ltp:.2f}).")


            time.sleep(60) # Check every 60 seconds (adjust as needed for specific strategy/timeframe)
        
        except KeyboardInterrupt:
            logger.info("Strategy stopped by user (KeyboardInterrupt). Performing graceful shutdown.")
            running = False
        except Exception as e:
            logger.error(f"An unexpected error occurred in main loop: {e}", exc_info=True)
            time.sleep(30) # Wait before retrying after an error

    # --- Graceful Shutdown ---
    logger.info("Strategy is shutting down. Attempting to close any open positions and cancel orders.")
    try:
        # Re-check positions
        _, quantity_at_shutdown, _ = get_current_positions()
        if quantity_at_shutdown > 0:
            logger.info(f"Found {quantity_at_shutdown} open long position for {SYMBOL}. Attempting to exit.")
            cancel_pending_orders() # Cancel any hanging SL/TP
            place_order(SYMBOL, "SELL", quantity_at_shutdown, "MARKET", product="CNC")
        else:
            logger.info("No open positions found to close during shutdown.")
        
        cancel_pending_orders() # Ensure all pending orders are cancelled one last time
        logger.info("Shutdown complete.")
    except Exception as e:
        logger.error(f"Error during graceful shutdown: {e}")

if __name__ == "__main__":
    run_strategy()