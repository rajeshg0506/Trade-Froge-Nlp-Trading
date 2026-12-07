import pyotp
import pandas as pd
import numpy as np
import ta.momentum
import ta.utils
import requests
import json
import datetime
import time
import logging
import math
from smartapi import SmartConnect
from smartapi import WebSocket

# ============================================================
# ANGEL ONE SMARTAPI CREDENTIALS — FILL THESE IN BEFORE RUNNING
# ============================================================
API_KEY = ""       # Your Angel One SmartAPI key
CLIENT_ID = ""     # Your Angel One Client ID (e.g. A123456)
PASSWORD = ""      # Your Angel One trading PIN / password
TOTP_SECRET = ""   # Your Angel One TOTP secret (the base32 secret from
                   # SmartAPI TOTP setup — NOT the rotating 6-digit code)

# ============================================================
# GLOBAL CONFIGURATION
# ============================================================
# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Strategy Parameters
TRADING_SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
INSTRUMENT_TYPE = "EQ" # Equity
TIME_FRAME = "FIVE_MINUTE" # SmartAPI interval string
PYTHON_TIMEFRAME_SECONDS = 300 # 5 minutes for looping
PRODUCT_TYPE = "INTRADAY"
RISK_PERCENT = 0.01 # 1%
DEFAULT_SL_PERCENTAGE = 0.005 # Default 0.5% stop loss for sizing and monitoring
ACCOUNT_CAPITAL_FALLBACK = 100000 # Fallback capital if rmsLimit fails

# API Endpoints
ANGELONE_INSTRUMENT_MASTER_URI = "https://margincalculator.angelbroking.com/OpenAPI_V2/files/OpenAPIScripMaster.json"

# Global variables for SmartAPI connection and instrument data
smart_api_client: SmartConnect = None
feed_token: str = ""
instrument_master_df: pd.DataFrame = None
symbol_token: str = ""

# Position Tracking
current_position = {
    "symboltoken": "",
    "quantity": 0,
    "transaction_type": "", # "BUY" or "SELL"
    "entry_price": 0.0,
    "sl_price": 0.0,
    "tp_price": 0.0,
    "order_id": ""
}

# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def validate_credentials() -> None:
    """Validate that all required credentials are provided."""
    if not API_KEY: raise ValueError("API_KEY is missing. Please fill in your Angel One SmartAPI key.")
    if not CLIENT_ID: raise ValueError("CLIENT_ID is missing. Please fill in your Angel One Client ID.")
    if not PASSWORD: raise ValueError("PASSWORD is missing. Please fill in your Angel One trading PIN/password.")
    if not TOTP_SECRET: raise ValueError("TOTP_SECRET is missing. Please fill in your Angel One TOTP secret.")

def login() -> tuple[SmartConnect, str]:
    """Initializes SmartConnect and logs in, returning the client and feed token."""
    global smart_api_client, feed_token
    logging.info("Attempting to log in to Angel One SmartAPI...")
    validate_credentials()

    try:
        # Generate TOTP
        otp = pyotp.TOTP(TOTP_SECRET).now()
        logging.info(f"Generated TOTP: {otp}")

        # Initialize SmartConnect
        smart_api_client = SmartConnect(api_key=API_KEY)

        # Generate session
        session_data = smart_api_client.generateSession(CLIENT_ID, PASSWORD, otp)
        
        if session_data and session_data.get("status"):
            logging.info("Login successful.")
            # Get feed token
            feed_token = smart_api_client.getfeedToken()
            logging.info(f"Feed token received: {feed_token[:5]}...")
            return smart_api_client, feed_token
        else:
            error_message = session_data.get("message", "Unknown error during session generation.")
            raise Exception(f"Login failed: {error_message}")

    except Exception as e:
        logging.error(f"Failed to log in: {e}")
        raise

def download_instruments() -> pd.DataFrame:
    """Downloads and parses the Angel One instrument master CSV into a DataFrame."""
    global instrument_master_df
    logging.info(f"Downloading instrument master from {ANGELONE_INSTRUMENT_MASTER_URI}...")
    try:
        response = requests.get(ANGELONE_INSTRUMENT_MASTER_URI)
        response.raise_for_status()  # Raise an exception for HTTP errors

        # Angel One returns a JSON array of objects
        instruments_data = response.json()
        instrument_master_df = pd.DataFrame(instruments_data)

        logging.info(f"Downloaded {len(instrument_master_df)} instruments.")
        return instrument_master_df
    except requests.exceptions.RequestException as e:
        logging.error(f"Error downloading instrument master: {e}")
        raise
    except json.JSONDecodeError as e:
        logging.error(f"Error decoding instrument master JSON: {e}")
        raise

