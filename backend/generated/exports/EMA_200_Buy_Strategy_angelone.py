import pyotp
import smartapi.smartConnect as smartapi_lib
from smartapi.token_utility import generateToken
import requests
import pandas as pd
import numpy as np
import ta.trend
from datetime import datetime, timedelta
import time
import json
import logging
import math

# ============================================================
# ANGEL ONE SMARTAPI CREDENTIALS — FILL THESE IN BEFORE RUNNING
# ============================================================
API_KEY = ""       # Your Angel One SmartAPI key
CLIENT_ID = ""     # Your Angel One Client ID (e.g. A123456)
PASSWORD = ""      # Your Angel One trading PIN / password
TOTP_SECRET = ""   # Your Angel One TOTP secret (the base32 secret from
                   # SmartAPI TOTP setup — NOT the rotating 6-digit code)

# ============================================================
# STRATEGY PARAMETERS
# ============================================================
SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
INSTRUMENT_TYPE = "EQ" # EQ for Equity, FUT for Futures, OPT for Options
TIMEFRAME = "15m"
PRODUCT_TYPE = "INTRADAY" # INTRADAY, DELIVERY, MARGIN, CARRYFORWARD
TRADE_QUANTITY = 0 # Will be calculated automatically based on risk
RISK_PERCENT_PER_TRADE = 1.0 # 1% of capital risked per trade
ACCOUNT_CAPITAL_FALLBACK = 100000.0 # Fallback if RMS limit not available, in INR

# Stop Loss/Take Profit levels (relative to entry price)
DYNAMIC_SL_PERCENT_OF_ENTRY = 1.0 # 1% below entry price for stop loss calculation
TAKE_PROFIT_MULTIPLIER = 0.0      # Take profit target as multiple of SL (0 for no TP)
MONITORING_INTERVAL_SECONDS = 5   # How often to check LTP for SL/TP

# ============================================================
# LOGGING SETUP
# ============================================================
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[logging.StreamHandler()])
logger = logging.getLogger(__name__)

# Global variables for SmartAPI connection and instrument data
smartApi = None
FEED_TOKEN = None
INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
INSTRUMENT_MASTER_DATA = None
TRADING_SYMBOL_TOKEN = None
TRADING_SYMBOL_LOT_SIZE = 1 # Default for equity, updated for F&O if applicable
LIVE_POSITION = None # Stores { 'type': 'LONG'/'SHORT', 'quantity': X, 'entry_price': Y, 'stop_loss_price': Z, 'take_profit_price': W }

# Timeframe mapping for Angel One SmartAPI
TIMEFRAME_MAP = {
    "1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE",
    "10m": "TEN_MINUTE", "15m": "FIFTEEN_MINUTE", "30m": "THIRTY_MINUTE",
    "1h": "ONE_HOUR", "1d": "ONE_DAY"
}

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 5

# ============================================================
# ANGEL ONE SMARTAPI HELPER FUNCTIONS
# ============================================================

def get_angel_product_type(product_type: str) -> str:
    """Maps generic product type to Angel One SmartAPI specific product type."""
    if product_type == "INTRADAY":
        return "MIS" # Margin Intraday Square-off
    elif product_type == "DELIVERY":
        return "CNC" # Cash N Carry for Stocks
    elif product_type == "CARRYFORWARD":
        return "NRML" # Normal for F&O overnight
    elif product_type == "MARGIN":
        return "MIS" # Often used for intraday margin
    return "MIS" # Default for stocks intraday

def api_call_with_retries(api_func, *args, **kwargs):
    """Wrapper for API calls with retry logic."""
    for attempt in range(MAX_RETRIES):
        try:
            response = api_func(*args, **kwargs)
            if response and response.get('status'):
                return response
            elif response and 'message' in response:
                logger.warning(f"API call failed (attempt {attempt+1}/{MAX_RETRIES}): {response.get('message')}")
            else:
                logger.warning(f"API call failed with unknown response (attempt {attempt+1}/{MAX_RETRIES}): {response}")
        except Exception as e:
            logger.error(f"Exception during API call (attempt {attempt+1}/{MAX_RETRIES}): {e}")
        time.sleep(RETRY_DELAY_SECONDS)
    logger.error(f"API call failed after {MAX_RETRIES} attempts.")
    return None

