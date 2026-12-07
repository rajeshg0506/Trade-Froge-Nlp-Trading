import pyotp
import pandas as pd
import numpy as np
import ta.trend
import requests
import logging
import time
import json
from datetime import datetime, timedelta
from smartapi_python import SmartConnect

# ============================================================
# ANGEL ONE SMARTAPI CREDENTIALS — FILL THESE IN BEFORE RUNNING
# ============================================================
API_KEY = ""       # Your Angel One SmartAPI key
CLIENT_ID = ""     # Your Angel One Client ID (e.g. A123456)
PASSWORD = ""      # Your Angel One trading PIN / password
TOTP_SECRET = ""   # Your Angel One TOTP secret (the base32 secret from
                   # SmartAPI TOTP setup — NOT the rotating 6-digit code)

# ============================================================
# CONFIGURATION
# ============================================================
SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
PRODUCT_TYPE = "DELIVERY"
TIME_FRAME = "ONE_DAY" # SmartAPI interval for 1D
INSTRUMENT_TYPE = "EQ" # For equity stocks

RISK_PERCENT = 1.0
STOP_LOSS_POINTS = 300.0 # Stop loss in absolute points (Rupees) from entry price
TAKE_PROFIT_POINTS = 0.0 # Take profit in absolute points (Rupees) from entry price (0 for disabled)

POLLING_INTERVAL_SECONDS = 10 # How often to check LTP for SL/TP monitoring when a position is open
STRATEGY_CHECK_INTERVAL_SECONDS = 3600 # How often to check for new signals if no position is open (1 hour)
RETRY_COUNT = 3 # Number of retries for API calls
RETRY_DELAY_SECONDS = 5 # Delay between retries

# Fallback capital if rmsLimit API fails or is not used
ACCOUNT_CAPITAL_FALLBACK = 100000.0 

INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

# ============================================================
# LOGGING SETUP
# ============================================================
logging.basicConfig(level=logging.INFO, 
                    format='%(asctime)s - %(levelname)s - %(message)s', 
                    handlers=[
                        logging.FileHandler("tradeforge_strategy.log"),
                        logging.StreamHandler()
                    ])

logger = logging.getLogger(__name__)

# ============================================================
# GLOBAL VARIABLES
# ============================================================
angel_smart_api: SmartConnect = None
feed_token: str = ""
instrument_df: pd.DataFrame = pd.DataFrame()
symbol_token: str = ""

# ============================================================
# HELPER FUNCTIONS
# ============================================================
def validate_credentials() -> None:
    """Validates that all required SmartAPI credentials are provided."""
    if not API_KEY:
        raise ValueError("Angel One SmartAPI API_KEY is not set. Please fill it in the credentials block.")
    if not CLIENT_ID:
        raise ValueError("Angel One SmartAPI CLIENT_ID is not set. Please fill it in the credentials block.")
    if not PASSWORD:
        raise ValueError("Angel One SmartAPI PASSWORD is not set. Please fill it in the credentials block.")
    if not TOTP_SECRET:
        raise ValueError("Angel One SmartAPI TOTP_SECRET is not set. Please fill it in the credentials block.")

def retry_api_call(api_call_func, *args, **kwargs):
    """Retries an API call a specified number of times."""
    for i in range(RETRY_COUNT):
        try:
            response = api_call_func(*args, **kwargs)
            if response and response.get('status'):
                return response
            else:
                logger.warning(f"API call '{api_call_func.__name__}' failed (attempt {i+1}/{RETRY_COUNT}): {response.get('message', 'Unknown error')}")
        except Exception as e:
            logger.warning(f"API call '{api_call_func.__name__}' encountered exception (attempt {i+1}/{RETRY_COUNT}): {e}")
        time.sleep(RETRY_DELAY_SECONDS)
    logger.error(f"API call '{api_call_func.__name__}' failed after {RETRY_COUNT} attempts.")
    return None

