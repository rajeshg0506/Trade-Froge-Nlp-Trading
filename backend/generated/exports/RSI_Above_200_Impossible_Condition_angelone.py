import pyotp
import datetime
import time
import json
import requests
import logging
import pandas as pd
import numpy as np
import ta.momentum
from smartapi import SmartConnect
from smartapi.smartExceptions import SmartAPIException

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
INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
ANGELONE_API_URL = "https://apiconnect.angelbroking.com"
POLLING_INTERVAL_SECONDS = 5 # How often to check for signals and monitor positions
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 10
ACCOUNT_CAPITAL_FALLBACK = 100000.0 # Fallback capital if RMS limit API fails
DEFAULT_STOP_LOSS_PERCENT_FOR_QUANTITY = 0.01 # 1% of LTP for notional SL when strategy SL is 0

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# ============================================================
# ANGEL ONE SMARTAPI HELPER FUNCTIONS
# ============================================================

def login() -> SmartConnect:
    """Logs into Angel One SmartAPI and returns a SmartConnect instance."""
    if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
        missing_creds = [name for name, value in {"API_KEY": API_KEY, "CLIENT_ID": CLIENT_ID, "PASSWORD": PASSWORD, "TOTP_SECRET": TOTP_SECRET}.items() if not value]
        raise ValueError(f"Missing Angel One credentials: {', '.join(missing_creds)}. Please fill them in.")

    try:
        smartapi = SmartConnect(api_key=API_KEY)
        otp = pyotp.TOTP(TOTP_SECRET).now()
        
        logging.info(f"Attempting to login for client ID: {CLIENT_ID}")
        data = smartapi.generateSession(CLIENT_ID, PASSWORD, otp)

        if data and data.get('status'):
            logging.info("Login successful.")
            refreshToken = data['data']['refreshToken']
            # Fetch feed token - important for live data if needed later
            feedToken = smartapi.getfeedToken()
            logging.info(f"Feed Token: {feedToken}")
            return smartapi
        else:
            error_message = data.get('message', 'Unknown error during login.')
            logging.error(f"Login failed: {error_message}")
            raise SmartAPIException(f"Login failed: {error_message}")

    except SmartAPIException as e:
        logging.error(f"SmartAPI exception during login: {e}")
        raise
    except Exception as e:
        logging.error(f"An unexpected error occurred during login: {e}")
        raise

def download_instruments() -> pd.DataFrame:
    """Downloads the latest instrument master file."""
    logging.info("Downloading instrument master...")
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(INSTRUMENT_MASTER_URL, timeout=30)
            response.raise_for_status()
            instruments = pd.DataFrame(response.json())
            logging.info(f"Instrument master downloaded successfully. Total instruments: {len(instruments)}")
            return instruments
        except requests.exceptions.RequestException as e:
            logging.warning(f"Attempt {attempt + 1} failed to download instrument master: {e}")
            time.sleep(RETRY_DELAY_SECONDS)
    raise SmartAPIException("Failed to download instrument master after multiple retries.")

def resolve_symbol(instruments_df: pd.DataFrame, exchange: str, tradingsymbol: str, instrument_type: str, 
                   expiry: str = None, strike_price: float = None, option_type: str = None) -> dict:
    """Resolves a trading symbol to its Angel One instrument details (symboltoken)."""
    query = (instruments_df['exchange'] == exchange) & \
            (instruments_df['tradingsymbol'] == tradingsymbol) & \
            (instruments_df['instrumenttype'] == instrument_type)
    
    if expiry:
        query &= (instruments_df['expiry'] == expiry)
    if strike_price:
        query &= (instruments_df['strike'] == str(strike_price))
    if option_type:
        query &= (instruments_df['exch_seg'].str.contains(option_type))

    matched_instruments = instruments_df[query]

    if matched_instruments.empty:
        raise ValueError(f"Symbol not found: {tradingsymbol} on {exchange} with type {instrument_type}")
    if len(matched_instruments) > 1:
        # For highly specific F&O contracts, more precise filtering might be needed.
        # For equity, multiple matches often indicate different series, prefer EQ.
        if instrument_type == 'EQ' and 'series' in matched_instruments.columns:
            matched_instruments = matched_instruments[matched_instruments['series'] == 'EQ']
            if len(matched_instruments) == 1:
                return matched_instruments.iloc[0].to_dict()
        
        logging.warning(f"Multiple instruments found for {tradingsymbol}. Attempting to pick best match (EQ series if available).")
        # Fallback: pick the first one, or add more logic to pick the most relevant one
        return matched_instruments.iloc[0].to_dict()

    return matched_instruments.iloc[0].to_dict()

