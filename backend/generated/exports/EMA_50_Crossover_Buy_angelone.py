import pyotp
import logging
import sys
import time
import requests
import pandas as pd
import numpy as np
import ta.trend
from datetime import datetime, timedelta
from smartapi import SmartConnect
from smartapi.token_manager import GenerateToken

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
INSTRUMENT_MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_V2/files/OpenAPIScripMaster.json"
POLL_INTERVAL_SECONDS = 5 # How often to check for signals and update positions
MAX_RETRIES = 3 # Max retries for API calls
RETRY_DELAY_SECONDS = 5 # Delay between retries
ACCOUNT_CAPITAL_FALLBACK = 100000 # Fallback capital if rmsLimit API fails, in INR

# ============================================================
# LOGGING SETUP
# ============================================================
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[logging.StreamHandler(sys.stdout)])

# ============================================================
# GLOBAL VARIABLES (will be populated after login/resolution)
# ============================================================
angel_smart_api: SmartConnect | None = None
instrument_df: pd.DataFrame | None = None
trading_symbol_token: str = ""
trading_symbol_lot_size: int = 1 # Default for equity, updated for F&O
current_position = {
    "symbol": "",
    "symboltoken": "",
    "exchange": "",
    "producttype": "",
    "transactiontype": "", # "BUY" or "SELL"
    "quantity": 0,
    "entry_price": 0.0,
    "stop_loss_price": 0.0,
    "take_profit_price": 0.0,
    "trailing_stop_points": 0.0, # in price points, for dynamic adjustment
    "last_high_price": 0.0 # for trailing stop (or last_low_price for short)
}

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def get_smartapi_timeframe(timeframe: str) -> str:
    """Maps common timeframe strings to Angel One SmartAPI interval strings."""
    timeframe_map = {
        "1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE",
        "10m": "TEN_MINUTE", "15m": "FIFTEEN_MINUTE", "30m": "THIRTY_MINUTE",
        "1h": "ONE_HOUR", "1d": "ONE_DAY"
    }
    return timeframe_map.get(timeframe, "ONE_DAY") # Default to ONE_DAY if not found

def login() -> SmartConnect:
    """Logs into Angel One SmartAPI and returns the SmartConnect object."""
    global angel_smart_api

    if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
        missing = [name for name, val in {"API_KEY": API_KEY, "CLIENT_ID": CLIENT_ID, "PASSWORD": PASSWORD, "TOTP_SECRET": TOTP_SECRET}.items() if not val]
        raise ValueError(f"Missing Angel One SmartAPI credentials: {', '.join(missing)}. Please fill in the credentials block.")

    logging.info("Attempting to log in to Angel One SmartAPI...")
    try:
        totp = pyotp.TOTP(TOTP_SECRET).now()
        logging.info(f"Generated TOTP: {totp}")

        angel_smart_api = SmartConnect(api_key=API_KEY)
        data = angel_smart_api.generateSession(CLIENT_ID, PASSWORD, totp)

        if data and data.get("status"):
            logging.info("Login successful.")
            feed_token = angel_smart_api.getfeedToken()
            logging.info(f"Feed Token obtained: {feed_token[:5]}...")
            return angel_smart_api
        else:
            raise Exception(f"Login failed: {data.get('message', 'Unknown error')}")
    except Exception as e:
        logging.error(f"Error during login: {e}")
        raise

def download_instruments() -> pd.DataFrame:
    """Downloads and caches the Angel One instrument master."""
    global instrument_df
    logging.info(f"Downloading instrument master from {INSTRUMENT_MASTER_URL}...")
    for attempt in range(MAX_RETRIES):
        try:
            response = requests.get(INSTRUMENT_MASTER_URL)
            response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
            instrument_data = response.json()
            instrument_df = pd.DataFrame(instrument_data)
            logging.info(f"Instrument master downloaded successfully. Total instruments: {len(instrument_df)}")
            return instrument_df
        except requests.exceptions.RequestException as e:
            logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Failed to download instrument master: {e}")
            time.sleep(RETRY_DELAY_SECONDS)
    raise Exception(f"Failed to download instrument master after {MAX_RETRIES} attempts.")

