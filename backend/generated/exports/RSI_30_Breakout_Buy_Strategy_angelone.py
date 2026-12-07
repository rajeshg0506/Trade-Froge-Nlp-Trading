import smartapi.smartConnect as sc
import pyotp
import datetime
import time
import json
import requests
import pandas as pd
import numpy as np
import ta.momentum # For RSI
import logging
import sys # For sys.exit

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
STRATEGY_SYMBOL = "RELIANCE"
STRATEGY_EXCHANGE = "NSE"
STRATEGY_PRODUCT_TYPE = "DELIVERY" # For 1D timeframe, DELIVERY is more appropriate
STRATEGY_TIMEFRAME_ANGELONE = "ONE_DAY" # SmartAPI interval string for 1D
STRATEGY_RISK_PERCENT = 1.0 # 1% of capital
DEFAULT_STOP_LOSS_PERCENT_OF_ENTRY = 0.01 # 1% of entry price if no fixed SL is given
DEFAULT_ACCOUNT_CAPITAL = 100000.0 # Fallback capital if rmsLimit fails
POLLING_INTERVAL_SECONDS = 15 # How often to check LTP and signals in seconds
HISTORY_DAYS_FOR_INDICATOR = 30 # Number of days to fetch for daily candles (RSI needs ~14)
MAX_RETRY_ATTEMPTS = 5 # Max retries for API calls

# ============================================================
# GLOBAL STATE AND LOGGING
# ============================================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[logging.StreamHandler(sys.stdout)]) # Log to stdout

smart_api_client: sc.SmartConnect | None = None
instrument_df: pd.DataFrame | None = None
POSITION_OPEN: bool = False
POSITION_DETAILS: dict = {
    "tradingsymbol": None,
    "symboltoken": None,
    "quantity": 0,
    "entry_price": 0.0,
    "stop_loss_price": 0.0,
    "take_profit_price": 0.0,
    "transaction_type": None # "BUY" or "SELL"
}

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def login() -> sc.SmartConnect:
    """Logs into Angel One SmartAPI and returns the client object."""
    global smart_api_client

    if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
        missing_credentials = [name for name, val in {"API_KEY": API_KEY, "CLIENT_ID": CLIENT_ID, "PASSWORD": PASSWORD, "TOTP_SECRET": TOTP_SECRET}.items() if not val]
        raise ValueError(f"Missing Angel One SmartAPI credentials: {', '.join(missing_credentials)}. Please fill them in.")

    try:
        smart_api_client = sc.SmartConnect(api_key=API_KEY)
        otp = pyotp.TOTP(TOTP_SECRET).now()
        logging.info(f"Generated OTP: {otp}")
        data = smart_api_client.generateSession(CLIENT_ID, PASSWORD, otp)

        if data and data.get("status"):
            logging.info(f"Login successful for client: {CLIENT_ID}")
            refreshToken = data['data']['refreshToken']
            # Set tokens using the correct methods
            smart_api_client.setAccessToken(data['data']['jwtToken'])
            smart_api_client.setRefreshToken(refreshToken)
            
            # Fetch and set feed token
            feedToken = smart_api_client.getfeedToken()
            smart_api_client.setFeedToken(feedToken)
            
            return smart_api_client
        else:
            raise ValueError(f"Login failed: {data.get('message', 'Unknown error')}. Response: {data}")
    except Exception as e:
        logging.error(f"Error during login: {e}")
        raise

def download_instruments():
    """Downloads and caches the Angel One instrument master."""
    global instrument_df
    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            logging.info(f"Downloading instrument master (Attempt {attempt + 1}/{MAX_RETRY_ATTEMPTS})...")
            url = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
            response = requests.get(url, timeout=10)
            response.raise_for_status() # Raise an exception for HTTP errors (4xx or 5xx)
            instrument_list = response.json()
            instrument_df = pd.DataFrame(instrument_list)
            
            # Clean up column names by stripping whitespace
            instrument_df.columns = instrument_df.columns.str.strip()
            # Convert relevant columns to string to prevent comparison errors
            instrument_df['exch_seg'] = instrument_df['exch_seg'].astype(str)
            instrument_df['symbol'] = instrument_df['symbol'].astype(str)
            instrument_df['instrumenttype'] = instrument_df['instrumenttype'].astype(str)
            instrument_df['token'] = instrument_df['token'].astype(str)
            
            logging.info("Instrument master downloaded successfully.")
            return instrument_df
        except (requests.exceptions.RequestException, json.JSONDecodeError) as e:
            logging.warning(f"Failed to download instrument master (Attempt {attempt + 1}): {e}")
            time.sleep(POLLING_INTERVAL_SECONDS) # Wait before retrying
    
    logging.error(f"Failed to download instrument master after {MAX_RETRY_ATTEMPTS} attempts.")
    raise RuntimeError("Failed to download instrument master.")