def login() -> bool:
    """Logs into Angel One SmartAPI."""
    global smartApi, FEED_TOKEN

    if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
        raise ValueError("Angel One SmartAPI credentials (API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET) must be filled in.")

    try:
        totp = pyotp.TOTP(TOTP_SECRET).now()
        logger.info(f"Generated TOTP: {totp}")

        smartApi = smartapi_lib.SmartConnect(api_key=API_KEY)
        data = smartApi.generateSession(CLIENT_ID, PASSWORD, totp)

        if data and data.get('status'):
            logger.info("Login successful.")
            FEED_TOKEN = smartApi.getfeedToken()
            logger.info(f"Feed Token obtained: {FEED_TOKEN}")
            return True
        else:
            logger.error(f"Login failed: {data.get('message', 'Unknown error')}")
            return False
    except Exception as e:
        logger.error(f"An error occurred during login: {e}")
        return False

def logout():
    """Logs out from Angel One SmartAPI."""
    global smartApi
    if smartApi:
        try:
            smartApi.terminateSession(CLIENT_ID)
            logger.info("Logged out successfully.")
        except Exception as e:
            logger.error(f"Error during logout: {e}")

def download_instruments():
    """Downloads the instrument master data."""
    global INSTRUMENT_MASTER_DATA
    if INSTRUMENT_MASTER_DATA is None:
        try:
            logger.info(f"Downloading instrument master from {INSTRUMENT_MASTER_URL}...")
            response = requests.get(INSTRUMENT_MASTER_URL)
            response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
            INSTRUMENT_MASTER_DATA = response.json()
            logger.info(f"Downloaded {len(INSTRUMENT_MASTER_DATA)} instruments.")
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to download instrument master: {e}")
            INSTRUMENT_MASTER_DATA = []
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse instrument master JSON: {e}")
            INSTRUMENT_MASTER_DATA = []
    return INSTRUMENT_MASTER_DATA

def resolve_symbol(tradingsymbol: str, exchange: str, instrument_type: str) -> tuple[str | None, int]:
    """Resolves trading symbol to symbol token and lot size."""
    global TRADING_SYMBOL_TOKEN, TRADING_SYMBOL_LOT_SIZE
    if INSTRUMENT_MASTER_DATA is None:
        logger.error("Instrument master data not loaded.")
        return None, 1

    matches = [
        item for item in INSTRUMENT_MASTER_DATA
        if item.get('symbol') == tradingsymbol and
           item.get('exch_seg') == exchange and
           item.get('instrumenttype') == instrument_type
           # For F&O, add expiry, strike, optiontype logic here if needed
    ]

    if not matches:
        logger.error(f"No matching instrument found for {tradingsymbol} on {exchange} ({instrument_type}).")
        TRADING_SYMBOL_TOKEN = None
        return None, 1
    elif len(matches) > 1:
        # Filter further if multiple matches (e.g., different expiries for F&O)
        # For equity, this case should ideally not happen if symbol, exch_seg, instrumenttype are unique
        logger.warning(f"Multiple matches found for {tradingsymbol} on {exchange} ({instrument_type}). Picking the first one. Matches: {matches}")
        TRADING_SYMBOL_TOKEN = matches[0].get('token')
        TRADING_SYMBOL_LOT_SIZE = int(matches[0].get('lotsize', 1))
        return TRADING_SYMBOL_TOKEN, TRADING_SYMBOL_LOT_SIZE
    else:
        TRADING_SYMBOL_TOKEN = matches[0].get('token')
        TRADING_SYMBOL_LOT_SIZE = int(matches[0].get('lotsize', 1))
        logger.info(f"Resolved {tradingsymbol} to token {TRADING_SYMBOL_TOKEN} (Lot Size: {TRADING_SYMBOL_LOT_SIZE}).")
        return TRADING_SYMBOL_TOKEN, TRADING_SYMBOL_LOT_SIZE

