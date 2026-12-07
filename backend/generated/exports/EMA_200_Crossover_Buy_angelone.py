import pyotp
import datetime
import time
import logging
import sys
import json
import pandas as pd
import numpy as np
import requests
from smartapi import SmartConnect
from smartapi.webSocketClient import SmartWebSocket
from ta.trend import ema_indicator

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
SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
TIMEFRAME = "15m"
PRODUCT_TYPE = "INTRADAY"
RISK_PERCENT = 1.0
STOP_LOSS_POINTS = 300.0 # Stop loss in absolute points from entry price
TAKE_PROFIT_POINTS = 0.0 # Take profit in absolute points from entry price (0 for no TP)
TRAILING_STOP_ENABLED = False
POLL_INTERVAL_SECONDS = 5 # How often to check for SL/TP/TS or new signals
MAX_RETRIES = 3 # Max retries for API calls
INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("tradeforge_strategy.log"),
        logging.StreamHandler(sys.stdout)
    ]
)

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def login() -> tuple[SmartConnect, str]:
    """Logs into Angel One SmartAPI and returns the SmartConnect object and feed token."""
    if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
        missing_creds = [
            name for name, value in {
                "API_KEY": API_KEY,
                "CLIENT_ID": CLIENT_ID,
                "PASSWORD": PASSWORD,
                "TOTP_SECRET": TOTP_SECRET
            }.items() if not value
        ]
        raise ValueError(f"Missing Angel One SmartAPI credentials: {', '.join(missing_creds)}. Please fill them in.")

    try:
        # Generate TOTP
        otp = pyotp.TOTP(TOTP_SECRET).now()
        logging.info(f"Generated OTP: {otp}")

        # Initialize SmartConnect
        smartApi = SmartConnect(api_key=API_KEY)

        # Generate session
        session_data = smartApi.generateSession(
            CLIENT_ID,
            PASSWORD,
            otp
        )

        if session_data and session_data.get("status"):
            logging.info("SmartAPI session generated successfully.")
            # Get feed token for live market data
            feed_token = smartApi.getfeedToken()
            logging.info("Feed token received.")
            return smartApi, feed_token
        else:
            error_message = session_data.get("message", "Unknown error during session generation.")
            raise Exception(f"Failed to generate SmartAPI session: {error_message}")

    except Exception as e:
        logging.error(f"Login failed: {e}")
        raise

def download_instruments() -> list[dict]:
    """Downloads the latest instrument master data."""
    for attempt in range(MAX_RETRIES):
        try:
            logging.info(f"Downloading instrument master from {INSTRUMENT_MASTER_URL} (Attempt {attempt + 1}/{MAX_RETRIES})")
            response = requests.get(INSTRUMENT_MASTER_URL, timeout=10)
            response.raise_for_status() # Raise an exception for HTTP errors
            return response.json()
        except requests.exceptions.RequestException as e:
            logging.warning(f"Failed to download instrument master: {e}")
            time.sleep(POLL_INTERVAL_SECONDS)
    raise Exception("Failed to download instrument master after multiple retries.")

def resolve_symbol(
    instruments: list[dict],
    tradingsymbol: str,
    exchange: str,
    instrument_type: str = "EQ",
    expiry: str = None,
    strike: float = None,
    option_type: str = None
) -> tuple[str, int]:
    """Resolves tradingsymbol to Angel One symboltoken and lot size."""
    matching_instruments = []
    for instrument in instruments:
        if instrument.get("symbol") == tradingsymbol and \
           instrument.get("exchange") == exchange and \
           instrument.get("instrumenttype") == instrument_type:
            
            # Additional checks for F&O
            if instrument_type in ["OPT", "FUT"]:
                if expiry and instrument.get("expiry") != expiry:
                    continue
                if strike and float(instrument.get("strike")) != strike:
                    continue
                if option_type and instrument.get("optionsType") != option_type:
                    continue
            
            matching_instruments.append(instrument)

    if not matching_instruments:
        raise ValueError(f"Symbol not found: {tradingsymbol} on {exchange} ({instrument_type})")
    elif len(matching_instruments) > 1:
        # For equity, sometimes there are multiple entries like 'RELIANCE-EQ', 'RELIANCE'.
        # Prioritize 'EQ' if instrument_type is EQ, or exact symbol match for safety.
        exact_match = [inst for inst in matching_instruments if inst.get("name") == tradingsymbol]
        if len(exact_match) == 1:
            chosen_instrument = exact_match[0]
        else:
            # Fallback for equity: often the one with instrumenttype 'EQ' is correct
            eq_matches = [inst for inst in matching_instruments if inst.get('instrumenttype') == 'EQ']
            if len(eq_matches) == 1:
                chosen_instrument = eq_matches[0]
            else:
                # If still ambiguous, raise error
                raise ValueError(
                    f"Multiple matches found for {tradingsymbol} on {exchange} ({instrument_type}). Please refine criteria: {matching_instruments}"
                )
    else:
        chosen_instrument = matching_instruments[0]

    symboltoken = chosen_instrument.get("token")
    lotsize = int(chosen_instrument.get("lotsize", 1)) # Default lot size to 1 for equity
    
    logging.info(f"Resolved {tradingsymbol} to token {symboltoken} (Lot Size: {lotsize}).")
    return symboltoken, lotsize