def resolve_symbol(tradingsymbol: str, exchange: str, instrument_type: str) -> str:
    """Resolves tradingsymbol to symboltoken using the instrument master DataFrame."""
    global instrument_master_df, symbol_token
    if instrument_master_df is None or instrument_master_df.empty:
        raise ValueError("Instrument master data not loaded. Call download_instruments() first.")

    logging.info(f"Resolving symbol: {tradingsymbol} on {exchange} for type {instrument_type}...")

    # SmartAPI expects 'token' as symboltoken
    # Filtering for exchange, tradingsymbol, and instrumenttype
    # For equity, instrumenttype is usually 'EQ'
    filtered_df = instrument_master_df[
        (instrument_master_df['exchange'] == exchange)
        & (instrument_master_df['name'] == tradingsymbol) # 'name' field for the base symbol
        & (instrument_master_df['instrumenttype'] == instrument_type)
    ]

    if filtered_df.empty:
        raise ValueError(f"Could not find symboltoken for {tradingsymbol} on {exchange} with type {instrument_type}.")
    elif len(filtered_df) > 1:
        # In case of multiple matches (e.g., futures with different expiries, or options)
        # For equity, this shouldn't happen, but adding a check for robustness
        # Let's try to filter further if possible, or pick the first one (not ideal)
        # For now, raise an error as it implies ambiguity.
        logging.warning(f"Multiple symboltokens found for {tradingsymbol} on {exchange}. Picking the first one. Please verify.")
        symbol_token = str(filtered_df.iloc[0]['token'])
    else:
        symbol_token = str(filtered_df.iloc[0]['token'])
    
    logging.info(f"Resolved {tradingsymbol} to symboltoken: {symbol_token}")
    return symbol_token