def resolve_symbol(
    df: pd.DataFrame,
    exchange: str,
    tradingsymbol: str,
    instrument_type: str = "EQ",
    expiry: str = "",
    strike: float = 0.0,
    option_type: str = ""
) -> tuple[str, int]:
    """Resolves a trading symbol to its Angel One symboltoken and lot size."""
    if df is None:
        raise ValueError("Instrument DataFrame not loaded. Call download_instruments() first.")

    # Filter by exchange and tradingsymbol
    filtered_df = df[(df['exchange'] == exchange) & (df['tradingsymbol'] == tradingsymbol)]

    # Further filter by instrument_type
    filtered_df = filtered_df[filtered_df['instrumenttype'] == instrument_type]

    # For F&O, apply additional filters
    if instrument_type in ["FUT", "OPT"]:
        filtered_df = filtered_df[
            (filtered_df['expiry'] == expiry) &
            (filtered_df['strike'] == str(strike)) &
            (filtered_df['instrumenttype'].str.contains(option_type if option_type else "", na=False))
        ]

    if filtered_df.empty:
        raise ValueError(f"No instrument found for {tradingsymbol} on {exchange} with type {instrument_type}.")
    elif len(filtered_df) > 1:
        logging.warning(f"Multiple instruments found for {tradingsymbol} on {exchange}. Picking the first one. Matches:\n{filtered_df[['tradingsymbol', 'symboltoken', 'instrumenttype', 'expiry', 'strike', 'lotsize']]}")
        resolved_instrument = filtered_df.iloc[0]
    else:
        resolved_instrument = filtered_df.iloc[0]

    symbol_token = str(resolved_instrument['symboltoken'])
    lot_size = int(resolved_instrument['lotsize']) if 'lotsize' in resolved_instrument and pd.notna(resolved_instrument['lotsize']) else 1
    logging.info(f"Resolved {tradingsymbol} to SymbolToken: {symbol_token}, Lot Size: {lot_size}")
    return symbol_token, lot_size

def fetch_history(
    smart_api: SmartConnect,
    symbol_token: str,
    exchange: str,
    timeframe: str,
    num_candles: int = 100
) -> pd.DataFrame:
    """Fetches historical candle data."""
    end_time = datetime.now()
    # Request enough candles for indicator lookback plus some buffer
    # For 5m, 100 candles might need ~8-9 hours, so fetch a few days to be safe
    start_time = end_time - timedelta(days=5) 
    
    interval = get_smartapi_timeframe(timeframe)

    if interval == "ONE_DAY" and timeframe in ["1w", "1mo"]:
        logging.info(f"Fetching daily candles to resample for {timeframe}...")
        history_df = _fetch_daily_and_resample(smart_api, symbol_token, exchange, start_time, end_time, timeframe)
    else:
        logging.info(f"Fetching {interval} candles for {symbol_token} from {start_time.strftime('%Y-%m-%d %H:%M:%S')} to {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        data_request = {
            "exchange": exchange,
            "symboltoken": symbol_token,
            "interval": interval,
            "fromdate": start_time.strftime('%Y-%m-%d %H:%M'),
            "todate": end_time.strftime('%Y-%m-%d %H:%M')
        }
        for attempt in range(MAX_RETRIES):
            try:
                response = smart_api.getCandleData(data_request)
                if response and response.get('status'):
                    candles = response.get('data', [])
                    if not candles:
                        logging.warning(f"No candle data received for {symbol_token} - {interval}.")
                        return pd.DataFrame()

                    df = pd.DataFrame(candles, columns=['datetime', 'open', 'high', 'low', 'close', 'volume'])
                    df['datetime'] = pd.to_datetime(df['datetime'])
                    df.set_index('datetime', inplace=True)
                    df.sort_index(inplace=True)
                    logging.info(f"Successfully fetched {len(df)} {interval} candles for {symbol_token}.")
                    return df
                else:
                    message = response.get('message', 'Unknown error')
                    logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Failed to get candle data for {symbol_token}: {message}")
                    time.sleep(RETRY_DELAY_SECONDS)
            except Exception as e:
                logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Error fetching candle data for {symbol_token}: {e}")
                time.sleep(RETRY_DELAY_SECONDS)
    logging.error(f"Failed to fetch candle data for {symbol_token} after {MAX_RETRIES} attempts.")
    return pd.DataFrame()

