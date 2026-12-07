import pandas as pd
import pyotp
import datetime
import time
import logging
import requests
import json
import math
import sys
from smartapi import SmartConnect
from smartapi.webSocket import SmartWebSocket # Not directly used for simple strategy, but good to include if websockets might be needed for LTP in future
import ta.momentum as ta_momentum

# ============================================================
# ANGEL ONE SMARTAPI CREDENTIALS — FILL THESE IN BEFORE RUNNING
# ============================================================
API_KEY = ""
CLIENT_ID = ""
PASSWORD = ""
TOTP_SECRET = ""

# ============================================================
# STRATEGY CONFIGURATION
# ============================================================
STRATEGY_NAME = "RSI 30 Breakout Buy"
MARKET = "Stocks"
EXCHANGE = "NSE"
TRADING_SYMBOL = "RELIANCE"
TIMEFRAME = "1D"
PRODUCT_TYPE = "DELIVERY" # INTRADAY, DELIVERY, MARGIN, CARRYFORWARD
RISK_PERCENT = 1.0
# If STOP_LOSS_POINTS is 0, it will be dynamically calculated (e.g., 1% of entry price) based on RISK_PERCENT
STOP_LOSS_POINTS = 0 # In price points. e.g., 5.0 for 5 rupees below entry. 0 for dynamic.
TAKE_PROFIT_POINTS = 0 # In price points. e.g., 10.0 for 10 rupees above entry. 0 for no take profit.
TRAIL_SL = False

# ============================================================
# GLOBAL VARIABLES & CONSTANTS
# ============================================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

ANGEL_ONE_INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"

smartApi: SmartConnect = None
symbol_token: str = None
account_capital: float = 100000.0 # Fallback if rmsLimit cannot be fetched

POSITION_STATUS = {
    "symbol": None,
    "quantity": 0,
    "entry_price": 0.0,
    "side": None, # "BUY" or "SELL"
    "stop_loss_level": 0.0,
    "take_profit_level": 0.0,
    "last_traded_price": 0.0
}

# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def get_historical_interval(timeframe: str) -> str:
    """Maps user-friendly timeframe to Angel One SmartAPI interval."""
    interval_map = {
        "1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE",
        "10m": "TEN_MINUTE", "15m": "FIFTEEN_MINUTE", "30m": "THIRTY_MINUTE",
        "1h": "ONE_HOUR", "1D": "ONE_DAY"
    }
    return interval_map.get(timeframe, "ONE_DAY") # Default to ONE_DAY if not found

def validate_credentials() -> None:
    """Validates that all required credentials are set."""
    if not API_KEY:
        raise ValueError("API_KEY is not set. Please fill in your Angel One SmartAPI key.")
    if not CLIENT_ID:
        raise ValueError("CLIENT_ID is not set. Please fill in your your Angel One Client ID.")
    if not PASSWORD:
        raise ValueError("PASSWORD is not set. Please fill in your your Angel One trading PIN/password.")
    if not TOTP_SECRET:
        raise ValueError("TOTP_SECRET is not set. Please fill in your your Angel One TOTP secret.")

def login() -> SmartConnect:
    """Logs into Angel One SmartAPI and returns SmartConnect object."""
    global smartApi, account_capital
    validate_credentials()
    
    try:
        smartApi = SmartConnect(api_key=API_KEY)
        
        otp = pyotp.TOTP(TOTP_SECRET).now()
        logging.info(f"Generated TOTP: {otp}")

        data = smartApi.generateSession(CLIENT_ID, PASSWORD, otp)
        
        if data and data.get("status"):
            logging.info("Login successful.")
            # Fetch RMS limit for capital, if available
            try:
                rms_response = smartApi.rmsLimit()
                if rms_response and rms_response.get("status") and rms_response.get("data"):
                    account_capital = float(rms_response["data"].get("availablecash", account_capital))
                    logging.info(f"Fetched available capital: {account_capital:.2f}")
            except Exception as e:
                logging.warning(f"Could not fetch RMS limit: {e}. Using fallback capital: {account_capital:.2f}")

            return smartApi
        else:
            error_message = data.get("message", "Unknown error during login")
            logging.error(f"Login failed: {error_message}")
            raise Exception(f"Angel One login failed: {error_message}")
    except Exception as e:
        logging.error(f"An error occurred during login: {e}")
        raise