def get_historical_interval(timeframe: str) -> str:
    """Maps strategy timeframe to SmartAPI historical interval."""
    mapping = {
        "1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE",
        "10m": "TEN_MINUTE", "15m": "FIFTEEN_MINUTE", "30m": "THIRTY_MINUTE",
        "1h": "ONE_HOUR", "1D": "ONE_DAY"
    }
    return mapping.get(timeframe, "ONE_DAY") # Default to ONE_DAY if not found

def fetch_history(smartapi: SmartConnect, instrument: dict, timeframe: str, num_candles: int = 200) -> pd.DataFrame:
    """Fetches historical candle data."""
    end_time = datetime.datetime.now()
    start_time = end_time - datetime.timedelta(days=num_candles * 2) # Fetch enough days to cover candles, potentially more to resample if needed
    
    interval = get_historical_interval(timeframe)

    if interval not in ["ONE_DAY", "ONE_MINUTE", "THREE_MINUTE", "FIVE_MINUTE", "TEN_MINUTE", "FIFTEEN_MINUTE", "THIRTY_MINUTE", "ONE_HOUR"]:
        raise ValueError(f"Unsupported SmartAPI interval: {interval}")

    history_params = {
        "exchange": instrument['exchange'],
        "symboltoken": instrument['symboltoken'],
        "interval": interval,
        "fromdate": start_time.strftime('%Y-%m-%d %H:%M'),
        "todate": end_time.strftime('%Y-%m-%d %H:%M')
    }

    logging.info(f"Fetching {interval} historical data for {instrument['tradingsymbol']} from {history_params['fromdate']} to {history_params['todate']}...")
    for attempt in range(MAX_RETRIES):
        try:
            historic_data = smartapi.getCandleData(history_params)
            if historic_data and historic_data.get('status') and historic_data.get('data'):
                df = pd.DataFrame(historic_data['data'], columns=['date', 'open', 'high', 'low', 'close', 'volume'])
                df['date'] = pd.to_datetime(df['date'])
                df.set_index('date', inplace=True)
                df = df.iloc[-num_candles:] # Take only the required number of candles
                logging.info(f"Successfully fetched {len(df)} candles.")
                return df
            else:
                error_message = historic_data.get('message', 'No data or unknown error.')
                logging.warning(f"Attempt {attempt + 1} failed to fetch history: {error_message}")
                time.sleep(RETRY_DELAY_SECONDS)
        except SmartAPIException as e:
            logging.warning(f"Attempt {attempt + 1} failed to fetch history (SmartAPI Exception): {e}")
            time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1} failed to fetch history (Unexpected Error): {e}")
            time.sleep(RETRY_DELAY_SECONDS)

    raise SmartAPIException(f"Failed to fetch historical data for {instrument['tradingsymbol']} after multiple retries.")

def get_account_capital(smartapi: SmartConnect) -> float:
    """Fetches available margin from RMS limits or uses a fallback."""
    try:
        rms_data = smartapi.rmsLimit()
        if rms_data and rms_data.get('status'):
            # For DELIVERY product type, availablecash is a reasonable proxy for capital
            available_cash = float(rms_data['data'].get('availablecash', 0))
            logging.info(f"Fetched available account capital: {available_cash:.2f}")
            return available_cash
        else:
            logging.warning(f"Failed to fetch RMS limits: {rms_data.get('message', 'Unknown error')}. Using fallback capital: {ACCOUNT_CAPITAL_FALLBACK}")
            return ACCOUNT_CAPITAL_FALLBACK
    except Exception as e:
        logging.warning(f"Error fetching RMS limits: {e}. Using fallback capital: {ACCOUNT_CAPITAL_FALLBACK}")
        return ACCOUNT_CAPITAL_FALLBACK

# ============================================================
# INDICATOR CALCULATIONS
# ============================================================

def calculate_indicators(df: pd.DataFrame, strategy_rules: list) -> pd.DataFrame:
    """Calculates indicators required by the strategy."""
    for rule in strategy_rules:
        indicator = rule['indicator']

        if indicator == "RSI":
            period = rule.get('period', 14) # Default RSI period is 14
            df[f'RSI_{period}'] = ta.momentum.RSIIndicator(df['close'], window=period).rsi()
        # Add other indicator calculations here as needed by strategy rules

    return df