def _fetch_daily_and_resample(
    smart_api: SmartConnect,
    symbol_token: str,
    exchange: str,
    start_time: datetime,
    end_time: datetime,
    target_timeframe: str
) -> pd.DataFrame:
    """Fetches daily candles and resamples them to weekly/monthly."""
    daily_df = fetch_history(smart_api, symbol_token, exchange, "1d", num_candles=365*2) # Get enough daily data

    if daily_df.empty:
        return pd.DataFrame()

    resample_freq = {'1w': 'W', '1mo': 'M'}.get(target_timeframe)
    if not resample_freq:
        logging.error(f"Unsupported resampling timeframe: {target_timeframe}")
        return pd.DataFrame()

    logging.info(f"Resampling daily data to {target_timeframe}...")
    ohlcv_dict = {
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum'
    }
    resampled_df = daily_df.resample(resample_freq).apply(ohlcv_dict).dropna()
    logging.info(f"Resampled to {len(resampled_df)} {target_timeframe} candles.")
    return resampled_df

def calculate_indicators(df: pd.DataFrame, strategy_rules: dict) -> pd.DataFrame:
    """Calculates indicators required by the strategy."""
    if df.empty:
        return df

    # Ensure 'close' column is numeric
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    df['open'] = pd.to_numeric(df['open'], errors='coerce')
    df['high'] = pd.to_numeric(df['high'], errors='coerce')
    df['low'] = pd.to_numeric(df['low'], errors='coerce')

    # Identify unique indicators and periods required from entry rules
    required_indicators = set()
    for rule in strategy_rules["entry"]["buy"] + strategy_rules["entry"]["sell"]:
        if rule.get("indicator") == "EMA":
            required_indicators.add(("EMA", rule.get("period")))
        if rule.get("compare_indicator") == "EMA":
            required_indicators.add(("EMA", rule.get("compare_period")))

    for ind_type, period in required_indicators:
        if ind_type == "EMA":
            # Ensure enough data for EMA calculation
            if len(df) >= period:
                df[f'EMA_{period}'] = ta.trend.ema_indicator(df['close'], window=period, fillna=False)
                logging.debug(f"Calculated EMA_{period}")
            else:
                logging.warning(f"Not enough data ({len(df)} candles) to calculate EMA_{period}. Skipping.")
                df[f'EMA_{period}'] = np.nan # Fill with NaN if not enough data

    return df

def generate_signal(df: pd.DataFrame, entry_rules: list) -> str:
    """Generates a trading signal based on the latest candle and strategy rules."""
    if df.empty or len(df) < 2 or df['close'].isnull().any(): # Need at least 2 candles and valid close prices
        logging.warning("Not enough valid data to generate signal.")
        return "HOLD"

    latest_candle = df.iloc[-1]

    signal = "HOLD"
    
    # Check BUY entry rules
    if entry_rules:
        buy_conditions_met = True
        for i, rule in enumerate(entry_rules):
            condition_met = False
            
            if rule["indicator"] == "EMA":
                indicator_val = latest_candle['close']
                compare_val = latest_candle.get(f'EMA_{rule["period"]}')
                
                if pd.isna(indicator_val) or pd.isna(compare_val):
                    logging.debug(f"Skipping EMA rule due to NaN values: {rule}")
                    condition_met = False
                elif rule["operator"] == ">":
                    condition_met = (indicator_val > compare_val)

            if i == 0 or rule.get("logical") == "AND":
                buy_conditions_met = buy_conditions_met and condition_met
            elif rule.get("logical") == "OR":
                buy_conditions_met = buy_conditions_met or condition_met
            
            if not buy_conditions_met and rule.get("logical") == "AND": # Early exit for AND conditions if one fails
                break
        
        if buy_conditions_met:
            signal = "BUY"
            logging.info(f"BUY signal generated. Latest close: {latest_candle['close']:.2f}, EMA_50: {latest_candle.get('EMA_50', np.nan):.2f}")

    return signal

def get_account_capital(smart_api: SmartConnect) -> float:
    """Fetches available account capital."""
    for attempt in range(MAX_RETRIES):
        try:
            rms = smart_api.rmsLimit()
            if rms and rms.get('status') and rms.get('data'):
                available_cash = float(rms['data']['availablecash'])
                logging.info(f"Available account capital: {available_cash:.2f}")
                return available_cash
            else:
                message = rms.get('message', 'Unknown error')
                logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Failed to get RMS limit: {message}. Using fallback capital.")
                time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Error fetching RMS limit: {e}. Using fallback capital.")
            time.sleep(RETRY_DELAY_SECONDS)
    logging.error(f"Failed to get account capital after {MAX_RETRIES} attempts. Using fallback: {ACCOUNT_CAPITAL_FALLBACK}")
    return ACCOUNT_CAPITAL_FALLBACK