def download_instruments() -> pd.DataFrame:
    """Downloads and parses the Angel One instrument master JSON."""
    logging.info(f"Downloading instrument master from {ANGEL_ONE_INSTRUMENT_MASTER_URL}")
    try:
        response = requests.get(ANGEL_ONE_INSTRUMENT_MASTER_URL)
        response.raise_for_status() # Raise an exception for HTTP errors
        instruments = pd.read_json(io.StringIO(response.text))
        logging.info(f"Downloaded {len(instruments)} instruments.")
        return instruments
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to download instrument master: {e}")
        sys.exit(1)
    except Exception as e:
        logging.error(f"Failed to parse instrument master: {e}")
        sys.exit(1)

def resolve_symbol(instruments_df: pd.DataFrame, exchange: str, trading_symbol: str, instrument_type: str = "EQ") -> str:
    """Resolves trading symbol to symbol token for cash equities."""
    logging.info(f"Resolving symbol: {trading_symbol} on {exchange} for type {instrument_type}")
    
    filtered_df = instruments_df[
        (instruments_df['exchange'] == exchange) &
        (instruments_df['instrumenttype'].isin([instrument_type, "NOTAVAIL", "NIL"])) # 'NOTAVAIL'/'NIL' often for cash
    ]
    
    # For cash equities, 'name' or 'tradingsymbol' often matches.
    # Filter out derivatives (strike, optiontype, expiry should be null/empty for EQ).
    matching_instruments = filtered_df[
        ((filtered_df['name'].str.upper() == trading_symbol.upper()) | 
         (filtered_df['tradingsymbol'].str.upper() == trading_symbol.upper())) &
        (filtered_df['strike'].isna()) &
        (filtered_df['optiontype'].isna()) &
        (filtered_df['expiry'].isna())
    ]

    if len(matching_instruments) == 0:
        logging.error(f"No instrument found for {trading_symbol} on {exchange} matching equity criteria.")
        raise ValueError(f"No instrument found for {trading_symbol} on {exchange}.")
    elif len(matching_instruments) > 1:
        # Prioritize 'EQ' instrumenttype if multiple matches, then non-null token
        eq_instruments = matching_instruments[matching_instruments['instrumenttype'] == 'EQ']
        if len(eq_instruments) == 1:
            selected_instrument = eq_instruments.iloc[0]
        else:
            # If still multiple, try to find one with a valid token and prefer non-F&O looking symbols
            active_valid_tokens = matching_instruments[matching_instruments['token'].notna() & (matching_instruments['tradingsymbol'].str.contains('EQ', na=False) | ~matching_instruments['tradingsymbol'].str.contains('FUT|OPT', na=False))]
            if len(active_valid_tokens) == 1:
                selected_instrument = active_valid_tokens.iloc[0]
            else:
                logging.warning(f"Multiple instruments found for {trading_symbol} on {exchange}. Picking the first one. Matches: {matching_instruments[['name', 'tradingsymbol', 'instrumenttype', 'token']].to_dict('records')}")
                selected_instrument = matching_instruments.iloc[0]
    else:
        selected_instrument = matching_instruments.iloc[0]

    symbol_token_resolved = str(selected_instrument['token'])
    logging.info(f"Resolved {trading_symbol} to symboltoken: {symbol_token_resolved}")
    return symbol_token_resolved