# ============================================================
# SIGNAL GENERATION
# ============================================================

def evaluate_condition(df: pd.DataFrame, rule: dict) -> bool:
    """Evaluates a single strategy condition based on the latest candle."""
    last_row = df.iloc[-1]

    indicator_value = None
    compare_value = None

    if rule['indicator'] == 'RSI':
        period = rule.get('period', 14)
        indicator_value = last_row[f'RSI_{period}']

    # Handle direct value comparisons
    if 'value' in rule:
        compare_value = rule['value']
    elif 'left' in rule and rule['left'] == 'CLOSE': # For price action rules like CLOSE > EMA
        indicator_value = last_row['close']
    
    # For cross-over conditions, check previous candle as well
    if rule['operator'] in ['CROSS_ABOVE', 'CROSS_BELOW', 'BULLISH_CROSS', 'BEARISH_CROSS']:
        if len(df) < 2:
            return False # Need at least two candles for a crossover
        prev_row = df.iloc[-2]
        
        if rule['indicator'] == 'RSI' and 'value' in rule: # RSI cross value
            curr_val = last_row[f'RSI_{rule.get('period', 14)}']
            prev_val = prev_row[f'RSI_{rule.get('period', 14)}']
            value = rule['value']
            if rule['operator'] == 'CROSS_ABOVE':
                return prev_val <= value and curr_val > value
            elif rule['operator'] == 'CROSS_BELOW':
                return prev_val >= value and curr_val < value
        # Add other crossover logic here (e.g., EMA crossovers)
        # For this specific strategy, only direct RSI comparison is needed for now

    # Standard operator evaluation
    if indicator_value is not None and compare_value is not None:
        if rule['operator'] == '>':
            return indicator_value > compare_value
        elif rule['operator'] == '<':
            return indicator_value < compare_value
        elif rule['operator'] == '>=':
            return indicator_value >= compare_value
        elif rule['operator'] == '<=':
            return indicator_value <= compare_value
        elif rule['operator'] == '==':
            return indicator_value == compare_value
    
    return False

def generate_signal(df: pd.DataFrame, entry_rules: list) -> bool:
    """Generates buy/sell signals based on strategy rules."""
    if df.empty or len(df) < 2: # Need at least 2 candles for indicators (e.g., RSI prev close) or crossovers
        return False

    # For simplicity, combine all rules with AND logic if not explicitly specified 'OR'
    # This implementation assumes all rules in the list must be true (AND logic)
    # Extend this logic if 'OR' or complex nesting is required
    
    all_conditions_met = True
    if not entry_rules:
        return False # No entry rules defined

    for i, rule in enumerate(entry_rules):
        if i > 0 and rule.get('logical', 'AND').upper() == 'OR':
            # This simple implementation doesn't support 'OR' between rules yet.
            # For 'OR' logic, you'd need to store results and combine them after checking all rules.
            logging.warning("Complex 'OR' logic between rules is not fully supported in this simple signal generator.")

        condition_met = evaluate_condition(df, rule)
        if not condition_met:
            all_conditions_met = False
            break

    return all_conditions_met

# ============================================================
# POSITION MANAGEMENT AND ORDER EXECUTION
# ============================================================