def resolve_symbol(
    tradingsymbol: str,
    exchange: str,
    instrument_type: str = "EQ", # Default for equity
    expiry: str | None = None,
    strike: float | None = None,
    option_type: str | None = None
) -> str:
    """
    Resolves a trading symbol to its SmartAPI symboltoken.
    Requires instrument_df to be loaded globally.
    """
    if instrument_df is None:
        raise RuntimeError("Instrument master not loaded. Call download_instruments() first.")

    # Filter by exchange and symbol
    filtered_df = instrument_df[
        (instrument_df['exch_seg'].str.upper() == exchange.upper()) &
        (instrument_df['symbol'].str.upper() == tradingsymbol.upper())
    ].copy() # Use .copy() to avoid SettingWithCopyWarning

    # Further filter by instrument type
    if instrument_type:
        filtered_df = filtered_df[
            (filtered_df['instrumenttype'].str.upper() == instrument_type.upper())
        ]
    
    # For F&O, add expiry, strike, option_type filters
    if instrument_type in ["FUT", "OPT"]:
        if expiry:
            filtered_df = filtered_df[filtered_df['expiry'].astype(str) == expiry]
        if strike is not None:
            filtered_df = filtered_df[filtered_df['strike'].astype(str) == str(int(strike))]
        if option_type:
            filtered_df = filtered_df[filtered_df['name'].str.contains(option_type.upper(), na=False)]

    if filtered_df.empty:
        raise ValueError(f"Symbol {tradingsymbol} not found on {exchange} with type {instrument_type}.")
    elif len(filtered_df) > 1:
        logging.warning(f"Multiple matches found for {tradingsymbol} on {exchange}, type {instrument_type}. Picking the first one. Matches:\n{filtered_df[['symbol', 'instrumenttype', 'expiry', 'strike', 'optiontype', 'token']]}")
        # In a real scenario, more sophisticated filtering might be needed (e.g., nearest expiry for futures)
        return filtered_df.iloc[0]['token']
    else:
        return filtered_df.iloc[0]['token']