def calculate_quantity(
    account_capital: float,
    current_price: float,
    risk_percent: float,
    stop_loss_points: float, # Absolute points (e.g., 5.0 for 5 rupees) per share
    lot_size: int = 1
) -> int:
    """Calculates the quantity to trade based on risk percentage."""
    if stop_loss_points <= 0 or current_price <= 0:
        logging.error(f"Invalid stop loss points ({stop_loss_points:.2f}) or current price ({current_price:.2f}). Cannot calculate quantity.")
        return lot_size # Default to 1 lot if calculation is impossible

    risk_amount_per_trade = account_capital * (risk_percent / 100)
    
    calculated_quantity = int(risk_amount_per_trade / stop_loss_points)
    
    # Ensure quantity is a multiple of lot size and at least one lot
    if lot_size > 1:
        calculated_quantity = (calculated_quantity // lot_size) * lot_size
    
    if calculated_quantity == 0:
        calculated_quantity = lot_size # Always trade at least one lot/share

    logging.info(f"Account Capital: {account_capital:.2f}, Current Price: {current_price:.2f}, Risk %: {risk_percent}")
    logging.info(f"Risk Amount: {risk_amount_per_trade:.2f}, SL Points: {stop_loss_points:.2f}")
    logging.info(f"Calculated Quantity: {calculated_quantity}")
    return calculated_quantity

def place_order(
    smart_api: SmartConnect,
    tradingsymbol: str,
    symboltoken: str,
    exchange: str,
    transactiontype: str, # "BUY" or "SELL"
    producttype: str,     # "INTRADAY", "DELIVERY", etc.
    quantity: int,
    ordertype: str = "MARKET", # "MARKET" or "LIMIT"
    price: float = 0.0,    # Required for LIMIT orders
    variety: str = "NORMAL" # "NORMAL", "STOPLOSS", "AMO"
) -> str | None:
    """Places an order through Angel One SmartAPI."""
    order_params = {
        "variety": variety,
        "tradingsymbol": tradingsymbol,
        "symboltoken": symboltoken,
        "transactiontype": transactiontype,
        "exchange": exchange,
        "ordertype": ordertype,
        "producttype": producttype,
        "duration": "DAY", # DAY or IOC
        "quantity": quantity,
        "price": price if ordertype == "LIMIT" else 0.0
    }
    logging.info(f"Placing {transactiontype} order for {quantity} of {tradingsymbol} ({producttype}) at {ordertype} price.")

    for attempt in range(MAX_RETRIES):
        try:
            response = smart_api.placeOrder(order_params)
            if response and response.get('status'):
                order_id = response['data']['orderid']
                logging.info(f"Order placed successfully. Order ID: {order_id}. Response: {response}")
                return order_id
            else:
                message = response.get('message', 'Unknown error')
                logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Order placement failed: {message}. Response: {response}")
                time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Error placing order: {e}")
            time.sleep(RETRY_DELAY_SECONDS)
    logging.error(f"Failed to place order after {MAX_RETRIES} attempts.")
    return None

def close_position(
    smart_api: SmartConnect,
    pos_symbol: str,
    pos_symboltoken: str,
    pos_exchange: str,
    pos_producttype: str,
    pos_transactiontype: str, # "BUY" or "SELL" of the open position
    pos_quantity: int
) -> bool:
    """Closes an open position."""
    if pos_quantity <= 0:
        logging.info(f"No quantity to close for position in {pos_symbol}.")
        return True

    exit_transaction_type = "SELL" if pos_transactiontype == "BUY" else "BUY"
    logging.info(f"Attempting to close {pos_transactiontype} position ({pos_quantity} units) in {pos_symbol} with a {exit_transaction_type} order.")

    order_id = place_order(
        smart_api=smart_api,
        tradingsymbol=pos_symbol,
        symboltoken=pos_symboltoken,
        exchange=pos_exchange,
        transactiontype=exit_transaction_type,
        producttype=pos_producttype,
        quantity=pos_quantity,
        ordertype="MARKET"
    )
    if order_id:
        logging.info(f"Position in {pos_symbol} closed successfully with Order ID: {order_id}.")
        return True
    else:
        logging.error(f"Failed to close position in {pos_symbol}.")
        return False

def get_current_ltp(smart_api: SmartConnect, exchange: str, symbol_token: str) -> float | None:
    """Fetches the Last Traded Price (LTP) for a given symbol."""
    for attempt in range(MAX_RETRIES):
        try:
            # Mode 1 provides LTP
            response = smart_api.ltpData("NSE", symbol_token, exchange, "1") # Exchange here is the instrument segment
            if response and response.get('status') and response.get('data'):
                ltp = float(response['data']['ltp'])
                return ltp
            else:
                message = response.get('message', 'Unknown error')
                logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Failed to get LTP for {symbol_token}: {message}")
                time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Error fetching LTP for {symbol_token}: {e}")
            time.sleep(RETRY_DELAY_SECONDS)
    logging.error(f"Failed to get LTP for {symbol_token} after {MAX_RETRIES} attempts.")
    return None

def get_open_positions(smart_api: SmartConnect, tradingsymbol: str, symbol_token: str) -> dict | None:
    """
    Fetches currently open positions from the broker and returns details
    for the target symbol if an active position exists.
    """
    logging.info(f"Checking for existing positions for {tradingsymbol} ({symbol_token})...")
    for attempt in range(MAX_RETRIES):
        try:
            positions_response = smart_api.position()
            if positions_response and positions_response.get('status') and positions_response.get('data'):
                net_positions = positions_response['data'].get('net', [])
                for pos in net_positions:
                    if pos['symboltoken'] == symbol_token and float(pos['netqty']) != 0:
                        qty = abs(int(float(pos['netqty'])))
                        txn_type = "BUY" if float(pos['netqty']) > 0 else "SELL"
                        entry_avg_price = float(pos['buyavgval']) if txn_type == "BUY" else float(pos['sellavgval'])
                        
                        logging.info(f"Detected existing {txn_type} position for {tradingsymbol}: Qty {qty}, Avg Price: {entry_avg_price:.2f}")
                        
                        # Recalculate SL/TP based on default strategy rules if position found from external source
                        # For this strategy, a 0.5% SL and 1% TP relative to entry.
                        DEFAULT_SL_PERCENT_OF_LTP = 0.005 # 0.5%
                        DEFAULT_TP_PERCENT_OF_LTP = 0.01  # 1.0%

                        sl_points = entry_avg_price * DEFAULT_SL_PERCENT_OF_LTP
                        tp_points = entry_avg_price * DEFAULT_TP_PERCENT_OF_LTP
                        
                        sl_price = entry_avg_price - sl_points if txn_type == "BUY" else entry_avg_price + sl_points
                        tp_price = entry_avg_price + tp_points if txn_type == "BUY" else entry_avg_price - tp_points

                        return {
                            "symbol": pos['tradingsymbol'],
                            "symboltoken": pos['symboltoken'],
                            "exchange": pos['exchange'],
                            "producttype": pos['producttype'],
                            "transactiontype": txn_type,
                            "quantity": qty,
                            "entry_price": entry_avg_price,
                            "stop_loss_price": sl_price,
                            "take_profit_price": tp_price,
                            "trailing_stop_points": 0.0, # Not enabled by default in strategy
                            "last_high_price": entry_avg_price # Initial value for potential trailing stop
                        }
                logging.info(f"No active position found for {tradingsymbol} ({symbol_token}).")
                return None # No open position for this symbol
            else:
                message = positions_response.get('message', 'Unknown error')
                logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Failed to get positions: {message}")
                time.sleep(RETRY_DELAY_SECONDS)
        except Exception as e:
            logging.warning(f"Attempt {attempt + 1}/{MAX_RETRIES}: Error fetching positions: {e}", exc_info=True)
            time.sleep(RETRY_DELAY_SECONDS)
    logging.error(f"Failed to fetch positions after {MAX_RETRIES} attempts.")
    return None

def monitor_position(
    smart_api: SmartConnect,
    risk_params: dict
):
    """Monitors the globally held open position for stop loss, take profit, or trailing stop."""
    global current_position

    # Extract details from the global current_position
    tradingsymbol = current_position["symbol"]
    symboltoken = current_position["symboltoken"]
    exchange = current_position["exchange"]
    producttype = current_position["producttype"]
    transactiontype = current_position["transactiontype"]
    quantity = current_position["quantity"]
    entry_price = current_position["entry_price"]
    stop_loss_price = current_position["stop_loss_price"]
    take_profit_price = current_position["take_profit_price"]
    
    # Trailing stop specific
    trailing_stop_enabled = risk_params.get("trailing_stop", False)
    trailing_stop_points = risk_params.get("trailing_stop_points", 0.0) # Assume this is defined if trailing_stop is true

    # For trailing stop, we need to track the highest (for BUY) or lowest (for SELL) price reached since entry.
    current_extreme_price = entry_price # Initialize with entry price

    logging.info(f"Monitoring {transactiontype} position in {tradingsymbol} (Qty: {quantity}) @ {entry_price:.2f}.")
    logging.info(f"Current SL: {stop_loss_price:.2f}, Current TP: {take_profit_price:.2f}. Trailing Stop: {trailing_stop_enabled}, Points: {trailing_stop_points:.2f}")

    while current_position["quantity"] > 0: # Loop as long as the global position is considered open
        try:
            ltp = get_current_ltp(smart_api, exchange, symboltoken)
            if ltp is None:
                logging.warning(f"Could not fetch LTP for {tradingsymbol}, continuing monitor loop.")
                time.sleep(POLL_INTERVAL_SECONDS)
                continue
            
            logging.info(f"Monitoring {tradingsymbol} | Current LTP: {ltp:.2f} | Current SL: {stop_loss_price:.2f} | Current TP: {take_profit_price:.2f}")

            # Update current extreme price for trailing stop
            if trailing_stop_enabled:
                if transactiontype == "BUY":
                    if ltp > current_extreme_price:
                        current_extreme_price = ltp
                        # New SL is max of current SL and (new high - trailing points)
                        stop_loss_price = max(stop_loss_price, current_extreme_price - trailing_stop_points)
                        logging.info(f"Trailing SL updated for BUY: new high {current_extreme_price:.2f}, new SL {stop_loss_price:.2f}")
                elif transactiontype == "SELL":
                    if ltp < current_extreme_price:
                        current_extreme_price = ltp
                        # New SL is min of current SL and (new low + trailing points)
                        stop_loss_price = min(stop_loss_price, current_extreme_price + trailing_stop_points)
                        logging.info(f"Trailing SL updated for SELL: new low {current_extreme_price:.2f}, new SL {stop_loss_price:.2f}")

            # Check for Stop Loss
            if transactiontype == "BUY" and ltp <= stop_loss_price and stop_loss_price > 0:
                logging.warning(f"STOP LOSS HIT for {tradingsymbol}! LTP ({ltp:.2f}) <= SL ({stop_loss_price:.2f}). Exiting position.")
                if close_position(smart_api, tradingsymbol, symboltoken, exchange, producttype, transactiontype, quantity):
                    current_position["quantity"] = 0 # Mark position as closed globally
                    break
            elif transactiontype == "SELL" and ltp >= stop_loss_price and stop_loss_price > 0:
                logging.warning(f"STOP LOSS HIT for {tradingsymbol}! LTP ({ltp:.2f}) >= SL ({stop_loss_price:.2f}). Exiting position.")
                if close_position(smart_api, tradingsymbol, symboltoken, exchange, producttype, transactiontype, quantity):
                    current_position["quantity"] = 0 # Mark position as closed globally
                    break

            # Check for Take Profit
            if transactiontype == "BUY" and ltp >= take_profit_price and take_profit_price > 0:
                logging.info(f"TAKE PROFIT HIT for {tradingsymbol}! LTP ({ltp:.2f}) >= TP ({take_profit_price:.2f}). Exiting position.")
                if close_position(smart_api, tradingsymbol, symboltoken, exchange, producttype, transactiontype, quantity):
                    current_position["quantity"] = 0 # Mark position as closed globally
                    break
            elif transactiontype == "SELL" and ltp <= take_profit_price and take_profit_price > 0:
                logging.info(f"TAKE PROFIT HIT for {tradingsymbol}! LTP ({ltp:.2f}) <= TP ({take_profit_price:.2f}). Exiting position.")
                if close_position(smart_api, tradingsymbol, symboltoken, exchange, producttype, transactiontype, quantity):
                    current_position["quantity"] = 0 # Mark position as closed globally
                    break

        except KeyboardInterrupt:
            logging.info("Monitoring interrupted by user. Attempting graceful shutdown...")
            break
        except Exception as e:
            logging.error(f"Error during position monitoring for {tradingsymbol}: {e}", exc_info=True)
        
        time.sleep(POLL_INTERVAL_SECONDS)
    
    if current_position["quantity"] == 0:
        logging.info(f"Position in {tradingsymbol} successfully closed or already flat. Resetting global position state.")
        # Reset current_position state to indicate no open position
        current_position = {
            "symbol": "", "symboltoken": "", "exchange": "", "producttype": "",
            "transactiontype": "", "quantity": 0, "entry_price": 0.0,
            "stop_loss_price": 0.0, "take_profit_price": 0.0, "trailing_stop_points": 0.0,
            "last_high_price": 0.0
        }

def main(strategy_config: dict):
    """Main function to run the trading strategy."""
    global angel_smart_api, instrument_df, trading_symbol_token, trading_symbol_lot_size, current_position

    strategy = strategy_config["strategy"]
    symbol = strategy["symbol"]
    exchange = strategy["exchange"]
    timeframe = strategy["timeframe"]
    product_type = strategy["product_type"]
    entry_buy_rules = strategy["entry"]["buy"]
    risk_params = strategy["risk"]
    risk_percent = risk_params["risk_percent"]
    
    # Default SL/TP points relative to entry if not explicitly provided in strategy.
    DEFAULT_SL_PERCENT_OF_LTP = 0.005 # 0.5% of LTP for stop loss
    DEFAULT_TP_PERCENT_OF_LTP = 0.01  # 1.0% of LTP for take profit

    try:
        angel_smart_api = login()
        instrument_df = download_instruments()
        
        # Resolve symbol token and lot size
        trading_symbol_token, trading_symbol_lot_size = resolve_symbol(
            instrument_df,
            exchange=exchange,
            tradingsymbol=symbol,
            instrument_type="EQ" # For stocks, this is generally 'EQ'
        )

        # Initial check for any existing open positions for this symbol
        detected_position = get_open_positions(angel_smart_api, symbol, trading_symbol_token)
        if detected_position:
            current_position.update(detected_position) # Populate global state if position found
            logging.info(f"Resuming trade monitoring for detected position: {current_position['quantity']} {current_position['transactiontype']} {symbol} @ {current_position['entry_price']:.2f}")

        logging.info(f"Starting strategy loop for {symbol} on {exchange} ({timeframe})...")

        while True:
            # Check if there's an open position to monitor
            if current_position["quantity"] > 0 and current_position["symboltoken"] == trading_symbol_token:
                # monitor_position will loop until the position is closed or interrupted
                monitor_position(angel_smart_api, risk_params)
                
                if current_position["quantity"] > 0: # If position is still open after monitoring (e.g., manual interrupt)
                    logging.info(f"Position for {symbol} is still open after monitoring. Waiting for next cycle.")
                time.sleep(POLL_INTERVAL_SECONDS) # Wait before re-checking next cycle
                continue # Skip signal generation if a position was just managed/is still active

            # If no position is open for the target symbol, look for entry signals
            df = fetch_history(angel_smart_api, trading_symbol_token, exchange, timeframe)
            # Ensure enough data for indicators + lookback for the largest period
            # For EMA_50, we need at least 50 candles + a few for buffer
            required_candles = max([rule.get("period", 0) for rule in entry_buy_rules] + [1]) + 5 
            if df.empty or len(df) < required_candles: 
                logging.warning(f"Insufficient historical data ({len(df)} candles) to calculate indicators or generate signal (need at least {required_candles}). Retrying...")
                time.sleep(POLL_INTERVAL_SECONDS * 2)
                continue
            
            df = calculate_indicators(df, strategy)
            signal = generate_signal(df, entry_buy_rules)
            
            latest_ltp = get_current_ltp(angel_smart_api, exchange, trading_symbol_token)
            if latest_ltp is None:
                logging.warning("Could not get latest LTP. Skipping signal processing this cycle.")
                time.sleep(POLL_INTERVAL_SECONDS)
                continue

            if signal == "BUY" and current_position["quantity"] == 0:
                logging.info(f"BUY signal detected for {symbol} at LTP: {latest_ltp:.2f}")

                # Calculate dynamic stop loss and take profit for the new trade
                effective_stop_loss_points = latest_ltp * DEFAULT_SL_PERCENT_OF_LTP
                initial_sl_price = latest_ltp - effective_stop_loss_points
                initial_tp_price = latest_ltp + (latest_ltp * DEFAULT_TP_PERCENT_OF_LTP)

                account_capital = get_account_capital(angel_smart_api)
                quantity = calculate_quantity(
                    account_capital=account_capital,
                    current_price=latest_ltp,
                    risk_percent=risk_percent,
                    stop_loss_points=effective_stop_loss_points,
                    lot_size=trading_symbol_lot_size
                )

                if quantity > 0:
                    order_id = place_order(
                        smart_api=angel_smart_api,
                        tradingsymbol=symbol,
                        symboltoken=trading_symbol_token,
                        exchange=exchange,
                        transactiontype="BUY",
                        producttype=product_type,
                        quantity=quantity,
                        ordertype="MARKET"
                    )

                    if order_id:
                        # Update global current_position state with details of the new trade
                        current_position["symbol"] = symbol
                        current_position["symboltoken"] = trading_symbol_token
                        current_position["exchange"] = exchange
                        current_position["producttype"] = product_type
                        current_position["transactiontype"] = "BUY"
                        current_position["quantity"] = quantity
                        current_position["entry_price"] = latest_ltp
                        current_position["stop_loss_price"] = initial_sl_price
                        current_position["take_profit_price"] = initial_tp_price
                        current_position["trailing_stop_points"] = risk_params.get("trailing_stop_points", 0.0)
                        current_position["last_high_price"] = latest_ltp # Initialize for trailing stop
                        logging.info(f"Position opened: {quantity} BUY {symbol} @ {latest_ltp:.2f}. SL: {initial_sl_price:.2f}, TP: {initial_tp_price:.2f}")
                        
                        # Immediately start monitoring the newly opened position
                        # monitor_position will loop until closed, then main loop continues
                        monitor_position(angel_smart_api, risk_params) 
                    else:
                        logging.error(f"Failed to place BUY order for {symbol}.")
                else:
                    logging.warning(f"Calculated quantity is zero for {symbol}. Not placing order.")

            elif signal == "HOLD":
                logging.debug(f"No BUY signal generated for {symbol}. Holding.")

            time.sleep(POLL_INTERVAL_SECONDS) # Wait before next cycle if no position taken/managed

    except KeyboardInterrupt:
        logging.info("Strategy interrupted by user. Initiating graceful shutdown.")
    except Exception as e:
        logging.critical(f"A critical error occurred: {e}", exc_info=True)
    finally:
        if angel_smart_api:
            logging.info("Attempting to terminate SmartAPI session...")
            try:
                angel_smart_api.terminateSession(CLIENT_ID)
                logging.info("SmartAPI session terminated.")
            except Exception as e:
                logging.error(f"Error terminating SmartAPI session: {e}")

# This block allows the script to be run directly
if __name__ == "__main__":
    strategy_config = {
        "strategy": {
            "name": "EMA 50 Crossover Buy",
            "description": "Buy when the close price is above the 50-period Exponential Moving Average (EMA) for RELIANCE on a 5-minute timeframe. Intraday trading with 1% risk per trade. Stop loss set dynamically at 0.5% below entry price, and take profit at 1% above entry price.",
            "market": "Stocks",
            "exchange": "NSE",
            "symbol": "RELIANCE",
            "timeframe": "5m",
            "product_type": "INTRADAY",
            "entry": {
                "buy": [
                    {
                        "indicator": "EMA",
                        "period": 50,
                        "left": "CLOSE",
                        "operator": ">"
                    }
                ],
                "sell": []
            },
            "exit": {
                "buy": [],
                "sell": []
            },
            "risk": {
                "risk_percent": 1,
                "stop_loss": 0, 
                "take_profit": 0, 
                "trailing_stop": False,
                "position_size": "Auto"
            }
        }
    }
    main(strategy_config)