def fetch_history(client: SmartConnect, symbol_token: str, exchange: str, interval: str) -> pd.DataFrame:
    """Fetches historical candle data from Angel One SmartAPI."""
    end_time = datetime.datetime.now()
    # Fetch enough data for RSI (e.g., 14 periods + some buffer)
    start_time = end_time - datetime.timedelta(days=10) # Roughly 10 days for 5m candles should be plenty
    
    history_params = {
        "exchange": exchange,
        "symboltoken": symbol_token,
        "interval": interval,
        "fromdate": start_time.strftime("%Y-%m-%d %H:%M"),
        "todate": end_time.strftime("%Y-%m-%d %H:%M")
    }

    for attempt in range(3):
        try:
            logging.info(f"Fetching historical data for {TRADING_SYMBOL}, interval: {interval}, attempt {attempt + 1}...")
            response = client.getCandleData(history_params)

            if response and response.get("status"):
                candles = response.get("data", [])
                if not candles:
                    logging.warning("No historical candle data received.")
                    return pd.DataFrame()

                df = pd.DataFrame(candles, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                df['timestamp'] = pd.to_datetime(df['timestamp'])
                df.set_index('timestamp', inplace=True)
                df = df.astype({'open': float, 'high': float, 'low': float, 'close': float, 'volume': int})
                logging.info(f"Successfully fetched {len(df)} historical candles.")
                return df
            else:
                error_message = response.get("message", "Unknown error")
                logging.warning(f"Failed to fetch historical data: {error_message}. Retrying...")
                time.sleep(2 ** attempt) # Exponential backoff
        except Exception as e:
            logging.error(f"Error fetching historical data: {e}. Retrying...")
            time.sleep(2 ** attempt)
    
    logging.error("Max retries reached. Failed to fetch historical data.")
    return pd.DataFrame()

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates RSI on the provided DataFrame."""
    if df.empty: return df
    df['RSI'] = ta.momentum.RSIIndicator(close=df['close'], window=14).rsi()
    return df

def generate_signal(df: pd.DataFrame) -> str:
    """Generates a trading signal based on RSI crossover."""
    if df.empty or 'RSI' not in df.columns or len(df) < 2:
        logging.warning("Not enough data or RSI not calculated for signal generation.")
        return "NONE"

    # Get the latest and previous RSI values
    latest_rsi = df['RSI'].iloc[-1]
    previous_rsi = df['RSI'].iloc[-2]

    # Check for RSI CROSS_ABOVE 30
    if previous_rsi <= 30 and latest_rsi > 30:
        logging.info(f"BUY signal: RSI ({latest_rsi:.2f}) crossed above 30 from ({previous_rsi:.2f}).")
        return "BUY"
    
    return "NONE"

def get_current_price(client: SmartConnect, exchange: str, symboltoken: str) -> float:
    """Fetches the Last Traded Price (LTP) for a given symboltoken."""
    params = {
        "exchange": exchange,
        "tradingsymbol": TRADING_SYMBOL, # Not strictly needed for LTP call but good for context
        "symboltoken": symboltoken
    }
    for attempt in range(3):
        try:
            response = client.ltpData(params)
            if response and response.get("status"):
                ltp = float(response['data']['ltp'])
                return ltp
            else:
                error_message = response.get("message", "Unknown error")
                logging.warning(f"Failed to fetch LTP: {error_message}. Retrying...")
                time.sleep(1)
        except Exception as e:
            logging.error(f"Error fetching LTP: {e}. Retrying...")
            time.sleep(1)
    logging.error("Max retries reached. Failed to fetch LTP.")
    return 0.0

def get_account_capital(client: SmartConnect) -> float:
    """Fetches available margin from RMS limits or uses fallback."""
    for attempt in range(3):
        try:
            response = client.rmsLimit()
            if response and response.get("status") and response.get("data"):
                available_margin = float(response['data']['availablecash'])
                logging.info(f"Available trading capital: {available_margin:.2f}")
                return available_margin
            else:
                error_message = response.get("message", "Unknown error")
                logging.warning(f"Failed to fetch RMS limits: {error_message}. Using fallback capital. Retrying...")
                time.sleep(1)
        except Exception as e:
            logging.error(f"Error fetching RMS limits: {e}. Using fallback capital. Retrying...")
            time.sleep(1)
    logging.error(f"Max retries reached. Failed to fetch RMS limits. Using fallback capital: {ACCOUNT_CAPITAL_FALLBACK:.2f}")
    return ACCOUNT_CAPITAL_FALLBACK

def calculate_quantity(client: SmartConnect, current_price: float, sl_price: float) -> int:
    """Calculates position quantity based on risk percentage and stop loss."""
    if sl_price >= current_price: # Stop loss cannot be above or equal to current price for a buy
        logging.error("Invalid stop loss price for quantity calculation (>= current price).")
        return 0

    account_capital = get_account_capital(client)
    if account_capital <= 0: return 0

    risk_per_share = current_price - sl_price
    if risk_per_share <= 0: 
        logging.error("Risk per share is zero or negative. Cannot calculate quantity.")
        return 0

    total_risk_capital = account_capital * RISK_PERCENT
    calculated_quantity = math.floor(total_risk_capital / risk_per_share)

    # Lot size for equity is 1
    lot_size = 1
    quantity = max(1, (calculated_quantity // lot_size) * lot_size)

    logging.info(f"Calculated Quantity: {quantity} for risk {total_risk_capital:.2f} based on SL {sl_price:.2f}")
    return quantity

def place_order(client: SmartConnect, transaction_type: str, quantity: int, price: float = 0.0) -> str:
    """Places an order with Angel One SmartAPI."""
    if quantity <= 0:
        logging.warning(f"Cannot place {transaction_type} order with quantity {quantity}.")
        return ""

    order_params = {
        "variety": "NORMAL",
        "tradingsymbol": TRADING_SYMBOL,
        "symboltoken": symbol_token,
        "transactiontype": transaction_type,
        "exchange": EXCHANGE,
        "ordertype": "MARKET", # For simplicity, using MARKET orders
        "producttype": PRODUCT_TYPE,
        "duration": "DAY",
        "quantity": quantity,
        "price": price # Required for LIMIT orders, 0 for MARKET
    }

    logging.info(f"Placing {transaction_type} order: {order_params}")
    for attempt in range(3):
        try:
            response = client.placeOrder(order_params)
            if response and response.get("status"):
                order_id = response['data']['orderid']
                logging.info(f"{transaction_type} order placed successfully. Order ID: {order_id}")
                return order_id
            else:
                error_message = response.get("message", "Unknown error")
                logging.error(f"Failed to place {transaction_type} order: {error_message}. Retrying...")
                time.sleep(2 ** attempt)
        except Exception as e:
            logging.error(f"Error placing {transaction_type} order: {e}. Retrying...")
            time.sleep(2 ** attempt)
    logging.error(f"Max retries reached. Failed to place {transaction_type} order.")
    return ""

def close_position(client: SmartConnect) -> None:
    """Closes the current open position."""
    global current_position
    if current_position["quantity"] == 0: return

    opposite_transaction_type = "SELL" if current_position["transaction_type"] == "BUY" else "BUY"
    logging.info(f"Attempting to close {current_position['transaction_type']} position of {current_position['quantity']} units.")
    
    order_id = place_order(client, opposite_transaction_type, current_position["quantity"])
    if order_id:
        logging.info(f"Position of {current_position['quantity']} {TRADING_SYMBOL} closed successfully.")
        current_position = {
            "symboltoken": "", "quantity": 0, "transaction_type": "", "entry_price": 0.0, 
            "sl_price": 0.0, "tp_price": 0.0, "order_id": ""
        }
    else:
        logging.error("Failed to close position.")

def get_open_positions(client: SmartConnect) -> dict:
    """Fetches and aggregates open positions from Angel One."""
    positions = {"buy": 0, "sell": 0}
    try:
        response = client.position()
        if response and response.get("status") and response.get("data"):
            for pos in response['data']:
                if pos.get('tradingsymbol') == TRADING_SYMBOL and pos.get('producttype') == PRODUCT_TYPE:
                    net_qty = int(pos.get('netQty', 0))
                    if net_qty > 0:
                        positions["buy"] += net_qty
                    elif net_qty < 0:
                        positions["sell"] += abs(net_qty)
        else:
            logging.warning(f"Failed to fetch open positions: {response.get('message', 'Unknown error')}")
    except Exception as e:
        logging.error(f"Error fetching open positions: {e}")
    return positions

def monitor_position(client: SmartConnect):
    """Monitors an active position for stop loss or take profit conditions."""
    global current_position
    if current_position["quantity"] == 0: return # No position to monitor

    logging.info(f"Monitoring {current_position['transaction_type']} position (Qty: {current_position['quantity']}) entered at {current_position['entry_price']:.2f}.")
    logging.info(f"SL: {current_position['sl_price']:.2f}, TP: {current_position['tp_price']:.2f}")

    while current_position["quantity"] > 0:
        try:
            ltp = get_current_price(client, EXCHANGE, current_position["symboltoken"])
            if ltp == 0.0:
                logging.warning("Could not fetch LTP for monitoring. Retrying...")
                time.sleep(5)
                continue

            # Check for BUY position exit conditions
            if current_position["transaction_type"] == "BUY":
                if ltp <= current_position["sl_price"] and current_position["sl_price"] > 0: # SL hit
                    logging.warning(f"STOP LOSS HIT for BUY position! LTP: {ltp:.2f} <= SL: {current_position['sl_price']:.2f}")
                    close_position(client)
                    break
                if current_position["tp_price"] > 0 and ltp >= current_position["tp_price"]: # TP hit
                    logging.info(f"TAKE PROFIT HIT for BUY position! LTP: {ltp:.2f} >= TP: {current_position['tp_price']:.2f}")
                    close_position(client)
                    break

            # Add conditions for SELL position if strategy supports it
            # For this specific strategy, we only have BUY.

            time.sleep(5) # Poll every 5 seconds

        except KeyboardInterrupt:
            logging.info("Monitoring interrupted by user (Ctrl+C). Attempting graceful shutdown...")
            close_position(client)
            raise
        except Exception as e:
            logging.error(f"Error during position monitoring: {e}")
            time.sleep(10)

def main():
    global smart_api_client, symbol_token, current_position
    try:
        # 1. Login to SmartAPI
        smart_api_client, _ = login()

        # 2. Download and resolve instrument details
        download_instruments()
        symbol_token = resolve_symbol(TRADING_SYMBOL, EXCHANGE, INSTRUMENT_TYPE)
        if not symbol_token:
            logging.error(f"Failed to resolve symboltoken for {TRADING_SYMBOL}. Exiting.")
            return
        current_position["symboltoken"] = symbol_token # Store symbol token in global position tracking

        logging.info(f"Starting strategy for {TRADING_SYMBOL} ({symbol_token}) on {EXCHANGE} in {TIME_FRAME} interval.")

        while True:
            # Check if there's an existing open position to ensure single position logic
            open_positions = get_open_positions(smart_api_client)
            is_long_position_open = open_positions["buy"] > 0
            # For this BUY-only strategy, we only care about long positions

            # If a position is open, update global current_position for monitoring
            if is_long_position_open and current_position["quantity"] == 0:
                # This handles cases where position might be open from a previous run or manual trade
                # For now, we assume we only manage positions opened by this script
                # More robust logic would involve querying details of that open position.
                logging.warning("Detected an open long position not managed by this script. Manual intervention might be required.")
                # For this simple example, we'll try to sync or just wait for it to close if it's the target symbol
                current_position["quantity"] = open_positions["buy"]
                current_position["transaction_type"] = "BUY"
                # Note: Entry price, SL, TP won't be known for externally opened positions.
                # If this strategy only opens ONE position, we must wait for it to close.
                logging.info("Strategy will pause signal generation and monitor existing position if its from this script.")

            # 3. Fetch historical data
            df = fetch_history(smart_api_client, symbol_token, EXCHANGE, TIME_FRAME)
            if df.empty or len(df) < 30: # Need enough data for RSI (14 periods + buffer)
                logging.warning(f"Insufficient historical data ({len(df)} candles). Waiting...")
                time.sleep(PYTHON_TIMEFRAME_SECONDS)
                continue

            # 4. Calculate indicators
            df = calculate_indicators(df)
            if 'RSI' not in df.columns or df['RSI'].isnull().any():
                logging.warning("RSI calculation failed or resulted in NaNs. Waiting...")
                time.sleep(PYTHON_TIMEFRAME_SECONDS)
                continue

            # 5. Generate trading signal
            signal = generate_signal(df)

            # 6. Execute trade based on signal and position status
            if signal == "BUY" and not is_long_position_open:
                entry_price = df['close'].iloc[-1] # Entry at latest candle close
                sl_price = entry_price * (1 - DEFAULT_SL_PERCENTAGE) # Dynamic SL for BUY trade
                # tp_price = 0.0 # No TP for this strategy
                
                quantity = calculate_quantity(smart_api_client, entry_price, sl_price)
                if quantity > 0:
                    order_id = place_order(smart_api_client, "BUY", quantity)
                    if order_id:
                        current_position.update({
                            "quantity": quantity,
                            "transaction_type": "BUY",
                            "entry_price": entry_price,
                            "sl_price": sl_price,
                            "tp_price": 0.0, # No TP
                            "order_id": order_id
                        })
                        logging.info(f"Trade entered: BUY {quantity} {TRADING_SYMBOL} at {entry_price:.2f}. SL: {sl_price:.2f}")
                        # Monitor position until closed
                        monitor_position(smart_api_client)
                else:
                    logging.warning("Calculated quantity is zero. Not placing order.")
            elif is_long_position_open and current_position["quantity"] > 0:
                # If already in a managed position, just monitor it.
                logging.info("Currently in a long position. Monitoring for exit conditions...")
                monitor_position(smart_api_client)
            else:
                logging.info("No signal or position already open. Waiting for next candle...")
            
            # Wait for the next candle
            time.sleep(PYTHON_TIMEFRAME_SECONDS)

    except KeyboardInterrupt:
        logging.info("Strategy interrupted by user (Ctrl+C). Attempting graceful shutdown...")
    except Exception as e:
        logging.critical(f"An unhandled error occurred in main loop: {e}", exc_info=True)
    finally:
        # Ensure graceful shutdown
        if current_position["quantity"] > 0:
            logging.warning("Exiting with an open position. Attempting to close...")
            close_position(smart_api_client)
        if smart_api_client:
            try:
                smart_api_client.terminateSession(CLIENT_ID)
                logging.info("SmartAPI session terminated.")
            except Exception as e:
                logging.error(f"Error terminating session: {e}")
        logging.info("Strategy execution finished.")

if __name__ == "__main__":
    main()