def calculate_quantity(smartapi: SmartConnect, instrument: dict, strategy_risk: dict) -> int:
    """Calculates the trade quantity based on risk parameters and available capital."""
    position_size_type = strategy_risk.get('position_size', 'Auto')
    risk_percent = strategy_risk.get('risk_percent', 0)
    stop_loss_strategy = strategy_risk.get('stop_loss', 0) # Stop loss in rupees from strategy JSON

    if position_size_type == 'Fixed':
        # If fixed quantity is specified in strategy_risk, use it directly.
        # This strategy does not specify a 'Fixed' quantity, so this path won't be taken.
        logging.warning("Fixed quantity not specified. Defaulting to auto calculation.")

    # Auto quantity calculation based on risk_percent
    account_capital = get_account_capital(smartapi)
    if account_capital <= 0:
        logging.error("Account capital is zero or negative. Cannot determine quantity.")
        return 0

    # Fetch current LTP for quantity calculation if SL is 0
    ltp_data = smartapi.ltpData(
        exchange=instrument['exchange'],
        tradingsymbol=instrument['tradingsymbol'],
        symboltoken=instrument['symboltoken']
    )
    current_ltp = float(ltp_data['data']['ltp']) if ltp_data and ltp_data.get('status') else None

    if not current_ltp:
        logging.error("Failed to get LTP for quantity calculation. Cannot determine quantity.")
        return 0

    # Determine stop loss in rupees per share for quantity calculation
    stop_loss_rupees_per_share = stop_loss_strategy
    if stop_loss_rupees_per_share == 0:
        # If no explicit stop loss is provided, use a default percentage of LTP for quantity calculation
        stop_loss_rupees_per_share = current_ltp * DEFAULT_STOP_LOSS_PERCENT_FOR_QUANTITY
        logging.warning(f"Strategy has stop_loss=0. Using a notional stop loss of {stop_loss_rupees_per_share:.2f} Rs "
                        f"({DEFAULT_STOP_LOSS_PERCENT_FOR_QUANTITY*100}% of LTP) for quantity calculation based on risk percent.")
        if stop_loss_rupees_per_share == 0: # Avoid division by zero
            logging.error("Calculated stop_loss_rupees_per_share is zero. Cannot determine quantity.")
            return 0

    risk_amount_per_trade = account_capital * (risk_percent / 100)
    quantity = int(risk_amount_per_trade / stop_loss_rupees_per_share)
    
    # For F&O instruments, adjust to lot size
    if instrument['instrumenttype'] in ["OPT", "FUT"]:
        lot_size = int(instrument.get('lotsize', 1))
        if lot_size > 0:
            quantity = (quantity // lot_size) * lot_size
            if quantity == 0: # Ensure at least one lot if calculated quantity is zero
                quantity = lot_size
    
    if quantity == 0:
        logging.warning("Calculated quantity is 0. Defaulting to 1 share (or 1 lot if F&O).")
        quantity = 1 # Default to 1 if calculated is 0 and not F&O
        if instrument['instrumenttype'] in ["OPT", "FUT"] and 'lotsize' in instrument and int(instrument['lotsize']) > 0:
            quantity = int(instrument['lotsize'])

    logging.info(f"Calculated quantity for trade: {quantity}")
    return quantity

def place_order(smartapi: SmartConnect, instrument: dict, transaction_type: str, quantity: int, product_type: str) -> dict:
    """Places an order using SmartAPI."""
    order_params = {
        "variety": "NORMAL",
        "tradingsymbol": instrument['tradingsymbol'],
        "symboltoken": instrument['symboltoken'],
        "transactiontype": transaction_type, # "BUY" or "SELL"
        "exchange": instrument['exchange'],
        "ordertype": "MARKET",
        "producttype": product_type, # E.g., "INTRADAY", "DELIVERY", "MARGIN", "CARRYFORWARD"
        "duration": "DAY",
        "price": 0, # For MARKET orders, price is 0
        "quantity": quantity
    }

    logging.info(f"Placing {transaction_type} order for {quantity} shares of {instrument['tradingsymbol']} ({product_type})...")
    for attempt in range(MAX_RETRIES):
        try:
            order_response = smartapi.placeOrder(order_params)
            if order_response and order_response.get('status'):
                order_id = order_response['data']['orderid']
                logging.info(f"Order placed successfully. Order ID: {order_id}")
                return {"status": "success", "order_id": order_id, "quantity": quantity, "transaction_type": transaction_type}
            else:
                error_message = order_response.get('message', 'Unknown order placement error.')
                logging.warning(f"Attempt {attempt + 1} failed to place order: {error_message}")
                time.sleep(RETRY_DELAY_SECONDS)
        except SmartAPIException as e:
            logging.warning(f"Attempt {attempt + 1} failed to place order (SmartAPI Exception): {e}")
            time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1} failed to place order (Unexpected Error): {e}")
            time.sleep(RETRY_DELAY_SECONDS)

    logging.error(f"Failed to place {transaction_type} order for {instrument['tradingsymbol']} after multiple retries.")
    return {"status": "failed"}