def fetch_history(smart_api_client: sc.SmartConnect, symbol_token: str, interval: str, num_days: int) -> pd.DataFrame:
    """Fetches historical candle data with retry logic."""
    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            end_time = datetime.datetime.now()
            # For 1-day interval, fetching 'num_days' days ensures we have enough data.
            start_time = end_time - datetime.timedelta(days=num_days)

            historicParam = {
                "exchange": STRATEGY_EXCHANGE,
                "symboltoken": symbol_token,
                "interval": interval,
                "fromdate": start_time.strftime('%Y-%m-%d %H:%M'),
                "todate": end_time.strftime('%Y-%m-%d %H:%M')
            }
            
            logging.info(f"Fetching historical data for {symbol_token} (Attempt {attempt + 1}/{MAX_RETRY_ATTEMPTS})...")
            response = smart_api_client.getCandleData(historicParam)

            if response and response.get('status') and 'data' in response:
                data = response['data']
                if not data:
                    logging.warning(f"No historical data received for {symbol_token}. Response: {response}")
                    return pd.DataFrame()

                df = pd.DataFrame(data, columns=['date', 'open', 'high', 'low', 'close', 'volume'])
                df['date'] = pd.to_datetime(df['date'])
                df.set_index('date', inplace=True)
                df['open'] = pd.to_numeric(df['open'])
                df['high'] = pd.to_numeric(df['high'])
                df['low'] = pd.to_numeric(df['low'])
                df['close'] = pd.to_numeric(df['close'])
                df['volume'] = pd.to_numeric(df['volume'])
                logging.info(f"Fetched {len(df)} historical candles successfully.")
                return df
            else:
                logging.warning(f"Failed to fetch historical data (Attempt {attempt + 1}): {response.get('message', 'Unknown error')}. Response: {response}")
                time.sleep(POLLING_INTERVAL_SECONDS)
        except Exception as e:
            logging.warning(f"Error fetching historical data (Attempt {attempt + 1}): {e}")
            time.sleep(POLLING_INTERVAL_SECONDS)
    
    logging.error(f"Failed to fetch historical data after {MAX_RETRY_ATTEMPTS} attempts.")
    return pd.DataFrame()

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates RSI on the given DataFrame."""
    if df.empty:
        return df
    
    # Ensure 'close' column is numeric
    if not pd.api.types.is_numeric_dtype(df['close']):
        df['close'] = pd.to_numeric(df['close'], errors='coerce')
        df.dropna(subset=['close'], inplace=True)
        if df.empty:
            logging.error("Close price column became empty after numeric conversion.")
            return df

    # Calculate RSI (default window 14)
    df['RSI'] = ta.momentum.RSIIndicator(close=df['close'], window=14).rsi()
    return df

def generate_signal(df: pd.DataFrame) -> str | None:
    """Generates a trading signal based on the strategy rules."""
    if df.empty or 'RSI' not in df.columns or len(df) < 14: # RSI needs at least 14 periods
        logging.warning("Insufficient data or missing RSI for signal generation. Need at least 14 candles.")
        return None

    # Get the latest RSI value
    latest_rsi = df['RSI'].iloc[-1]
    
    # Entry condition: Buy when RSI > 30
    if latest_rsi > 30:
        logging.info(f"BUY signal detected: Latest RSI ({latest_rsi:.2f}) > 30.")
        return "BUY"
    
    return None

def get_account_capital(smart_api_client: sc.SmartConnect) -> float:
    """Fetches available capital from RMS limits or returns default with retry logic."""
    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            rms_data = smart_api_client.rmsLimit()
            if rms_data and rms_data.get("status") and 'data' in rms_data:
                available_cash = float(rms_data['data'].get('availablecash', DEFAULT_ACCOUNT_CAPITAL))
                logging.info(f"Available trading capital from RMS: {available_cash:.2f}")
                return available_cash
            else:
                logging.warning(f"Could not fetch RMS limits (Attempt {attempt + 1}). Response: {rms_data.get('message', 'Unknown error')}")
                time.sleep(POLLING_INTERVAL_SECONDS)
        except Exception as e:
            logging.warning(f"Error fetching RMS limits (Attempt {attempt + 1}): {e}")
            time.sleep(POLLING_INTERVAL_SECONDS)
    
    logging.error(f"Failed to fetch RMS limits after {MAX_RETRY_ATTEMPTS} attempts. Using default capital: {DEFAULT_ACCOUNT_CAPITAL:.2f}")
    return DEFAULT_ACCOUNT_CAPITAL

def calculate_quantity(
    smart_api_client: sc.SmartConnect,
    symbol_token: str,
    entry_price: float,
    risk_percent: float,
    stop_loss_points: float # Expected absolute points, typically 0 implies calculate based on %
) -> int:
    """Calculates the trading quantity based on risk percentage and stop loss."""
    account_capital = get_account_capital(smart_api_client)
    
    if entry_price <= 0:
        logging.error("Entry price must be positive to calculate quantity.")
        return 0

    risk_amount_per_trade = account_capital * (risk_percent / 100)

    # Determine risk per share
    if stop_loss_points <= 0: # If stop_loss_points is not explicitly defined (0), calculate as % of entry price
        per_share_risk = entry_price * DEFAULT_STOP_LOSS_PERCENT_OF_ENTRY
        if per_share_risk <= 0:
            logging.error(f"Calculated per share risk is zero or negative ({per_share_risk:.2f}). Cannot determine quantity.")
            return 0
    else: # Use provided stop_loss_points as absolute risk per share
        per_share_risk = stop_loss_points
        if per_share_risk <= 0:
            logging.error(f"Provided stop loss points ({stop_loss_points:.2f}) must be positive to calculate quantity.")
            return 0

    quantity = int(risk_amount_per_trade / per_share_risk)
    
    if quantity < 1:
        logging.warning(f"Calculated quantity is less than 1 ({quantity}). Setting to 1.")
        return 1
    
    logging.info(f"Calculated quantity: {quantity} for entry price {entry_price:.2f}, risk {risk_percent}%, per share risk {per_share_risk:.2f}")
    return quantity

def place_order(
    smart_api_client: sc.SmartConnect,
    trading_symbol: str,
    symbol_token: str,
    exchange: str,
    product_type: str,
    transaction_type: str, # "BUY" or "SELL"
    quantity: int,
    price: float = 0.0, # 0 for MARKET order
    order_type: str = "MARKET", # "MARKET" or "LIMIT"
    variety: str = "NORMAL"
) -> dict:
    """Places an order with Angel One SmartAPI with retry logic."""
    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            order_params = {
                "variety": variety,
                "tradingsymbol": trading_symbol,
                "symboltoken": symbol_token,
                "transactiontype": transaction_type,
                "exchange": exchange,
                "ordertype": order_type,
                "producttype": product_type,
                "duration": "DAY",
                "quantity": quantity,
                "price": price if order_type == "LIMIT" else 0.0 # Price must be float
            }
            logging.info(f"Placing {transaction_type} order (Attempt {attempt + 1}/{MAX_RETRY_ATTEMPTS}): {order_params}")
            response = smart_api_client.placeOrder(order_params)

            if response and response.get("status"):
                logging.info(f"{transaction_type} order successful. Order ID: {response.get('data', {}).get('orderid')}. Response: {response}")
                return response
            else:
                logging.warning(f"{transaction_type} order failed (Attempt {attempt + 1}). Message: {response.get('message', 'Unknown error')}. Response: {response}")
                time.sleep(POLLING_INTERVAL_SECONDS) # Wait before retrying
        except Exception as e:
            logging.warning(f"Error placing order (Attempt {attempt + 1}): {e}")
            time.sleep(POLLING_INTERVAL_SECONDS) # Wait before retrying
    
    logging.error(f"Failed to place {transaction_type} order after {MAX_RETRY_ATTEMPTS} attempts for {trading_symbol}.")
    return {"status": False, "message": "Failed to place order after multiple attempts."}

def close_position(
    smart_api_client: sc.SmartConnect,
    trading_symbol: str,
    symbol_token: str,
    exchange: str,
    product_type: str,
    quantity: int,
    position_transaction_type: str # Original transaction type of the position, e.g., "BUY" for a long position
) -> bool:
    """Closes an existing position."""
    opposite_transaction_type = "SELL" if position_transaction_type == "BUY" else "BUY"
    logging.info(f"Attempting to close position of {quantity} {trading_symbol} (original: {position_transaction_type}) with {opposite_transaction_type} order.")
    response = place_order(
        smart_api_client=smart_api_client,
        trading_symbol=trading_symbol,
        symbol_token=symbol_token,
        exchange=exchange,
        product_type=product_type,
        transaction_type=opposite_transaction_type,
        quantity=quantity,
        order_type="MARKET" # Always market order for exiting
    )
    if response and response.get("status"):
        logging.info(f"Position of {quantity} {trading_symbol} closed successfully.")
        return True
    else:
        logging.error(f"Failed to close position for {trading_symbol}. Message: {response.get('message', 'N/A')}")
        return False

def get_latest_ltp(smart_api_client: sc.SmartConnect, exchange: str, symbol_token: str) -> float:
    """Fetches the Last Traded Price (LTP) with retry logic."""
    for attempt in range(MAX_RETRY_ATTEMPTS):
        try:
            ltp_data = smart_api_client.ltpData(exchange, STRATEGY_SYMBOL, symbol_token)
            if ltp_data and ltp_data.get("status") and 'data' in ltp_data:
                ltp = float(ltp_data['data']['ltp'])
                return ltp
            else:
                logging.warning(f"Could not fetch LTP for {STRATEGY_SYMBOL} (Attempt {attempt + 1}). Response: {ltp_data.get('message', 'Unknown error')}")
                time.sleep(POLLING_INTERVAL_SECONDS)
        except Exception as e:
            logging.warning(f"Error fetching LTP for {STRATEGY_SYMBOL} (Attempt {attempt + 1}): {e}")
            time.sleep(POLLING_INTERVAL_SECONDS)
    
    logging.error(f"Failed to fetch LTP after {MAX_RETRY_ATTEMPTS} attempts for {STRATEGY_SYMBOL}.")
    return 0.0

def monitor_position():
    """Monitors the open position for Stop Loss and Take Profit."""
    global POSITION_OPEN, POSITION_DETAILS

    if not POSITION_OPEN:
        return

    trading_symbol = POSITION_DETAILS["tradingsymbol"]
    symbol_token = POSITION_DETAILS["symboltoken"]
    quantity = POSITION_DETAILS["quantity"]
    entry_price = POSITION_DETAILS["entry_price"]
    stop_loss_price = POSITION_DETAILS["stop_loss_price"]
    take_profit_price = POSITION_DETAILS["take_profit_price"]
    transaction_type = POSITION_DETAILS["transaction_type"]

    logging.info(f"Monitoring position for {trading_symbol}: Qty={quantity}, Entry={entry_price:.2f}, SL={stop_loss_price:.2f}, TP={take_profit_price:.2f}")

    current_ltp = get_latest_ltp(smart_api_client, STRATEGY_EXCHANGE, symbol_token)

    if current_ltp <= 0:
        logging.warning("Failed to get latest LTP, skipping position monitoring for this cycle.")
        return

    logging.info(f"Current LTP for {trading_symbol}: {current_ltp:.2f}")

    if transaction_type == "BUY": # Long position
        if stop_loss_price > 0 and current_ltp <= stop_loss_price:
            logging.warning(f"Stop Loss hit for {trading_symbol}! LTP ({current_ltp:.2f}) <= SL ({stop_loss_price:.2f}).")
            if close_position(smart_api_client, trading_symbol, symbol_token, STRATEGY_EXCHANGE, STRATEGY_PRODUCT_TYPE, quantity, "BUY"):
                POSITION_OPEN = False
                POSITION_DETAILS = {k: None for k in POSITION_DETAILS} # Reset position details
                logging.info("Long position closed due to Stop Loss.")
        elif take_profit_price > 0 and current_ltp >= take_profit_price:
            logging.info(f"Take Profit hit for {trading_symbol}! LTP ({current_ltp:.2f}) >= TP ({take_profit_price:.2f}).")
            if close_position(smart_api_client, trading_symbol, symbol_token, STRATEGY_EXCHANGE, STRATEGY_PRODUCT_TYPE, quantity, "BUY"):
                POSITION_OPEN = False
                POSITION_DETAILS = {k: None for k in POSITION_DETAILS} # Reset position details
                logging.info("Long position closed due to Take Profit.")
    # Add logic for SELL (short) positions if strategy supports
    # elif transaction_type == "SELL":
    #     if stop_loss_price > 0 and current_ltp >= stop_loss_price:
    #         logging.warning(f"Stop Loss hit for {trading_symbol}! LTP ({current_ltp:.2f}) >= SL ({stop_loss_price:.2f}).")
    #         if close_position(smart_api_client, trading_symbol, symbol_token, STRATEGY_EXCHANGE, STRATEGY_PRODUCT_TYPE, quantity, "SELL"):
    #             POSITION_OPEN = False
    #             POSITION_DETAILS = {k: None for k in POSITION_DETAILS}
    #             logging.info("Short position closed due to Stop Loss.")
    #     elif take_profit_price > 0 and current_ltp <= take_profit_price:
    #         logging.info(f"Take Profit hit for {trading_symbol}! LTP ({current_ltp:.2f}) <= TP ({take_profit_price:.2f}).")
    #         if close_position(smart_api_client, trading_symbol, symbol_token, STRATEGY_EXCHANGE, STRATEGY_PRODUCT_TYPE, quantity, "SELL"):
    #             POSITION_OPEN = False
    #             POSITION_DETAILS = {k: None for k in POSITION_DETAILS}
    #             logging.info("Short position closed due to Take Profit.")

def main():
    """Main function to run the trading strategy."""
    global smart_api_client, POSITION_OPEN, POSITION_DETAILS

    try:
        smart_api_client = login()
        download_instruments()

        symbol_token = resolve_symbol(STRATEGY_SYMBOL, STRATEGY_EXCHANGE, instrument_type="EQ")
        if not symbol_token:
            logging.error(f"Could not resolve symboltoken for {STRATEGY_SYMBOL}. Exiting.")
            sys.exit(1)

        POSITION_DETAILS["tradingsymbol"] = STRATEGY_SYMBOL
        POSITION_DETAILS["symboltoken"] = symbol_token

        logging.info(f"Starting strategy for {STRATEGY_SYMBOL} (Token: {symbol_token}) on {STRATEGY_EXCHANGE}...")

        while True:
            try:
                if not POSITION_OPEN:
                    df_history = fetch_history(smart_api_client, symbol_token, STRATEGY_TIMEFRAME_ANGELONE, HISTORY_DAYS_FOR_INDICATOR)
                    if df_history.empty or len(df_history) < 14: # RSI needs at least 14 periods
                        logging.warning(f"Not enough historical data (need >= 14, got {len(df_history)}). Retrying...")
                        time.sleep(POLLING_INTERVAL_SECONDS)
                        continue

                    df_history = calculate_indicators(df_history)
                    signal = generate_signal(df_history)

                    if signal == "BUY":
                        logging.info("BUY signal confirmed. Checking for existing positions.")
                        
                        # In a production system, you'd query smartApi.position() or smartApi.orderBook()
                        # to ensure no open position or pending orders. For simplicity here, we rely on POSITION_OPEN.
                        if not POSITION_OPEN:
                            latest_close_price = df_history['close'].iloc[-1]
                            # Use latest close as entry price estimate for market order calculation
                            entry_price_estimate = latest_close_price 
                            
                            # Calculate stop loss points for quantity calculation
                            calculated_stop_loss_points = entry_price_estimate * DEFAULT_STOP_LOSS_PERCENT_OF_ENTRY
                            
                            quantity_to_trade = calculate_quantity(
                                smart_api_client=smart_api_client,
                                symbol_token=symbol_token,
                                entry_price=entry_price_estimate,
                                risk_percent=STRATEGY_RISK_PERCENT,
                                stop_loss_points=calculated_stop_loss_points
                            )

                            if quantity_to_trade > 0:
                                logging.info(f"Placing BUY order for {quantity_to_trade} shares of {STRATEGY_SYMBOL}.")
                                order_response = place_order(
                                    smart_api_client=smart_api_client,
                                    trading_symbol=STRATEGY_SYMBOL,
                                    symbol_token=symbol_token,
                                    exchange=STRATEGY_EXCHANGE,
                                    product_type=STRATEGY_PRODUCT_TYPE,
                                    transaction_type="BUY",
                                    quantity=quantity_to_trade,
                                    order_type="MARKET"
                                )

                                if order_response and order_response.get("status"):
                                    POSITION_OPEN = True
                                    POSITION_DETAILS["quantity"] = quantity_to_trade
                                    # Update entry price from order confirmation if available, otherwise use estimate
                                    POSITION_DETAILS["entry_price"] = entry_price_estimate 
                                    POSITION_DETAILS["transaction_type"] = "BUY"
                                    # Calculate actual stop loss price
                                    POSITION_DETAILS["stop_loss_price"] = entry_price_estimate * (1 - DEFAULT_STOP_LOSS_PERCENT_OF_ENTRY)
                                    POSITION_DETAILS["take_profit_price"] = 0.0 # No take profit specified
                                    logging.info(f"Position opened. Details: {POSITION_DETAILS}")
                                else:
                                    logging.error("Failed to open position after BUY signal. Will retry signal detection.")
                            else:
                                logging.warning("Calculated quantity is 0. Not placing order. Will retry signal detection.")
                        else:
                            logging.info("BUY signal, but position already open. Skipping new entry.")
                    else:
                        logging.info("No BUY signal. Waiting...")
                else:
                    monitor_position()

            except requests.exceptions.RequestException as re:
                logging.error(f"Network/HTTP Error in main loop: {re}. Retrying after sleep.")
            except ValueError as ve:
                logging.error(f"Configuration/Data Error in main loop: {ve}. Check inputs and instrument master.")
            except Exception as e:
                logging.error(f"An unexpected error occurred in main loop: {e}", exc_info=True)

            time.sleep(POLLING_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logging.info("Strategy interrupted by user. Shutting down gracefully.")
    except Exception as e:
        logging.critical(f"Critical error during strategy initialization or execution: {e}", exc_info=True)
    finally:
        if smart_api_client:
            try:
                smart_api_client.terminateSession(CLIENT_ID)
                logging.info("SmartAPI session terminated.")
            except Exception as e:
                logging.error(f"Error terminating SmartAPI session: {e}")

if __name__ == "__main__":
    main()