def fetch_history(symbol_token: str, timeframe: str, num_candles: int = 200) -> pd.DataFrame:
    """Fetches historical candle data."""
    end_time = datetime.datetime.now()
    # Fetch enough days for indicators (RSI 14 needs at least 14 candles + buffer for warm-up)
    start_time = end_time - datetime.timedelta(days=num_candles * 1.5) # Factor 1.5 for buffer 
    
    logging.info(f"Fetching {timeframe} historical data for {symbol_token} from {start_time.strftime('%Y-%m-%d %H:%M')} to {end_time.strftime('%Y-%m-%d %H:%M')}")
    
    try:
        history_params = {
            "exchange": EXCHANGE,
            "symboltoken": symbol_token,
            "interval": get_historical_interval(timeframe),
            "fromdate": start_time.strftime('%Y-%m-%d %H:%M'),
            "todate": end_time.strftime('%Y-%m-%d %H:%M')
        }
        
        hist_data = smartApi.getCandleData(history_params)
        
        if hist_data and hist_data.get("status") and hist_data.get("data"):
            df = pd.DataFrame(hist_data["data"], columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            df = df.astype({'open': float, 'high': float, 'low': float, 'close': float, 'volume': float})
            df.sort_index(inplace=True) # Ensure chronological order
            logging.info(f"Fetched {len(df)} historical candles.")
            if len(df) < 14: # RSI default window is 14
                logging.warning(f"Not enough historical data ({len(df)} candles) for RSI calculation. Need at least 14 for default 14-period RSI.")
            return df
        else:
            error_message = hist_data.get("message", "Unknown error")
            logging.error(f"Failed to fetch historical data: {error_message}")
            return pd.DataFrame()
    except Exception as e:
        logging.error(f"An error occurred while fetching historical data: {e}")
        return pd.DataFrame()

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculates required indicators (RSI)."""
    if df.empty or len(df) < 14: # Ensure enough data for RSI 14
        logging.warning("Insufficient data to calculate RSI.")
        df['RSI'] = float('nan')
        return df
    
    df['RSI'] = ta_momentum.RSIIndicator(close=df['close'], window=14).rsi()
    logging.info("Calculated RSI.")
    return df

def generate_signal(df: pd.DataFrame) -> str:
    """Generates trade signal based on RSI > 30."""
    if df.empty or 'RSI' not in df.columns or df['RSI'].isnull().iloc[-1]:
        logging.warning("Insufficient data or RSI not calculated for signal generation.")
        return "HOLD"
    
    current_rsi = df['RSI'].iloc[-1]
    
    logging.info(f"Current RSI: {current_rsi:.2f}")

    if current_rsi > 30:
        logging.info("BUY signal generated: RSI > 30.")
        return "BUY"
    
    return "HOLD"

def calculate_quantity(entry_price: float) -> int:
    """Calculates order quantity based on risk percentage and dynamic stop loss."""
    if entry_price <= 0:
        logging.error("Entry price must be positive to calculate quantity.")
        return 0
    
    # Determine dynamic Stop Loss if not specified in points
    # If STOP_LOSS_POINTS is 0, use a default percentage of entry price (e.g., 1% of entry price)
    dynamic_sl_points = STOP_LOSS_POINTS if STOP_LOSS_POINTS > 0 else (entry_price * 0.01)
    
    if dynamic_sl_points <= 0:
        logging.error("Calculated stop loss points must be positive to determine risk per share.")
        return 0

    risk_per_share = dynamic_sl_points
    max_risk_amount = account_capital * (RISK_PERCENT / 100.0)
    
    if risk_per_share == 0:
        logging.error("Risk per share is zero, cannot calculate quantity.")
        return 0

    quantity = math.floor(max_risk_amount / risk_per_share)

    # Ensure quantity is at least 1 if capital allows and entry price is covered
    if quantity < 1 and max_risk_amount >= entry_price: 
        quantity = 1
    elif quantity < 1:
        logging.warning(f"Calculated quantity is {quantity}. Not enough capital to place a trade with current risk settings. Max risk: {max_risk_amount:.2f}, Risk per share: {risk_per_share:.2f}")
        return 0

    logging.info(f"Calculated quantity: {quantity} (Max risk: {max_risk_amount:.2f}, Risk/share: {risk_per_share:.2f})")
    return quantity

def place_order(transaction_type: str, quantity: int, price: float = 0.0, order_type: str = "MARKET") -> dict:
    """Places an order with Angel One SmartAPI."""
    if quantity <= 0:
        logging.warning(f"Cannot place {transaction_type} order with quantity {quantity}. Aborting order.")
        return {"status": False, "message": "Invalid quantity"}

    if not smartApi:
        logging.error("SmartAPI object not initialized. Cannot place order.")
        return {"status": False, "message": "SmartAPI not initialized"}

    if not symbol_token:
        logging.error("Symbol token not resolved. Cannot place order.")
        return {"status": False, "message": "Symbol token not resolved"}

    try:
        order_params = {
            "variety": "NORMAL",
            "tradingsymbol": TRADING_SYMBOL,
            "symboltoken": symbol_token,
            "transactiontype": transaction_type,
            "exchange": EXCHANGE,
            "ordertype": order_type,
            "producttype": PRODUCT_TYPE,
            "duration": "DAY",
            "quantity": quantity
        }
        if order_type == "LIMIT":
            order_params["price"] = price
        else:
            order_params["price"] = 0 # Market orders have price as 0

        logging.info(f"Placing {transaction_type} order: {order_params}")
        order_response = smartApi.placeOrder(order_params)

        if order_response and order_response.get("status"):
            order_id = order_response.get('data', {}).get('orderid')
            # For MARKET orders, the fill price is not immediately available in placeOrder response.
            # Fetch LTP to estimate the entry price.
            fill_price = price if order_type == "LIMIT" else (smartApi.ltpData(EXCHANGE, TRADING_SYMBOL, symbol_token).get('data', {}).get('ltp', 0.0) if smartApi else 0.0)
            logging.info(f"{transaction_type} order placed successfully. Order ID: {order_id}. Estimated Fill Price: {fill_price:.2f}")
            return {"status": True, "order_id": order_id, "price": fill_price}
        else:
            error_message = order_response.get("message", "Unknown order placement error")
            logging.error(f"Failed to place {transaction_type} order: {error_message}")
            return {"status": False, "message": error_message}
    except Exception as e:
        logging.error(f"An error occurred while placing order: {e}")
        return {"status": False, "message": str(e)}

def close_position(side: str, quantity: int) -> bool:
    """Closes an open position by placing a market order."""
    if quantity <= 0:
        logging.info("No open position to close or invalid quantity provided.")
        return True
    
    transaction_type = "SELL" if side == "BUY" else "BUY"
    logging.info(f"Attempting to close {side} position of {quantity} shares by placing {transaction_type} market order.")
    
    response = place_order(transaction_type, quantity, order_type="MARKET")
    if response["status"]:
        logging.info(f"Position of {quantity} {side} shares closed successfully.")
        # Reset position status
        POSITION_STATUS["symbol"] = None
        POSITION_STATUS["quantity"] = 0
        POSITION_STATUS["entry_price"] = 0.0
        POSITION_STATUS["side"] = None
        POSITION_STATUS["stop_loss_level"] = 0.0
        POSITION_STATUS["take_profit_level"] = 0.0
        POSITION_STATUS["last_traded_price"] = 0.0
        return True
    else:
        logging.error(f"Failed to close position: {response['message']}")
        return False

def monitor_position() -> None:
    """Monitors an open position for SL/TP/Trailing SL and exits if triggered."""
    global POSITION_STATUS
    
    if POSITION_STATUS["quantity"] == 0 or POSITION_STATUS["side"] is None:
        return # No position to monitor

    logging.info(f"Monitoring {POSITION_STATUS['side']} position of {POSITION_STATUS['quantity']} {TRADING_SYMBOL} at entry {POSITION_STATUS['entry_price']:.2f}")
    
    try:
        ltp_response = smartApi.ltpData(EXCHANGE, TRADING_SYMBOL, symbol_token)
        if not ltp_response or not ltp_response.get("status") or not ltp_response.get("data"):
            logging.warning(f"Could not fetch LTP for {TRADING_SYMBOL}. Retrying in a few seconds.")
            return
        
        current_ltp = float(ltp_response["data"].get("ltp", 0.0))
        if current_ltp == 0.0:
            logging.warning("Fetched LTP is 0, skipping monitoring cycle.")
            return
            
        POSITION_STATUS["last_traded_price"] = current_ltp
        logging.info(f"Current LTP: {current_ltp:.2f}")

        # Set dynamic Stop Loss Level if not already set or fixed
        if POSITION_STATUS["stop_loss_level"] == 0.0 and STOP_LOSS_POINTS == 0:
            # Calculate 1% of entry price as dynamic SL points
            dynamic_sl_points = POSITION_STATUS['entry_price'] * 0.01
            if POSITION_STATUS['side'] == 'BUY':
                POSITION_STATUS["stop_loss_level"] = POSITION_STATUS['entry_price'] - dynamic_sl_points
            # For a SELL position, SL would be above entry, but this strategy only does BUY.
            logging.info(f"Dynamic Stop Loss Level set: {POSITION_STATUS['stop_loss_level']:.2f}")
        elif POSITION_STATUS["stop_loss_level"] == 0.0 and STOP_LOSS_POINTS > 0: # Fixed SL points provided
            if POSITION_STATUS['side'] == 'BUY':
                POSITION_STATUS["stop_loss_level"] = POSITION_STATUS['entry_price'] - STOP_LOSS_POINTS
            logging.info(f"Fixed Stop Loss Level set: {POSITION_STATUS['stop_loss_level']:.2f}")

        # Set Take Profit Level if not already set and TAKE_PROFIT_POINTS is provided
        if TAKE_PROFIT_POINTS > 0 and POSITION_STATUS["take_profit_level"] == 0.0:
            if POSITION_STATUS['side'] == 'BUY':
                POSITION_STATUS["take_profit_level"] = POSITION_STATUS['entry_price'] + TAKE_PROFIT_POINTS
            logging.info(f"Take Profit Level set: {POSITION_STATUS['take_profit_level']:.2f}")

        # Check for Stop Loss trigger (only for BUY positions as per strategy)
        if POSITION_STATUS["side"] == "BUY":
            if POSITION_STATUS["stop_loss_level"] > 0.0 and current_ltp <= POSITION_STATUS["stop_loss_level"]:
                logging.warning(f"STOP LOSS HIT for BUY position! LTP {current_ltp:.2f} <= SL {POSITION_STATUS['stop_loss_level']:.2f}")
                close_position("BUY", POSITION_STATUS["quantity"])
                return
            # Check for Take Profit trigger
            if POSITION_STATUS["take_profit_level"] > 0.0 and current_ltp >= POSITION_STATUS["take_profit_level"]:
                logging.info(f"TAKE PROFIT HIT for BUY position! LTP {current_ltp:.2f} >= TP {POSITION_STATUS['take_profit_level']:.2f}")
                close_position("BUY", POSITION_STATUS["quantity"])
                return
            # Trailing Stop Loss (Placeholder for future implementation if TRAIL_SL is True)
            if TRAIL_SL:
                pass # Implement advanced trailing SL logic here based on position_status and price action

    except Exception as e:
        logging.error(f"Error during position monitoring: {e}")

def main():
    """Main function to run the trading strategy."""
    global smartApi, symbol_token
    
    try:
        smartApi = login()
        if not smartApi:
            sys.exit(1)

        instruments_df = download_instruments()
        symbol_token = resolve_symbol(instruments_df, EXCHANGE, TRADING_SYMBOL)
        if not symbol_token:
            sys.exit(1)

        while True:
            # Fetch and process data
            df = fetch_history(symbol_token, TIMEFRAME)
            if df.empty:
                logging.warning("No historical data fetched. Retrying in 5 minutes.")
                time.sleep(300)
                continue
            
            df = calculate_indicators(df)
            signal = generate_signal(df)
            current_ltp = df['close'].iloc[-1] # Use last close as current price for signal logic

            # Update current_angel_positions from Angel One API
            current_angel_positions = []
            try:
                positions_response = smartApi.position()
                if positions_response and positions_response.get('status') and positions_response.get('data'):
                    current_angel_positions = [pos for pos in positions_response['data'] if pos.get('symboltoken') == symbol_token]
            except Exception as e:
                logging.warning(f"Could not fetch current positions from Angel One: {e}. Assuming no open position for now.")
            
            net_position_quantity = sum(int(pos.get('netqty', 0)) for pos in current_angel_positions)

            # Sync global POSITION_STATUS with actual broker position
            if net_position_quantity > 0:
                # This strategy only opens BUY, so we assume a detected positive position is a BUY.
                POSITION_STATUS["symbol"] = TRADING_SYMBOL
                POSITION_STATUS["quantity"] = abs(net_position_quantity)
                POSITION_STATUS["side"] = "BUY"
                # Calculate average entry price from positions (if multiple trades, sum buy values / sum buy qty)
                buy_qty_sum = sum(int(pos.get('buyqty', 0)) for pos in current_angel_positions)
                if buy_qty_sum > 0:
                    avg_buy_price = sum(float(pos.get('buyavgprice', 0)) * int(pos.get('buyqty', 0)) for pos in current_angel_positions) / buy_qty_sum
                    POSITION_STATUS["entry_price"] = avg_buy_price
                else: # Fallback if buy_qty is zero but netqty is positive (e.g. from previous day carryforward, or API mismatch)
                     POSITION_STATUS["entry_price"] = current_ltp # Use current LTP as an estimate
                logging.info(f"Detected existing BUY position: {POSITION_STATUS['quantity']} shares at {POSITION_STATUS['entry_price']:.2f}")
            elif net_position_quantity < 0:
                # This strategy does not open SELL positions directly. If detected, it's an anomaly or previous trade.
                # For now, it will be treated as needing closure if a BUY signal comes.
                POSITION_STATUS["symbol"] = TRADING_SYMBOL
                POSITION_STATUS["quantity"] = abs(net_position_quantity)
                POSITION_STATUS["side"] = "SELL"
                logging.warning(f"Detected existing SELL position: {POSITION_STATUS['quantity']} shares. This strategy only trades BUY.")
            else:
                POSITION_STATUS["quantity"] = 0 # No active position for this symbol
                POSITION_STATUS["side"] = None

            if signal == "BUY" and POSITION_STATUS["quantity"] == 0: # Only buy if no position is open
                quantity_to_buy = calculate_quantity(current_ltp)
                if quantity_to_buy > 0:
                    order_response = place_order("BUY", quantity_to_buy, order_type="MARKET")
                    if order_response["status"]:
                        POSITION_STATUS["symbol"] = TRADING_SYMBOL
                        POSITION_STATUS["quantity"] = quantity_to_buy
                        POSITION_STATUS["entry_price"] = order_response.get("price", current_ltp) # Use actual fill price if available, else current_ltp
                        POSITION_STATUS["side"] = "BUY"
                        # Stop loss/Take profit levels will be set in monitor_position dynamically on first check
                        logging.info(f"New BUY position opened: {quantity_to_buy} shares at {POSITION_STATUS['entry_price']:.2f}")
                else:
                    logging.warning("Cannot place buy order: Calculated quantity is zero or less.")
            elif POSITION_STATUS["quantity"] > 0 and POSITION_STATUS["side"] == "SELL":
                # If currently in an unexpected SELL position, close it.
                logging.info("Detected an unexpected SELL position. Closing it as strategy only supports BUY.")
                close_position("SELL", POSITION_STATUS["quantity"])
            # else if signal == "HOLD" and no position, do nothing
            # else if signal == "BUY" but position already open, do nothing (no duplicate entries)

            # Monitor any open position (for SL/TP/Trailing SL)
            if POSITION_STATUS["quantity"] > 0:
                monitor_position()
            
            # Determine sleep interval based on market hours and timeframe
            current_time = datetime.datetime.now().time()
            market_open = datetime.time(9, 15) # Example for NSE
            market_close = datetime.time(15, 30) # Example for NSE

            if market_open <= current_time <= market_close:
                # During market hours, for 1D timeframe, checking every 5-10 minutes is reasonable for monitoring positions.
                # New signals are usually end-of-day, but LTP is needed for SL/TP.
                logging.info("Sleeping for 300 seconds (during market hours for position monitoring).")
                time.sleep(300) # Poll every 5 minutes
            else:
                # Outside market hours, check less frequently. For 1D, once per hour is fine until market reopens.
                logging.info("Outside market hours. Sleeping for 3600 seconds before next check.")
                time.sleep(3600) # Check every hour

    except KeyboardInterrupt:
        logging.info("Strategy stopped by user (KeyboardInterrupt).")
    except Exception as e:
        logging.critical(f"An unhandled error occurred: {e}", exc_info=True)
    finally:
        if smartApi:
            try:
                smartApi.terminateSession(CLIENT_ID)
                logging.info("Angel One session terminated.")
            except Exception as e:
                logging.error(f"Error terminating session: {e}")
        logging.info("Strategy execution finished.")

if __name__ == "__main__":
    main()