def get_open_positions(smartapi: SmartConnect) -> list:
    """Fetches and returns all currently open positions."""
    try:
        positions_data = smartapi.position()
        if positions_data and positions_data.get('status') and positions_data.get('data'):
            open_positions = []
            for pos in positions_data['data']:
                # Consider only net outstanding positions (buy_quantity != sell_quantity)
                if int(pos.get('netQty', 0)) != 0:
                    open_positions.append(pos)
            return open_positions
        elif positions_data and not positions_data.get('status'):
            logging.info(f"No open positions found or error fetching: {positions_data.get('message')}")
            return []
        else:
            logging.warning("No data returned from position() API.")
            return []
    except SmartAPIException as e:
        logging.error(f"SmartAPI exception fetching positions: {e}")
        return []
    except Exception as e:
        logging.error(f"An unexpected error occurred fetching positions: {e}")
        return []

def is_position_open(open_positions: list, symboltoken: str, product_type: str, transaction_type: str = None) -> bool:
    """Checks if a position for a specific symbol and product type is open."""
    for pos in open_positions:
        if pos.get('symboltoken') == symboltoken and pos.get('producttype') == product_type:
            net_qty = int(pos.get('netQty', 0))
            if net_qty != 0:
                if transaction_type == "BUY" and net_qty > 0:
                    return True
                elif transaction_type == "SELL" and net_qty < 0:
                    return True
                elif transaction_type is None:
                    return True # Any open position for this symbol/product
    return False

def close_position(smartapi: SmartConnect, instrument: dict, position_details: dict) -> dict:
    """Closes an open position."""
    net_qty = int(position_details.get('netQty', 0))
    if net_qty == 0:
        logging.info(f"No open position to close for {instrument['tradingsymbol']}. Net quantity is 0.")
        return {"status": "success", "message": "No position to close"}

    transaction_type = "SELL" if net_qty > 0 else "BUY" # Opposite of current position
    quantity_to_close = abs(net_qty)
    product_type = position_details.get('producttype') # Use the product type of the open position

    logging.info(f"Attempting to close position: {transaction_type} {quantity_to_close} of {instrument['tradingsymbol']} ({product_type})...")
    return place_order(smartapi, instrument, transaction_type, quantity_to_close, product_type)

def monitor_position(smartapi: SmartConnect, instrument: dict, current_position: dict, strategy_risk: dict):
    """Monitors an open position for stop loss, take profit, or trailing stop."""
    # This strategy does not define SL/TP/TS. So this monitoring loop will primarily ensure position is open.
    # For a robust strategy, this would contain the core SL/TP/TS logic.
    logging.info(f"Monitoring position for {instrument['tradingsymbol']}. (No SL/TP/TS defined in strategy, holding indefinitely).")
    
    entry_price = float(current_position.get('avgNetPrice', 0)) # Average entry price
    position_qty = int(current_position.get('netQty', 0))
    transaction_type = "BUY" if position_qty > 0 else "SELL"
    
    while True:
        try:
            # Fetch LTP (Last Traded Price)
            ltp_data = smartapi.ltpData(
                exchange=instrument['exchange'],
                tradingsymbol=instrument['tradingsymbol'],
                symboltoken=instrument['symboltoken']
            )
            if ltp_data and ltp_data.get('status') and ltp_data.get('data'):
                current_ltp = float(ltp_data['data']['ltp'])
                # logging.debug(f"Current LTP for {instrument['tradingsymbol']}: {current_ltp}")

                # No SL/TP/TS rules are defined in the strategy JSON, so we just log and wait.
                # If SL/TP/TS were defined, their logic would go here, leading to `close_position` calls.
                
                # Re-check if position is still open (e.g., if manually closed via terminal)
                open_positions = get_open_positions(smartapi)
                if not is_position_open(open_positions, instrument['symboltoken'], current_position['producttype'], transaction_type):
                    logging.info(f"Position for {instrument['tradingsymbol']} is no longer open. Exiting monitor.")
                    break

            else:
                logging.warning(f"Failed to get LTP for {instrument['tradingsymbol']}: {ltp_data.get('message', 'Unknown error')}")
            
            time.sleep(POLLING_INTERVAL_SECONDS)

        except KeyboardInterrupt:
            logging.info("KeyboardInterrupt detected. Exiting position monitor.")
            break
        except SmartAPIException as e:
            logging.error(f"SmartAPI exception during position monitoring: {e}. Retrying after delay.")
            time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.error(f"An unexpected error occurred during position monitoring: {e}. Retrying after delay.")
            time.sleep(RETRY_DELAY_SECONDS)

# ============================================================
# MAIN STRATEGY EXECUTION
# ============================================================