# ============================================================
# SMARTAPI INTERACTIONS
# ============================================================
def login() -> bool:
    """Logs into Angel One SmartAPI and initializes the session."""
    global angel_smart_api, feed_token
    validate_credentials()

    try:
        otp = pyotp.TOTP(TOTP_SECRET).now()
        logger.info(f"Generated TOTP: {otp}")
        
        angel_smart_api = SmartConnect(api_key=API_KEY)
        
        session_data = angel_smart_api.generateSession(CLIENT_ID, PASSWORD, otp)
        
        if session_data and session_data.get('status'):
            user_profile = angel_smart_api.getProfile(session_data.get('data').get('refreshToken'))
            if user_profile and user_profile.get('status'):
                logger.info(f"Successfully logged in as {user_profile['data']['clientName']}")
                feed_token = angel_smart_api.getFeedToken()
                logger.info("Feed token obtained.")
                return True
            else:
                logger.error(f"Failed to get user profile: {user_profile.get('message', 'Unknown error')}")
                return False
        else:
            logger.error(f"Failed to generate session: {session_data.get('message', 'Unknown error') if session_data else 'No response'}")
            return False
    except Exception as e:
        logger.error(f"Login failed: {e}")
        return False

def terminate_session() -> None:
    """Terminates the Angel One SmartAPI session."""
    if angel_smart_api:
        try:
            logout_response = angel_smart_api.terminateSession(CLIENT_ID)
            if logout_response and logout_response.get('status'):
                logger.info("SmartAPI session terminated successfully.")
            else:
                logger.warning(f"Failed to terminate SmartAPI session: {logout_response.get('message', 'Unknown error')}")
        except Exception as e:
            logger.error(f"Error terminating SmartAPI session: {e}")

def download_instruments() -> bool:
    """Downloads and parses the Angel One instrument master file."""
    global instrument_df
    logger.info("Downloading instrument master file...")
    try:
        response = requests.get(INSTRUMENT_MASTER_URL, timeout=10)
        response.raise_for_status() # Raise an exception for HTTP errors
        instrument_data = response.json()
        instrument_df = pd.DataFrame(instrument_data)
        logger.info(f"Downloaded {len(instrument_df)} instruments.")
        return True
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to download instrument master: {e}")
        return False
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse instrument master JSON: {e}")
        return False

def resolve_symbol(trading_symbol: str, exchange: str, instrument_type: str) -> str | None:
    """Resolves a trading symbol to its Angel One symboltoken."""
    global symbol_token
    if instrument_df.empty:
        logger.error("Instrument master not loaded. Cannot resolve symbol.")
        return None
    
    # Filter for the specific symbol, exchange, and instrument type
    # Use .str.upper() for case-insensitive comparison
    filtered_df = instrument_df[
        (instrument_df['exch_seg'].str.upper() == exchange.upper()) &
        (instrument_df['instrumenttype'].str.upper() == instrument_type.upper())
    ].copy()

    # Further filter by trading symbol. Angel One's 'symbol' field often includes instrument type (e.g., RELIANCE-EQ)
    # and 'tradingsymbol' is just the symbol name (e.g., RELIANCE).
    exact_match_df = filtered_df[
        (filtered_df['tradingsymbol'].str.upper() == trading_symbol.upper()) | 
        (filtered_df['symbol'].str.upper() == f"{trading_symbol.upper()}-{instrument_type.upper()}")
    ]
    
    if exact_match_df.empty:
        logger.error(f"No symboltoken found for {trading_symbol} on {exchange} ({instrument_type}).")
        return None
    elif len(exact_match_df) > 1:
        # For equity, prefer the entry with null expiry date
        equity_only_df = exact_match_df[exact_match_df['expiry'].isnull()]
        if not equity_only_df.empty and len(equity_only_df) == 1:
            symbol_token = equity_only_df.iloc[0]['token']
            logger.info(f"Resolved {trading_symbol} to unique symboltoken: {symbol_token}")
            return symbol_token
        
        logger.warning(f"Multiple symboltokens found for {trading_symbol} on {exchange} ({instrument_type}). Picking the first one: {exact_match_df['token'].tolist()}")
        symbol_token = exact_match_df.iloc[0]['token']
        return symbol_token
    else:
        symbol_token = exact_match_df.iloc[0]['token']
        logger.info(f"Resolved {trading_symbol} to symboltoken: {symbol_token}")
        return symbol_token