def fetch_history(symbol_token: str, exchange: str, timeframe: str, num_days: int = 15) -> pd.DataFrame | None:
    """Fetches historical candle data."""
    if not smartApi:
        logger.error("SmartAPI not logged in.")
        return None
    if not symbol_token:
        logger.error("Symbol token not resolved.")
        return None

    interval = TIMEFRAME_MAP.get(timeframe)
    if not interval:
        logger.error(f"Unsupported timeframe: {timeframe}")
        return None

    to_date = datetime.now()
    # Fetch enough data for EMA 200 plus some buffer
    from_date = to_date - timedelta(days=num_days)

    try:
        historic_params = {
            "exchange": exchange,
            "symboltoken": symbol_token,
            "interval": interval,
            "fromdate": from_date.strftime('%Y-%m-%d %H:%M'),
            "todate": to_date.strftime('%Y-%m-%d %H:%M')
        }
        logger.info(f"Fetching historical data for {SYMBOL} from {historic_params['fromdate']} to {historic_params['todate']} ({interval})...")

        response = api_call_with_retries(smartApi.getCandleData, historic_params)

        if response and response.get('status'):
            candles = response['data']
            if not candles:
                logger.warning("No historical data received.")
                return None
            df = pd.DataFrame(candles, columns=['date', 'open', 'high', 'low', 'close', 'volume'])
            df['date'] = pd.to_datetime(df['date'])
            df.set_index('date', inplace=True)
            df.sort_index(inplace=True) # Ensure ascending order

            if len(df) < 200: # Need at least 200 for EMA200
                logger.warning(f"Insufficient historical data ({len(df)} candles) for EMA 200 calculation. Need at least 200.")
                return None
            
            logger.info(f"Successfully fetched {len(df)} historical candles for {SYMBOL}.")
            return df
        else:
            logger.error(f"Failed to fetch historical data: {response.get('message', 'Unknown error')}")
            return None
    except Exception as e:
        logger.error(f"An error occurred while fetching historical data: {e}")
        return None