def main():
    strategy = {"name": "RSI Above 200 (Impossible Condition)", "description": "Buy when Relative Strength Index (RSI) is above 200. Note: RSI values typically range from 0 to 100. An RSI above 100 is an impossible condition, thus this strategy will never generate an entry signal.", "market": "Stocks", "exchange": "NSE", "symbol": "RELIANCE", "timeframe": "1D", "product_type": "DELIVERY", "entry": {"buy": [{"indicator": "RSI", "operator": ">", "value": 200}]}, "exit": {"buy": [], "sell": []}, "risk": {"risk_percent": 1, "stop_loss": 0, "take_profit": 0, "trailing_stop": false, "position_size": "Auto"}}

    smartapi = None
    try:
        smartapi = login()
        instruments_df = download_instruments()

        target_instrument = resolve_symbol(
            instruments_df,
            exchange=strategy['exchange'],
            tradingsymbol=strategy['symbol'],
            instrument_type="EQ" # Assuming Equity for Stocks
        )
        logging.info(f"Resolved instrument: {target_instrument['tradingsymbol']} ({target_instrument['symboltoken']})")

        # Main trading loop
        while True:
            open_positions = get_open_positions(smartapi)
            is_long_position_open = is_position_open(open_positions, target_instrument['symboltoken'], strategy['product_type'], "BUY")
            
            if is_long_position_open:
                logging.info(f"Long position already open for {strategy['symbol']}. Monitoring...")
                # Find the specific position details
                current_position_details = next((pos for pos in open_positions if pos.get('symboltoken') == target_instrument['symboltoken'] and pos.get('producttype') == strategy['product_type'] and int(pos.get('netQty',0)) > 0), None)
                if current_position_details:
                    monitor_position(smartapi, target_instrument, current_position_details, strategy['risk'])
                else:
                    logging.warning(f"Could not find details for open long position for {strategy['symbol']}. Skipping monitoring.")

            else:
                logging.info(f"Checking for entry signal for {strategy['symbol']}...")
                try:
                    df = fetch_history(smartapi, target_instrument, strategy['timeframe'], num_candles=200) # Fetch enough for RSI
                    if df.empty:
                        logging.warning(f"Not enough historical data for {strategy['symbol']}. Waiting...")
                        time.sleep(POLLING_INTERVAL_SECONDS)
                        continue

                    df = calculate_indicators(df, strategy['entry']['buy'])
                    buy_signal = generate_signal(df, strategy['entry']['buy'])

                    if buy_signal:
                        logging.info(f"BUY signal detected for {strategy['symbol']}!")
                        quantity = calculate_quantity(smartapi, target_instrument, strategy['risk'])
                        if quantity > 0:
                            order_result = place_order(smartapi, target_instrument, "BUY", quantity, strategy['product_type'])
                            if order_result['status'] == 'success':
                                logging.info(f"Successfully placed BUY order for {quantity} of {strategy['symbol']}. Starting position monitoring.")
                                # Refetch positions to get the newly opened position details
                                open_positions_after_order = get_open_positions(smartapi)
                                new_position_details = next((pos for pos in open_positions_after_order if pos.get('symboltoken') == target_instrument['symboltoken'] and pos.get('producttype') == strategy['product_type'] and int(pos.get('netQty',0)) > 0), None)
                                if new_position_details:
                                    monitor_position(smartapi, target_instrument, new_position_details, strategy['risk'])
                                else:
                                    logging.error("Could not find newly opened position details for monitoring.")
                            else:
                                logging.error(f"Failed to place BUY order for {strategy['symbol']}.")
                        else:
                            logging.warning("Calculated quantity is zero. Not placing order.")
                    else:
                        logging.info(f"No BUY signal for {strategy['symbol']}. Waiting...")

                except Exception as e:
                    logging.error(f"Error during signal generation or order placement: {e}")

            time.sleep(POLLING_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logging.info("Strategy stopped by user (KeyboardInterrupt).")
    except SmartAPIException as e:
        logging.critical(f"A critical SmartAPI error occurred: {e}. Exiting.")
    except ValueError as e:
        logging.critical(f"Configuration error: {e}. Exiting.")
    except Exception as e:
        logging.critical(f"An unhandled error occurred: {e}. Exiting.")
    finally:
        if smartapi:
            try:
                logging.info("Terminating SmartAPI session.")
                smartapi.terminateSession(CLIENT_ID)
            except Exception as e:
                logging.error(f"Error terminating session: {e}")

if __name__ == "__main__":
    main()