def fetch_history(token: str, interval: str) -> pd.DataFrame | None:
    """Fetches historical candle data for the given symboltoken and interval."""
    end_time = datetime.now()
    # For EMA(50), fetch enough data (e.g., 150 daily candles) to ensure accurate calculation.
    start_time = end_time - timedelta(days=150) 

    history_params = {
        "exchange": EXCHANGE,
        "symboltoken": token,
        "interval": interval,
        "fromdate": start_time.strftime('%Y-%m-%d %H:%M'),
        "todate": end_time.strftime('%Y-%m-%d %H:%M')
    }
    
    logger.info(f"Fetching historical data for {SYMBOL} ({token}) from {start_time.strftime('%Y-%m-%d')} to {end_time.strftime('%Y-%m-%d')} with interval {interval}...")
    response = retry_api_call(angel_smart_api.getCandleData, history_params)

    if response and response.get('status'):
        candles_data = response.get('data', [])
        if not candles_data:
            logger.warning(f"No historical data received for {SYMBOL}.")
            return None
        
        df = pd.DataFrame(candles_data, columns=['date', 'open', 'high', 'low', 'close', 'volume'])
        df['date'] = pd.to_datetime(df['date'])
        df = df.set_index('date')
        df = df.astype({'open': float, 'high': float, 'low': float, 'close': float, 'volume': int})
        df = df.sort_index() # Ensure data is sorted by date
        logger.info(f"Fetched {len(df)} historical candles.")
        if len(df) < 50:
            logger.warning(f"Insufficient data ({len(df)} candles) to calculate EMA 50. At least 50 required.")
            return None
        return df
    else:
        logger.error(f"Failed to fetch historical data: {response.get('message', 'Unknown error') if response else 'No response'}")
        return None

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates required technical indicators."""
    # Ensure close column is float for ta library
    df['close'] = df['close'].astype(float)
    df['ema_50'] = ta.trend.ema_indicator(close=df['close'], window=50)
    logger.info("Calculated EMA(50).")
    return df

def generate_signal(df: pd.DataFrame) -> str | None:
    """Generates trading signals based on the strategy rules."""
    if df.empty or 'ema_50' not in df.columns or len(df) < 2:
        logger.warning("Insufficient data or indicator not calculated for signal generation.")
        return None
    
    latest_close = df['close'].iloc[-1]
    latest_ema_50 = df['ema_50'].iloc[-1]
    
    # Buy above EMA 50
    if latest_close > latest_ema_50:
        logger.info(f"BUY signal detected: Close ({latest_close:.2f}) > EMA 50 ({latest_ema_50:.2f}).")
        return "BUY"
    
    logger.info(f"No BUY signal: Close ({latest_close:.2f}) vs EMA 50 ({latest_ema_50:.2f}).")
    return None

def get_current_capital() -> float:
    """Fetches available capital from RMS limits or uses fallback."""
    rms_response = retry_api_call(angel_smart_api.rmsLimit)
    if rms_response and rms_response.get('status') and rms_response.get('data'):
        # Sum available cash from all entries in data list
        available_cash = sum(float(entry.get('availablecash', 0.0)) for entry in rms_response['data'])
        logger.info(f"Available capital from RMS: {available_cash:.2f}")
        return available_cash
    else:
        logger.warning(f"Failed to fetch RMS limits: {rms_response.get('message', 'Unknown error') if rms_response else 'No response'}. Using fallback capital.")
        return ACCOUNT_CAPITAL_FALLBACK

def calculate_quantity(entry_price: float, capital: float) -> int:
    """Calculates position quantity based on risk percentage and stop loss points."""
    if STOP_LOSS_POINTS <= 0:
        logger.warning("Stop loss points not set or invalid. Cannot calculate quantity based on risk. Defaulting to 1 share.")
        return 1
    
    risk_amount = capital * (RISK_PERCENT / 100.0)
    per_share_risk = STOP_LOSS_POINTS # Stop loss is in absolute points per share
    
    if per_share_risk <= 0:
        logger.error("Calculated per share risk is zero or negative. Cannot determine quantity.")
        return 0

    quantity = int(np.floor(risk_amount / per_share_risk))
    quantity = max(1, quantity) # Ensure at least 1 share

    logger.info(f"Capital: {capital:.2f}, Risk %: {RISK_PERCENT}, Risk Amount: {risk_amount:.2f}")
    logger.info(f"Stop Loss Points: {STOP_LOSS_POINTS:.2f}, Per Share Risk: {per_share_risk:.2f}, Calculated Quantity: {quantity}")
    return quantity

def get_open_position() -> dict | None:
    """Checks for an existing open position for the symbol."""
    positions_response = retry_api_call(angel_smart_api.position)
    if positions_response and positions_response.get('status') and positions_response.get('data'):
        for pos in positions_response['data']:
            if pos.get('tradingsymbol') == SYMBOL and pos.get('exchange') == EXCHANGE and float(pos.get('netqty', 0)) != 0:
                logger.info(f"Found open position: {pos['tradingsymbol']}, Net Qty: {pos['netqty']}, Buy Avg: {pos['buyavgprice']}, Sell Avg: {pos['sellavgprice']}")
                return pos
        logger.info(f"No open position found for {SYMBOL} on {EXCHANGE}.")
        return None
    else:
        logger.warning(f"Failed to fetch positions: {positions_response.get('message', 'Unknown error') if positions_response else 'No response'}")
        return None

def place_order(transaction_type: str, quantity: int, price: float = 0.0) -> dict | None:
    """Places a market order."""
    order_params = {
        "variety": "NORMAL",
        "tradingsymbol": SYMBOL,
        "symboltoken": symbol_token,
        "transactiontype": transaction_type, # BUY or SELL
        "exchange": EXCHANGE,
        "ordertype": "MARKET",
        "producttype": PRODUCT_TYPE,
        "duration": "DAY",
        "quantity": quantity,
        "price": price # Required for LIMIT, 0 for MARKET
    }
    
    logger.info(f"Placing {transaction_type} order for {quantity} shares of {SYMBOL} with parameters: {order_params}")
    response = retry_api_call(angel_smart_api.placeOrder, order_params)

    if response and response.get('status'):
        order_id = response.get('data', {}).get('orderid')
        logger.info(f"{transaction_type} order placed successfully. Order ID: {order_id}")
        return {"orderid": order_id, "status": "success"}
    else:
        error_message = response.get('message', 'Unknown error') if response else 'No response'
        logger.error(f"Failed to place {transaction_type} order: {error_message}")
        return {"status": "failed", "message": error_message}

def get_ltp() -> float | None:
    """Fetches the Last Traded Price (LTP) for the symbol."""
    params = {
        "exchange": EXCHANGE,
        "symboltoken": symbol_token
    }
    response = retry_api_call(angel_smart_api.ltpData, params)
    if response and response.get('status') and response.get('data'):
        ltp = float(response['data']['ltp'])
        return ltp
    else:
        logger.warning(f"Failed to fetch LTP for {SYMBOL}: {response.get('message', 'Unknown error') if response else 'No response'}")
        return None

def monitor_position(entry_price: float, quantity: int) -> None:
    """Monitors an open position for stop loss and take profit."""
    logger.info(f"Monitoring position: {SYMBOL}, Entry Price: {entry_price:.2f}, Quantity: {quantity}")
    
    stop_loss_price = entry_price - STOP_LOSS_POINTS
    take_profit_price = entry_price + TAKE_PROFIT_POINTS if TAKE_PROFIT_POINTS > 0 else float('inf')
    
    logger.info(f"Stop Loss Price: {stop_loss_price:.2f}, Take Profit Price: {take_profit_price:.2f}")
    
    while True:
        try:
            current_ltp = get_ltp()
            if current_ltp is None:
                time.sleep(POLLING_INTERVAL_SECONDS) # Wait before retrying LTP
                continue

            logger.info(f"Current LTP: {current_ltp:.2f} (Entry: {entry_price:.2f}, SL: {stop_loss_price:.2f}, TP: {take_profit_price:.2f})")
            
            if current_ltp <= stop_loss_price:
                logger.warning(f"STOP LOSS triggered! LTP ({current_ltp:.2f}) <= SL ({stop_loss_price:.2f}). Exiting position.")
                close_response = place_order("SELL", quantity)
                if close_response and close_response['status'] == 'success':
                    logger.info("Position successfully closed due to SL.")
                    return
                else:
                    logger.error("Failed to close position on SL. Will retry monitoring.")

            elif TAKE_PROFIT_POINTS > 0 and current_ltp >= take_profit_price:
                logger.warning(f"TAKE PROFIT triggered! LTP ({current_ltp:.2f}) >= TP ({take_profit_price:.2f}). Exiting position.")
                close_response = place_order("SELL", quantity)
                if close_response and close_response['status'] == 'success':
                    logger.info("Position successfully closed due to TP.")
                    return
                else:
                    logger.error("Failed to close position on TP. Will retry monitoring.")

            # Periodically re-check actual open positions via API in case of external closing or partial fills
            open_pos = get_open_position()
            if not open_pos or float(open_pos.get('netqty', 0)) == 0:
                logger.info("No open position found anymore. Exiting monitor.")
                return

        except KeyboardInterrupt:
            logger.info("Monitoring interrupted by user (Ctrl+C).")
            return # Allow graceful exit from monitoring loop
        except Exception as e:
            logger.error(f"Error during position monitoring: {e}", exc_info=True)
        
        time.sleep(POLLING_INTERVAL_SECONDS)

# ============================================================
# MAIN STRATEGY EXECUTION
# ============================================================
def main():
    if not login():
        logger.error("Exiting due to login failure.")
        return

    if not download_instruments():
        logger.error("Exiting due to instrument master download failure.")
        terminate_session()
        return

    if not resolve_symbol(SYMBOL, EXCHANGE, INSTRUMENT_TYPE):
        logger.error(f"Exiting due to failure resolving symbol: {SYMBOL}.")
        terminate_session()
        return

    try:
        while True:
            open_position = get_open_position()

            if open_position:
                logger.info(f"Existing position found for {SYMBOL}. Net Quantity: {open_position['netqty']}. Monitoring it.")
                try:
                    entry_price = float(open_position.get('buyavgprice', 0.0))
                    quantity = int(float(open_position.get('netqty', 0)))
                    if quantity > 0 and entry_price > 0:
                        monitor_position(entry_price, quantity)
                    else:
                        logger.warning("Existing position has zero net quantity or buy average price. Skipping monitor and checking for new signal.")
                except ValueError:
                    logger.error("Could not parse buyavgprice or netqty from existing position. This position may not be properly monitored.")
                
                # After monitoring, the position might be closed, re-check to determine next action
                open_position = get_open_position() 
            
            if not open_position: # Only look for new signals if no position is currently open
                df = fetch_history(symbol_token, TIME_FRAME)
                if df is None:
                    logger.warning("Skipping signal generation due to historical data issues. Retrying after some time.")
                    time.sleep(STRATEGY_CHECK_INTERVAL_SECONDS) 
                    continue

                df = calculate_indicators(df)
                signal = generate_signal(df)
                
                if signal == "BUY":
                    capital = get_current_capital()
                    if capital <= 0:
                        logger.error("Insufficient capital. Cannot place order. Retrying after some time.")
                        time.sleep(STRATEGY_CHECK_INTERVAL_SECONDS)
                        continue

                    # Use the last close price for quantity calculation (as it's a daily signal)
                    last_close_price = df['close'].iloc[-1]
                    quantity = calculate_quantity(last_close_price, capital)
                    if quantity <= 0:
                        logger.error("Calculated quantity is zero. Cannot place order. Retrying after some time.")
                        time.sleep(STRATEGY_CHECK_INTERVAL_SECONDS)
                        continue

                    # Fetch current LTP for actual entry price if placing a market order
                    current_ltp_for_entry = get_ltp()
                    if current_ltp_for_entry is None:
                        logger.warning("Could not get current LTP for entry. Skipping order placement. Retrying after some time.")
                        time.sleep(POLLING_INTERVAL_SECONDS) # Short wait, then re-evaluate
                        continue

                    order_response = place_order("BUY", quantity, 0.0) # Market order, price 0
                    if order_response and order_response['status'] == 'success':
                        logger.info(f"Entry order for {SYMBOL} placed at current LTP: {current_ltp_for_entry:.2f}. Starting position monitor.")
                        monitor_position(current_ltp_for_entry, quantity) # Monitor the newly opened position
                    else:
                        logger.error("Buy order failed. Not monitoring position yet. Retrying after some time.")
                else:
                    logger.info("No BUY signal. Waiting for next check.")
            
            # If no position is open or just closed, wait for the next strategy check interval
            time.sleep(STRATEGY_CHECK_INTERVAL_SECONDS) 

    except KeyboardInterrupt:
        logger.info("Strategy interrupted by user (Ctrl+C). Shutting down.")
    except Exception as e:
        logger.critical(f"An unhandled error occurred in the main loop: {e}", exc_info=True)
    finally:
        terminate_session()
        logger.info("Strategy gracefully shut down.")

if __name__ == "__main__":
    main()