# ============================================================
# STRATEGY LOGIC
# ============================================================

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates EMA 200."""
    if df is None or df.empty:
        return df
    # Ensure 'close' column is numeric
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    df['EMA_200'] = ta.trend.ema_indicator(df['close'], window=200)
    return df

def generate_signal(df: pd.DataFrame) -> str | None:
    """Generates a trading signal based on the strategy."""
    if df is None or df.empty:
        return None

    # Get the latest candle data
    latest_close = df['close'].iloc[-1]
    latest_ema_200 = df['EMA_200'].iloc[-1]

    if pd.isna(latest_ema_200):
        logger.warning("EMA 200 is NaN for the latest candle. Cannot generate signal.")
        return None

    # Buy condition: Close price > EMA 200
    if latest_close > latest_ema_200:
        logger.info(f"Signal BUY: Close ({latest_close:.2f}) > EMA 200 ({latest_ema_200:.2f})")
        return "BUY"
    else:
        logger.info(f"No signal: Close ({latest_close:.2f}) vs EMA 200 ({latest_ema_200:.2f})")
        return None

def get_account_capital() -> float:
    """Fetches available capital from RMS limits or uses fallback."""
    if not smartApi:
        logger.warning("SmartAPI not logged in, using fallback capital.")
        return ACCOUNT_CAPITAL_FALLBACK

    try:
        rms_data = api_call_with_retries(smartApi.rmsLimit)
        if rms_data and rms_data.get('status') and rms_data.get('data'):
            # Using 'availablecash' as a proxy for tradable capital for simplicity
            available_cash = float(rms_data['data'].get('availablecash', ACCOUNT_CAPITAL_FALLBACK))
            logger.info(f"Available capital from RMS: {available_cash:.2f}")
            return available_cash
        else:
            logger.warning(f"Failed to get RMS limits: {rms_data.get('message', 'Unknown error')}. Using fallback capital.")
            return ACCOUNT_CAPITAL_FALLBACK
    except Exception as e:
        logger.error(f"Error fetching RMS limits: {e}. Using fallback capital.")
        return ACCOUNT_CAPITAL_FALLBACK

def calculate_quantity(entry_price: float) -> int:
    """Calculates the trading quantity based on risk percentage and stop loss."""
    if entry_price <= 0:
        logger.error("Entry price must be positive to calculate quantity.")
        return 0

    account_capital = get_account_capital()
    
    # Calculate stop loss in points for quantity calculation
    # This is a hypothetical SL for quantity calculation, actual SL will be set relative to entry.
    stop_loss_per_share = entry_price * (DYNAMIC_SL_PERCENT_OF_ENTRY / 100.0)

    if stop_loss_per_share <= 0:
        logger.error("Calculated stop loss per share is zero or negative. Cannot determine quantity.")
        return 0

    risk_amount = account_capital * (RISK_PERCENT_PER_TRADE / 100.0)
    
    calculated_quantity = math.floor(risk_amount / stop_loss_per_share)

    if calculated_quantity < TRADING_SYMBOL_LOT_SIZE:
        logger.warning(f"Calculated quantity ({calculated_quantity}) is less than lot size ({TRADING_SYMBOL_LOT_SIZE}). Setting to 0.")
        return 0
    
    # Ensure quantity is a multiple of lot size (for F&O, equity lot size is 1)
    quantity = (calculated_quantity // TRADING_SYMBOL_LOT_SIZE) * TRADING_SYMBOL_LOT_SIZE

    logger.info(f"Account Capital: {account_capital:.2f}, Risk Amount: {risk_amount:.2f}")
    logger.info(f"Entry Price: {entry_price:.2f}, SL per share: {stop_loss_per_share:.2f}")
    logger.info(f"Calculated quantity: {quantity} (Lot Size: {TRADING_SYMBOL_LOT_SIZE})")

    return quantity

def place_order(transaction_type: str, quantity: int, price: float = 0.0, ordertype: str = "MARKET") -> dict | None:
    """Places a BUY or SELL order."""
    if not smartApi:
        logger.error("SmartAPI not logged in, cannot place order.")
        return None
    if not TRADING_SYMBOL_TOKEN:
        logger.error("Symbol token not resolved, cannot place order.")
        return None
    if quantity <= 0:
        logger.warning("Quantity is zero or negative, not placing order.")
        return None

    angel_product_type = get_angel_product_type(PRODUCT_TYPE)

    order_params = {
        "variety": "NORMAL", # NORMAL, STOPLOSS, AMO
        "tradingsymbol": SYMBOL,
        "symboltoken": TRADING_SYMBOL_TOKEN,
        "transactiontype": transaction_type, # BUY or SELL
        "exchange": EXCHANGE,
        "ordertype": ordertype, # MARKET or LIMIT
        "producttype": angel_product_type,
        "duration": "DAY", # DAY or IOC
        "quantity": quantity
    }
    if ordertype == "LIMIT":
        order_params["price"] = price

    logger.info(f"Placing {transaction_type} order: {order_params}")
    response = api_call_with_retries(smartApi.placeOrder, order_params)

    if response and response.get('status'):
        logger.info(f"{transaction_type} order placed successfully. Order ID: {response.get('data', {}).get('orderid')}")
        return response
    else:
        logger.error(f"Failed to place {transaction_type} order: {response.get('message', 'Unknown error')}")
        return None

def get_current_position() -> dict | None:
    """Fetches and processes current positions."""
    if not smartApi:
        logger.error("SmartAPI not logged in, cannot get position.")
        return None

    try:
        positions_response = api_call_with_retries(smartApi.position)
        if positions_response and positions_response.get('status') and positions_response.get('data'):
            positions = positions_response['data']
            for pos in positions:
                if pos.get('tradingsymbol') == SYMBOL and pos.get('exchange') == EXCHANGE:
                    net_qty = int(pos.get('netQty', 0))
                    if net_qty != 0:
                        position_type = "LONG" if net_qty > 0 else "SHORT"
                        avg_price = float(pos.get('avgNetPrice', 0.0))
                        logger.info(f"Found active position: {position_type} {abs(net_qty)} of {SYMBOL} at {avg_price:.2f}")
                        return {
                            'type': position_type,
                            'quantity': abs(net_qty),
                            'entry_price': avg_price
                        }
            logger.info(f"No active position for {SYMBOL}.")
            return None
        else:
            logger.warning(f"Failed to fetch positions: {positions_response.get('message', 'Unknown error')}")
            return None
    except Exception as e:
        logger.error(f"Error fetching positions: {e}")
        return None

def close_position(position_type: str, quantity: int, entry_price: float) -> bool:
    """Closes an existing position."""
    transaction_type = "SELL" if position_type == "LONG" else "BUY"
    logger.info(f"Attempting to close {position_type} position of {quantity} units of {SYMBOL}.")
    order_response = place_order(transaction_type, quantity, ordertype="MARKET")
    if order_response:
        logger.info(f"Successfully sent order to close {position_type} position.")
        global LIVE_POSITION
        LIVE_POSITION = None # Clear the live position flag
        return True
    return False

def monitor_position():
    """Monitors an open position for stop loss or take profit."""
    global LIVE_POSITION

    if not LIVE_POSITION:
        logger.info("No active position to monitor.")
        return

    entry_price = LIVE_POSITION['entry_price']
    position_type = LIVE_POSITION['type']
    quantity = LIVE_POSITION['quantity']

    # Calculate specific SL/TP prices based on entry
    stop_loss_price = entry_price * (1 - DYNAMIC_SL_PERCENT_OF_ENTRY / 100.0) if position_type == "LONG" else \
                      entry_price * (1 + DYNAMIC_SL_PERCENT_OF_ENTRY / 100.0)
    
    take_profit_price = 0.0
    if TAKE_PROFIT_MULTIPLIER > 0:
        profit_points = abs(entry_price - stop_loss_price) * TAKE_PROFIT_MULTIPLIER
        take_profit_price = entry_price + profit_points if position_type == "LONG" else \
                            entry_price - profit_points

    LIVE_POSITION['stop_loss_price'] = stop_loss_price
    LIVE_POSITION['take_profit_price'] = take_profit_price
    logger.info(f"Monitoring {position_type} position: Entry={entry_price:.2f}, SL={stop_loss_price:.2f}, TP={take_profit_price:.2f}")

    while LIVE_POSITION:
        try:
            ltp_data = api_call_with_retries(smartApi.ltpData, EXCHANGE, SYMBOL, TRADING_SYMBOL_TOKEN)
            if ltp_data and ltp_data.get('status') and ltp_data.get('data'):
                latest_ltp = float(ltp_data['data'].get('ltp', 0.0))
                if latest_ltp == 0.0:
                    logger.warning("Received 0.0 for LTP, retrying...")
                    time.sleep(MONITORING_INTERVAL_SECONDS)
                    continue

                logger.info(f"LTP for {SYMBOL}: {latest_ltp:.2f} | Entry: {entry_price:.2f} | SL: {stop_loss_price:.2f} | TP: {take_profit_price:.2f}")

                if position_type == "LONG":
                    if latest_ltp <= stop_loss_price:
                        logger.warning(f"Stop Loss hit for LONG position! LTP: {latest_ltp:.2f} <= SL: {stop_loss_price:.2f}")
                        close_position("LONG", quantity, entry_price)
                        break # Exit monitoring loop
                    elif TAKE_PROFIT_MULTIPLIER > 0 and latest_ltp >= take_profit_price:
                        logger.info(f"Take Profit hit for LONG position! LTP: {latest_ltp:.2f} >= TP: {take_profit_price:.2f}")
                        close_position("LONG", quantity, entry_price)
                        break # Exit monitoring loop
                # No short selling specified in strategy, but good to have for completeness
                elif position_type == "SHORT":
                    if latest_ltp >= stop_loss_price:
                        logger.warning(f"Stop Loss hit for SHORT position! LTP: {latest_ltp:.2f} >= SL: {stop_loss_price:.2f}")
                        close_position("SHORT", quantity, entry_price)
                        break # Exit monitoring loop
                    elif TAKE_PROFIT_MULTIPLIER > 0 and latest_ltp <= take_profit_price:
                        logger.info(f"Take Profit hit for SHORT position! LTP: {latest_ltp:.2f} <= TP: {take_profit_price:.2f}")
                        close_position("SHORT", quantity, entry_price)
                        break # Exit monitoring loop
            else:
                logger.warning(f"Failed to get LTP data: {ltp_data.get('message', 'Unknown error')}")
        except Exception as e:
            logger.error(f"Error during position monitoring: {e}")
        
        time.sleep(MONITORING_INTERVAL_SECONDS) # Poll every few seconds

# ============================================================
# MAIN TRADING LOOP
# ============================================================

def main():
    """Main function to run the trading strategy."""
    global LIVE_POSITION, TRADE_QUANTITY

    if not login():
        logger.critical("Failed to log in. Exiting.")
        return

    download_instruments()
    if not INSTRUMENT_MASTER_DATA:
        logger.critical("Failed to download instrument master. Exiting.")
        logout()
        return
    
    token, lot_size = resolve_symbol(SYMBOL, EXCHANGE, INSTRUMENT_TYPE)
    if not token:
        logger.critical(f"Failed to resolve symbol token for {SYMBOL}. Exiting.")
        logout()
        return
    
    # Initial check for any existing positions to avoid interfering or double-entering
    current_angel_position = get_current_position()
    if current_angel_position:
        logger.warning(f"An existing position ({current_angel_position['type']} {current_angel_position['quantity']} units) for {SYMBOL} was found. This script will not place new trades until this position is closed and will not manage it by default. Exiting.")
        logout()
        return # Exit if an unmanaged position exists
    
    # Main strategy loop
    logger.info(f"Starting strategy for {SYMBOL}...")
    try:
        while True:
            # If LIVE_POSITION is set, it means we have an open position to monitor
            if LIVE_POSITION:
                logger.info(f"Position ({LIVE_POSITION['type']} {LIVE_POSITION['quantity']}) for {SYMBOL} is open. Monitoring...")
                monitor_position() # This will block until the position is closed or an error occurs
                
                # Once monitor_position returns, the position is closed. Reset for next trade.
                TRADE_QUANTITY = 0
                logger.info("Position closed. Resuming signal generation.")
            else:
                logger.info("No active position. Checking for new signals...")
                
                df = fetch_history(TRADING_SYMBOL_TOKEN, EXCHANGE, TIMEFRAME)
                if df is None or df.empty:
                    logger.warning("Could not fetch sufficient historical data. Retrying in 60 seconds.")
                    time.sleep(60)
                    continue

                df = calculate_indicators(df)
                if df.empty or 'EMA_200' not in df.columns or df['EMA_200'].iloc[-1] is np.nan:
                    logger.warning("Could not calculate EMA 200. Retrying in 60 seconds.")
                    time.sleep(60)
                    continue

                signal = generate_signal(df)
                
                if signal == "BUY":
                    # Double-check position before placing a BUY order
                    current_angel_position = get_current_position()
                    if current_angel_position:
                        if current_angel_position['type'] == "SHORT":
                            logger.info("Reverse signal (BUY) received while SHORT. Closing SHORT position first.")
                            if close_position("SHORT", current_angel_position['quantity'], current_angel_position['entry_price']):
                                # Give some time for the order to be processed and position to update
                                time.sleep(MONITORING_INTERVAL_SECONDS)
                                current_angel_position = get_current_position() # Re-check position
                                if current_angel_position: # Still open after attempt to close
                                    logger.warning("Failed to close SHORT position. Skipping BUY for now.")
                                    time.sleep(MONITORING_INTERVAL_SECONDS * 2)
                                    continue
                            else:
                                logger.warning("Failed to send order to close SHORT position. Skipping BUY for now.")
                                time.sleep(MONITORING_INTERVAL_SECONDS * 2)
                                continue
                        else: # current_angel_position['type'] == "LONG"
                            logger.info(f"Already in a LONG position ({current_angel_position['quantity']} units). Avoiding duplicate entry.")
                            # If already long, set LIVE_POSITION to monitor it
                            LIVE_POSITION = {
                                'type': current_angel_position['type'],
                                'quantity': current_angel_position['quantity'],
                                'entry_price': current_angel_position['entry_price']
                            }
                            continue # Go to next loop iteration to enter monitor_position

                    if not LIVE_POSITION: # If no active position from previous checks or just closed short
                        latest_close_price = df['close'].iloc[-1]
                        TRADE_QUANTITY = calculate_quantity(latest_close_price)
                        
                        if TRADE_QUANTITY > 0:
                            order_response = place_order("BUY", TRADE_QUANTITY, ordertype="MARKET")
                            if order_response:
                                # Assume immediate entry at market price for tracking
                                LIVE_POSITION = {
                                    'type': "LONG",
                                    'quantity': TRADE_QUANTITY,
                                    'entry_price': latest_close_price # Using latest close as approximate entry
                                }
                                logger.info(f"Entered LONG position: {TRADE_QUANTITY} units at approx {latest_close_price:.2f}")
                                # Immediately go to next loop iteration to enter monitor_position
                                continue 
                            else:
                                logger.error("Failed to place BUY order.")
                        else:
                            logger.warning("Calculated quantity is 0 or less. Not placing BUY order.")
                
            # If no signal or order not placed, wait before next check
            time.sleep(MONITORING_INTERVAL_SECONDS * 2) # Wait longer if no action

    except KeyboardInterrupt:
        logger.info("Strategy interrupted by user. Shutting down gracefully.")
    except Exception as e:
        logger.critical(f"An unhandled error occurred in the main loop: {e}", exc_info=True)
    finally:
        if LIVE_POSITION:
            logger.info(f"Strategy stopping with an open position: {LIVE_POSITION['type']} {LIVE_POSITION['quantity']} of {SYMBOL}. Please manage manually if needed.")
        logout()

if __name__ == "__main__":
    main()