def fetch_history(
    smartapi: SmartConnect,
    symboltoken: str,
    exchange: str,
    interval: str,
    from_date: datetime.datetime,
    to_date: datetime.datetime
) -> pd.DataFrame:
    """Fetches historical candle data from Angel One SmartAPI."""
    timeframe_map = {
        "1m": "ONE_MINUTE",
        "3m": "THREE_MINUTE",
        "5m": "FIVE_MINUTE",
        "10m": "TEN_MINUTE",
        "15m": "FIFTEEN_MINUTE",
        "30m": "THIRTY_MINUTE",
        "1h": "ONE_HOUR",
        "1d": "ONE_DAY"
    }

    angel_interval = timeframe_map.get(interval)
    if not angel_interval:
        if interval == "1w": # Resample weekly
            angel_interval = "ONE_DAY"
        elif interval == "1mo": # Resample monthly
            angel_interval = "ONE_DAY"
        else:
            raise ValueError(f"Unsupported timeframe: {interval}")

    params = {
        "exchange": exchange,
        "symboltoken": symboltoken,
        "interval": angel_interval,
        "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
        "todate": to_date.strftime("%Y-%m-%d %H:%M")
    }

    for attempt in range(MAX_RETRIES):
        try:
            logging.info(f"Fetching {interval} historical data for {symboltoken} from {from_date} to {to_date} (Attempt {attempt + 1}/{MAX_RETRIES})")
            history_data = smartapi.getCandleData(params)

            if history_data and history_data.get("status") and history_data.get("data"):
                df = pd.DataFrame(history_data["data"], columns=["datetime", "open", "high", "low", "close", "volume"])
                df["datetime"] = pd.to_datetime(df["datetime"])
                df = df.set_index("datetime")
                df = df.astype({"open": float, "high": float, "low": float, "close": float, "volume": int})

                if interval == "1w":
                    df = df.resample("W").agg({
                        'open': 'first',
                        'high': 'max',
                        'low': 'min',
                        'close': 'last',
                        'volume': 'sum'
                    }).dropna()
                elif interval == "1mo":
                    df = df.resample("M").agg({
                        'open': 'first',
                        'high': 'max',
                        'low': 'min',
                        'close': 'last',
                        'volume': 'sum'
                    }).dropna()
                
                if df.empty:
                    logging.warning(f"No historical data received for {symboltoken} with interval {interval}.")
                    return pd.DataFrame()
                
                logging.info(f"Successfully fetched {len(df)} historical candles.")
                return df
            else:
                message = history_data.get("message", "Unknown error")
                logging.warning(f"Failed to fetch historical data: {message}")
                if "No Data Found for this Interval" in message:
                    return pd.DataFrame() # Return empty DF if no data found
                time.sleep(POLL_INTERVAL_SECONDS)
        except Exception as e:
            logging.error(f"Error fetching historical data: {e}")
            time.sleep(POLL_INTERVAL_SECONDS)
    
    logging.error("Failed to fetch historical data after multiple retries.")
    return pd.DataFrame()

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates EMA 200 for the given DataFrame."""
    if df.empty:
        return df
    df['EMA_200'] = ema_indicator(close=df['close'], window=200, fillna=False)
    return df

def generate_signal(df: pd.DataFrame) -> str:
    """Generates trading signals based on EMA 200 crossover."""
    if df.empty or len(df) < 200: # Need at least 200 bars for EMA 200
        logging.info("Not enough data for EMA 200 calculation or signal generation.")
        return "NONE"
    
    # Get the latest complete candle
    latest_candle = df.iloc[-1]

    if pd.isna(latest_candle['EMA_200']):
        logging.info("EMA_200 is NaN for the latest candle, cannot generate signal.")
        return "NONE"

    if latest_candle['close'] > latest_candle['EMA_200']:
        logging.info(f"BUY signal: Close ({latest_candle['close']:.2f}) > EMA_200 ({latest_candle['EMA_200']:.2f})")
        return "BUY"
    
    logging.info("No signal generated.")
    return "NONE"

def calculate_quantity(
    smartapi: SmartConnect,
    current_price: float,
    stop_loss_points: float,
    risk_percent: float,
    lotsize: int
) -> int:
    """Calculates the quantity to trade based on risk percentage and stop loss."""
    if stop_loss_points <= 0:
        logging.warning("Stop loss points must be greater than 0 for quantity calculation. Defaulting to 1 unit.")
        return lotsize # Trade minimum lot size if SL is invalid

    try:
        rms_limit_response = smartapi.rmsLimit()
        if rms_limit_response and rms_limit_response.get("status") and rms_limit_response.get("data"):
            available_cash = float(rms_limit_response["data"].get("availablecash", 0))
            logging.info(f"Available trading capital: {available_cash:.2f}")
        else:
            logging.warning("Could not fetch RMS limits. Using fallback capital of 1,00,000 for calculation.")
            available_cash = 100000.0 # Fallback capital
    except Exception as e:
        logging.error(f"Error fetching RMS limits: {e}. Using fallback capital of 1,00,000 for calculation.")
        available_cash = 100000.0 # Fallback capital

    if available_cash <= 0:
        logging.error("Insufficient available capital to place trades.")
        return 0

    risk_amount = (available_cash * risk_percent) / 100
    risk_per_share = stop_loss_points

    if risk_per_share <= 0:
        logging.warning("Calculated risk per share is zero or negative, cannot determine quantity safely. Defaulting to 1 lot.")
        return lotsize

    calculated_quantity = int(risk_amount / risk_per_share)
    
    # Ensure quantity is a multiple of lotsize and at least 1 lot
    if calculated_quantity < lotsize:
        quantity = lotsize
    else:
        quantity = (calculated_quantity // lotsize) * lotsize
    
    logging.info(f"Calculated quantity: {quantity} (Risk Amount: {risk_amount:.2f}, Risk per Share: {risk_per_share:.2f})")
    return quantity

def place_order(
    smartapi: SmartConnect,
    tradingsymbol: str,
    symboltoken: str,
    exchange: str,
    transactiontype: str, # "BUY" or "SELL"
    product_type: str, # "INTRADAY", "DELIVERY" etc.
    quantity: int,
    price: float = 0.0, # 0 for market order
    ordertype: str = "MARKET"
) -> str | None:
    """Places an order with Angel One SmartAPI."""
    if quantity <= 0:
        logging.warning("Attempted to place order with quantity 0. Skipping.")
        return None

    order_params = {
        "variety": "NORMAL",
        "tradingsymbol": tradingsymbol,
        "symboltoken": symboltoken,
        "transactiontype": transactiontype,
        "exchange": exchange,
        "ordertype": ordertype,
        "producttype": product_type,
        "duration": "DAY",
        "quantity": quantity,
        "price": str(price) # Price must be a string
    }

    for attempt in range(MAX_RETRIES):
        try:
            logging.info(f"Placing {transactiontype} order for {quantity} of {tradingsymbol} at {ordertype} (Attempt {attempt + 1}/{MAX_RETRIES})...")
            order_response = smartapi.placeOrder(order_params)

            if order_response and order_response.get("status"):
                order_id = order_response.get("data", {}).get("orderid")
                logging.info(f"Order placed successfully. Order ID: {order_id}")
                return order_id
            else:
                message = order_response.get("message", "Unknown error")
                logging.warning(f"Order placement failed: {message}")
                time.sleep(POLL_INTERVAL_SECONDS) # Wait before retrying
        except Exception as e:
            logging.error(f"Error placing order: {e}")
            time.sleep(POLL_INTERVAL_SECONDS)
    
    logging.error(f"Failed to place {transactiontype} order for {tradingsymbol} after multiple retries.")
    return None

def get_current_position(
    smartapi: SmartConnect,
    tradingsymbol: str
) -> dict | None:
    """Checks for an existing position for the given tradingsymbol."""
    for attempt in range(MAX_RETRIES):
        try:
            position_response = smartapi.position()
            if position_response and position_response.get("status") and position_response.get("data"):
                for pos in position_response["data"]:
                    if pos.get("tradingsymbol") == tradingsymbol and float(pos.get("netqty", 0)) != 0:
                        logging.info(f"Found existing position: {pos.get('tradingsymbol')}, Quantity: {pos.get('netqty')}")
                        return pos
                return None # No active position for this symbol
            else:
                message = position_response.get("message", "Unknown error")
                logging.warning(f"Failed to get positions: {message}")
                time.sleep(POLL_INTERVAL_SECONDS)
        except Exception as e:
            logging.error(f"Error getting positions: {e}")
            time.sleep(POLL_INTERVAL_SECONDS)
    logging.error("Failed to retrieve positions after multiple retries.")
    return None

def close_position(
    smartapi: SmartConnect,
    tradingsymbol: str,
    symboltoken: str,
    exchange: str,
    product_type: str,
    current_position_qty: int
) -> bool:
    """Closes an existing position."""
    if current_position_qty == 0:
        logging.info("No open position to close.")
        return True
    
    transactiontype = "SELL" if current_position_qty > 0 else "BUY"
    quantity_to_close = abs(current_position_qty)

    logging.info(f"Attempting to close position: {transactiontype} {quantity_to_close} of {tradingsymbol}.")
    order_id = place_order(
        smartapi,
        tradingsymbol,
        symboltoken,
        exchange,
        transactiontype,
        product_type,
        quantity_to_close,
        ordertype="MARKET"
    )
    if order_id:
        logging.info(f"Position close order placed with ID: {order_id}")
        return True
    else:
        logging.error("Failed to place order to close position.")
        return False

def monitor_position(
    smartapi: SmartConnect,
    feed_token: str,
    tradingsymbol: str,
    symboltoken: str,
    exchange: str,
    product_type: str,
    entry_price: float,
    position_quantity: int,
    stop_loss_price: float,
    take_profit_price: float = 0.0,
    trailing_stop_enabled: bool = False
) -> None:
    """Monitors an open position for stop loss, take profit, or trailing stop."""
    logging.info(f"Monitoring position for {tradingsymbol}. Entry: {entry_price:.2f}, SL: {stop_loss_price:.2f}, TP: {take_profit_price:.2f}")

    # SmartWebSocket for LTP data
    sws = None
    last_traded_price = entry_price # Initialize with entry price, will be updated by websocket
    trailing_stop_offset = entry_price - stop_loss_price if stop_loss_price > 0 else 0
    current_trailing_stop_price = stop_loss_price

    try:
        # Setup WebSocket for LTP
        sws = SmartWebSocket(feed_token, CLIENT_ID)
        sws.connect()

        def on_message(ws, message):
            nonlocal last_traded_price
            data = json.loads(message)
            if data.get("action") == "update" and data.get("task") == "ltp": # Changed action to 'update'
                ltp_data = data.get("payload", {}).get("ltp")
                if ltp_data is not None:
                    last_traded_price = float(ltp_data)
                    # logging.debug(f"Live LTP for {tradingsymbol}: {last_traded_price:.2f}")

        sws.on_message = on_message
        sws.subscribe("ltp", [{"exchangeType": 1, "exchange": exchange, "token": symboltoken}]) # exchangeType 1 for NSE
        logging.info(f"Subscribed to LTP for {tradingsymbol}.")

        # Wait for first LTP update to ensure last_traded_price is current
        wait_start = time.time()
        while last_traded_price == entry_price and (time.time() - wait_start < 10): # Wait up to 10 seconds
            logging.debug("Waiting for initial LTP update from WebSocket...")
            time.sleep(1)

        while True:
            time.sleep(POLL_INTERVAL_SECONDS) # Poll every N seconds

            if last_traded_price == entry_price and (time.time() - wait_start >= 10): # If after waiting, LTP hasn't updated, fetch once via REST
                logging.warning("WebSocket did not provide initial LTP. Attempting to fetch via REST API.")
                ltp_rest_data = smartapi.ltpData(EXCHANGE, tradingsymbol, symboltoken)
                if ltp_rest_data and ltp_rest_data.get("status") and ltp_rest_data.get("data"):
                    last_traded_price = float(ltp_rest_data["data"].get("ltp", 0))
                    logging.info(f"Fetched LTP via REST: {last_traded_price:.2f}")
                else:
                    logging.error("Failed to get LTP via REST. Cannot monitor position accurately.")
                    continue

            if last_traded_price == 0: 
                logging.warning("LTP is 0, skipping monitoring cycle.")
                continue

            # Adjust trailing stop loss
            if trailing_stop_enabled and trailing_stop_offset > 0: # Ensure trailing stop is meaningful
                if position_quantity > 0: # Long position
                    new_trailing_stop = last_traded_price - trailing_stop_offset
                    if new_trailing_stop > current_trailing_stop_price:
                        current_trailing_stop_price = new_trailing_stop
                        logging.info(f"Trailing SL updated to: {current_trailing_stop_price:.2f}")
                elif position_quantity < 0: # Short position
                    new_trailing_stop = last_traded_price + trailing_stop_offset
                    if new_trailing_stop < current_trailing_stop_price:
                        current_trailing_stop_price = new_trailing_stop
                        logging.info(f"Trailing SL updated to: {current_trailing_stop_price:.2f}")

            # Check for exit conditions
            exit_triggered = False
            trigger_reason = ""
            current_sl_level = current_trailing_stop_price if trailing_stop_enabled else stop_loss_price

            if position_quantity > 0: # Long position
                if current_sl_level > 0 and last_traded_price <= current_sl_level:
                    exit_triggered = True
                    trigger_reason = f"Stop Loss hit (LTP: {last_traded_price:.2f} <= SL: {current_sl_level:.2f})"
                elif take_profit_price > 0 and last_traded_price >= take_profit_price:
                    exit_triggered = True
                    trigger_reason = f"Take Profit hit (LTP: {last_traded_price:.2f} >= TP: {take_profit_price:.2f})"
            elif position_quantity < 0: # Short position
                if current_sl_level > 0 and last_traded_price >= current_sl_level:
                    exit_triggered = True
                    trigger_reason = f"Stop Loss hit (LTP: {last_traded_price:.2f} >= SL: {current_sl_level:.2f})"
                elif take_profit_price > 0 and last_traded_price <= take_profit_price:
                    exit_triggered = True
                    trigger_reason = f"Take Profit hit (LTP: {last_traded_price:.2f} <= TP: {take_profit_price:.2f})"

            if exit_triggered:
                logging.info(f"{tradingsymbol} - {trigger_reason}. Exiting position.")
                if close_position(smartapi, tradingsymbol, symboltoken, exchange, product_type, position_quantity):
                    logging.info("Position successfully exited.")
                    break # Exit monitoring loop
                else:
                    logging.error("Failed to exit position. Retrying monitor.")

    except KeyboardInterrupt:
        logging.info("Monitoring interrupted by user (Ctrl+C). Attempting graceful shutdown.")
    except Exception as e:
        logging.error(f"Error in position monitoring: {e}", exc_info=True)
    finally:
        if sws: 
            try:
                sws.close_connection() # Disconnect WebSocket
                logging.info("LTP WebSocket connection closed.")
            except Exception as e:
                logging.error(f"Error closing WebSocket connection: {e}")


def main():
    """Main function to run the trading strategy."""
    smartapi = None
    try:
        smartapi, feed_token = login()
        instrument_master = download_instruments()
        symboltoken, lotsize = resolve_symbol(instrument_master, SYMBOL, EXCHANGE)

        # For EMA_200, we need at least 200 candles + a few more for safety, e.g., 250 candles.
        # If timeframe is 15m, 250 * 15m = 3750 minutes = 62.5 hours.
        # Fetch data for about 3-4 days to ensure enough candles.
        historical_data_lookback_days = 4 # Adjust as needed for higher timeframes

        while True:
            current_time = datetime.datetime.now()
            from_date = current_time - datetime.timedelta(days=historical_data_lookback_days)
            to_date = current_time

            df = fetch_history(smartapi, symboltoken, EXCHANGE, TIMEFRAME, from_date, to_date)
            if df.empty:
                logging.warning(f"Could not fetch historical data for {SYMBOL}. Retrying in {POLL_INTERVAL_SECONDS} seconds.")
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            
            df = calculate_indicators(df)
            signal = generate_signal(df)

            current_position = get_current_position(smartapi, SYMBOL)
            has_long_position = current_position and float(current_position.get("netqty", 0)) > 0
            has_short_position = current_position and float(current_position.get("netqty", 0)) < 0
            position_quantity = int(current_position.get("netqty", 0)) if current_position else 0

            if signal == "BUY" and not has_long_position:
                if has_short_position:
                    logging.info("Detected existing short position, closing before opening long.")
                    if not close_position(smartapi, SYMBOL, symboltoken, EXCHANGE, PRODUCT_TYPE, position_quantity):
                        logging.error("Failed to close short position. Skipping long entry.")
                        time.sleep(POLL_INTERVAL_SECONDS)
                        continue
                    # Wait for position to actually close by re-checking
                    time.sleep(POLL_INTERVAL_SECONDS * 2) # Give a moment for order to process and position update
                    current_position = get_current_position(smartapi, SYMBOL)
                    if current_position and float(current_position.get("netqty", 0)) != 0:
                        logging.warning("Short position still detected after close attempt. Skipping long entry.")
                        time.sleep(POLL_INTERVAL_SECONDS)
                        continue
                
                # Get current market price for entry and SL calculation
                ltp_data = smartapi.ltpData(EXCHANGE, SYMBOL, symboltoken)
                if ltp_data and ltp_data.get("status") and ltp_data.get("data"):
                    current_ltp = float(ltp_data["data"].get("ltp", 0))
                else:
                    logging.warning("Could not fetch current LTP for entry price. Using latest close price from history as fallback.")
                    current_ltp = df['close'].iloc[-1]
                
                if current_ltp <= 0:
                    logging.error("Invalid current market price for entry. Skipping buy order.")
                    time.sleep(POLL_INTERVAL_SECONDS)
                    continue

                quantity = calculate_quantity(smartapi, current_ltp, STOP_LOSS_POINTS, RISK_PERCENT, lotsize)
                if quantity > 0:
                    order_id = place_order(smartapi, SYMBOL, symboltoken, EXCHANGE, "BUY", PRODUCT_TYPE, quantity, ordertype="MARKET")
                    if order_id:
                        entry_price = current_ltp # Assume market order fills near LTP
                        stop_loss_price = entry_price - STOP_LOSS_POINTS
                        take_profit_price = entry_price + TAKE_PROFIT_POINTS if TAKE_PROFIT_POINTS > 0 else 0
                        logging.info(f"Entered LONG position: Entry Price {entry_price:.2f}, SL {stop_loss_price:.2f}, TP {take_profit_price:.2f}")
                        monitor_position(smartapi, feed_token, SYMBOL, symboltoken, EXCHANGE, PRODUCT_TYPE, 
                                         entry_price, quantity, stop_loss_price, take_profit_price, TRAILING_STOP_ENABLED)
                    else:
                        logging.error("Failed to place BUY order.")
                else:
                    logging.warning("Calculated quantity is zero. Skipping BUY order.")
            elif has_long_position: 
                 logging.info(f"Already in a long position ({position_quantity} units). Monitoring loop should be active.")
                 # In this implementation, monitor_position is blocking, so if we reach here
                 # and a position exists, it implies the monitoring loop finished without exit
                 # or was not started. To prevent re-entering, we simply pass. 
                 # The main loop continues to check for new signals after current position is exited.
                 pass
            
            time.sleep(POLL_INTERVAL_SECONDS) # Wait before checking for next signal

    except KeyboardInterrupt:
        logging.info("Strategy interrupted by user (Ctrl+C). Terminating session.")
    except Exception as e:
        logging.critical(f"An unhandled error occurred: {e}", exc_info=True)
    finally:
        if smartapi:
            try:
                smartapi.terminateSession(CLIENT_ID)
                logging.info("SmartAPI session terminated gracefully.")
            except Exception as e:
                logging.error(f"Error terminating SmartAPI session: {e}")

if __name__ == "__main__":
    main()
