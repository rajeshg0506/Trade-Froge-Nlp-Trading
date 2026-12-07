import SmartApi.SmartConnect as sc
import pyotp
import logging
import datetime
import time
import pandas as pd
import numpy as np
import math

# --- Configuration ---
API_KEY = "YOUR_API_KEY"  # Fill your Angel One API Key
CLIENT_ID = "YOUR_CLIENT_ID"  # Fill your Angel One Client ID
PASSWORD = "YOUR_PASSWORD"  # Fill your Angel One Password
TOTP_SECRET = "YOUR_TOTP_SECRET"  # Fill your TOTP secret from Angel One
TRADING_SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
PRODUCT_TYPE = "DELIVERY"  # Use "MIS" for intraday, "DELIVERY" for long-term
ORDER_TYPE = "MARKET"  # Can be "LIMIT" or "MARKET"
QUANTITY_PERCENT = 1  # 1% of capital for position sizing (example)
RISK_PERCENT = 1  # 1% of capital per trade for stop loss calculation
TIME_FRAME = "ONE_DAY"  # "ONE_MINUTE", "THREE_MINUTE", "FIVE_MINUTE", etc.
STRATEGY_INTERVAL = 60 * 60 * 24  # Run strategy once every day (seconds) for 1D timeframe
HISTORICAL_CANDLE_COUNT = 250  # Number of candles needed for EMA200
PAPER_TRADING = True  # Set to True for paper trading, False for live trading

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[
                        logging.FileHandler("tradeforge_angelone.log"),
                        logging.StreamHandler()
                    ])

# --- Global Variables ---
smartApi = None
jwtToken = None
refreshToken = None
feedToken = None
clientProfile = None
instrument_token = None
tradingsymbol = None
exchange_token = None
lot_size = 1 # Default, will be updated if available
current_positions = {} # {symbol: {'quantity': N, 'entry_price': P, 'order_id': O, 'status': S}}
open_orders = {} # {order_id: {'symbol': S, 'side': B/S, 'price': P, 'quantity': Q, 'status': ST}}
last_order_timestamp = {} # {symbol: datetime_object} to prevent duplicate orders within a short period

# --- Helper Functions ---
def get_totp():
    try:
        totp = pyotp.TOTP(TOTP_SECRET)
        return totp.now()
    except Exception as e:
        logging.error(f"Error generating TOTP: {e}")
        return None

def retry_api_call(func, *args, **kwargs):
    max_retries = 3
    for attempt in range(max_retries):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logging.warning(f"API call {func.__name__} failed (Attempt {attempt + 1}/{max_retries}): {e}")
            if "Invalid Token" in str(e) or "Unauthorized" in str(e):
                logging.info("Token might be expired, attempting re-login.")
                if connect_angel_one():
                    logging.info("Re-login successful. Retrying API call.")
                else:
                    logging.error("Re-login failed. Cannot retry API call.")
                    raise e
            time.sleep(2 ** attempt)  # Exponential backoff
    raise Exception(f"Failed after {max_retries} attempts: {func.__name__}")

def calculate_ema(data, period):
    return data.ewm(span=period, adjust=False).mean()

def calculate_position_size(capital, price, risk_amount_per_share):
    """Calculates position size based on a fixed percentage of capital and risk per share."""
    if not capital or not price or price == 0:
        return 0

    # Calculate capital to allocate based on QUANTITY_PERCENT
    allocation_capital = capital * (QUANTITY_PERCENT / 100)

    # Simple position sizing based on allocation capital
    # If a stop loss is defined, a more robust method involving risk_amount_per_share would be used.
    # For now, let's just use the allocated capital
    quantity = math.floor(allocation_capital / price)
    return max(1, quantity) # Ensure at least 1 share if possible

def get_total_funds():
    """Retrieves available funds from the broker."""
    try:
        funds = retry_api_call(smartApi.fetchTradeBook)
        # This is a placeholder. SmartAPI fetchTradeBook does not directly give total funds.
        # You'd typically use `smartApi.getProfile()` or `smartApi.rms_limit()`
        # For simplicity, let's assume a dummy capital for paper trading or get from profile.
        if PAPER_TRADING:
            return 100000.0 # Dummy capital for paper trading
        else:
            profile = retry_api_call(smartApi.getProfile)
            # Find a suitable field for available cash/margin
            # The actual field might vary based on your account type and what getProfile returns.
            # Example:
            if 'data' in profile and 'clientdetail' in profile['data'] and 'margin' in profile['data']['clientdetail']:
                 return float(profile['data']['clientdetail']['margin']['availablecash'])
            return 50000.0 # Fallback if actual field not found
    except Exception as e:
        logging.error(f"Could not retrieve total funds: {e}")
        return 50000.0 # Default value if API fails

def find_instrument_token(symbol, exchange):
    """Searches for instrument token in the Angel One master contract."""
    try:
        # Angel One provides a CSV file for instruments. This SDK might have a built-in method or
        # you need to download and parse the file. For simplicity, we'll use a dummy lookup for now.
        # In a real scenario, you'd load the instruments master CSV and find the token.
        # Example: https://margincalculator.angelbroking.com/OpenAPI_V2/files/Instruments.csv
        # For SmartAPI, get_instrument_list() might be available, or you need to process the CSV manually.
        
        # This is a placeholder. You would load a dataframe from the instruments CSV:
        # instruments_df = pd.read_csv('path/to/Instruments.csv')
        # instrument = instruments_df[(instruments_df['symbol'] == symbol) & (instruments_df['exchange'] == exchange)]
        # if not instrument.empty:
        #     return instrument.iloc[0]['instrumenttoken'], instrument.iloc[0]['lotsize']

        # Manual lookup or predefined list for common symbols for demo purposes
        if symbol == "RELIANCE" and exchange == "NSE":
            return "1330", 1 # Reliance token, lot size
        elif symbol == "SBIN" and exchange == "NSE":
            return "3045", 1
        # Add more as needed
        
        logging.warning(f"Instrument token not found for {symbol} on {exchange}. Using default token '1'.")
        return "1", 1 # Fallback dummy token
    except Exception as e:
        logging.error(f"Error finding instrument token for {symbol}: {e}")
        return "1", 1 # Fallback

def place_order(symbol, token, transaction_type, quantity, price=0, order_type="MARKET", product_type=PRODUCT_TYPE, variety="NORMAL"):
    """Places a BUY or SELL order."""
    if PAPER_TRADING:
        logging.info(f"PAPER TRADE: Placing {transaction_type} order for {quantity} shares of {symbol} at {order_type} price.")
        order_id = f"PAPER_{int(time.time() * 1000)}_{symbol}"
        open_orders[order_id] = {'symbol': symbol, 'side': transaction_type, 'price': price if order_type == "LIMIT" else 0, 'quantity': quantity, 'status': 'COMPLETE' if order_type == "MARKET" else 'PENDING'}
        current_positions[symbol] = current_positions.get(symbol, {'quantity': 0, 'entry_price': 0, 'order_id': order_id, 'status': 'OPEN'})
        if transaction_type == "BUY":
            current_positions[symbol]['quantity'] += quantity
            current_positions[symbol]['entry_price'] = price if price != 0 else get_live_price(symbol, token) # Estimate entry price for paper trade
        else: # SELL
            current_positions[symbol]['quantity'] -= quantity
        logging.info(f"PAPER TRADE Order successful. Order ID: {order_id}")
        return order_id

    try:
        order_params = {
            "variety": variety,
            "tradingsymbol": symbol,
            "symboltoken": token,
            "transactiontype": transaction_type,
            "exchange": EXCHANGE,
            "ordertype": order_type,
            "producttype": product_type,
            "duration": "DAY",
            "quantity": quantity
        }
        if order_type == "LIMIT":
            order_params["price"] = price

        logging.info(f"Placing order: {order_params}")
        response = retry_api_call(smartApi.placeOrder, order_params)
        if response and response.get('status') and response.get('data') and 'orderid' in response['data']:
            order_id = response['data']['orderid']
            open_orders[order_id] = {'symbol': symbol, 'side': transaction_type, 'price': price, 'quantity': quantity, 'status': 'PENDING'}
            logging.info(f"Order placed successfully. Order ID: {order_id}")
            return order_id
        else:
            logging.error(f"Failed to place order: {response}")
            return None
    except Exception as e:
        logging.exception(f"Exception while placing order for {symbol}: {e}")
        return None

def modify_order(order_id, symbol, token, transaction_type, new_quantity, new_price=0, order_type="LIMIT", variety="NORMAL"):
    """Modifies an existing order."""
    if PAPER_TRADING:
        logging.info(f"PAPER TRADE: Modifying order {order_id} for {symbol} to {new_quantity} shares at {new_price} ({order_type}).")
        if order_id in open_orders:
            open_orders[order_id]['quantity'] = new_quantity
            open_orders[order_id]['price'] = new_price
            open_orders[order_id]['ordertype'] = order_type
            logging.info(f"PAPER TRADE Order {order_id} modified successfully.")
            return True
        else:
            logging.warning(f"PAPER TRADE: Order {order_id} not found for modification.")
            return False

    try:
        modify_params = {
            "variety": variety,
            "orderid": order_id,
            "ordertype": order_type,
            "producttype": PRODUCT_TYPE,
            "duration": "DAY",
            "quantity": new_quantity
        }
        if order_type == "LIMIT":
            modify_params["price"] = new_price

        logging.info(f"Modifying order {order_id}: {modify_params}")
        response = retry_api_call(smartApi.modifyOrder, modify_params)
        if response and response.get('status'):
            logging.info(f"Order {order_id} modified successfully.")
            if order_id in open_orders:
                open_orders[order_id]['quantity'] = new_quantity
                open_orders[order_id]['price'] = new_price
                open_orders[order_id]['status'] = 'MODIFIED' # Update status
            return True
        else:
            logging.error(f"Failed to modify order {order_id}: {response}")
            return False
    except Exception as e:
        logging.exception(f"Exception while modifying order {order_id}: {e}")
        return False

def cancel_order(order_id, variety="NORMAL"):
    """Cancels an existing order."""
    if PAPER_TRADING:
        logging.info(f"PAPER TRADE: Cancelling order {order_id}.")
        if order_id in open_orders:
            open_orders[order_id]['status'] = 'CANCELLED'
            logging.info(f"PAPER TRADE Order {order_id} cancelled successfully.")
            return True
        else:
            logging.warning(f"PAPER TRADE: Order {order_id} not found for cancellation.")
            return False

    try:
        cancel_params = {
            "variety": variety,
            "orderid": order_id
        }
        logging.info(f"Cancelling order {order_id}")
        response = retry_api_call(smartApi.cancelOrder, cancel_params)
        if response and response.get('status'):
            logging.info(f"Order {order_id} cancelled successfully.")
            if order_id in open_orders:
                open_orders[order_id]['status'] = 'CANCELLED'
            return True
        else:
            logging.error(f"Failed to cancel order {order_id}: {response}")
            return False
    except Exception as e:
        logging.exception(f"Exception while cancelling order {order_id}: {e}")
        return False

def get_order_status(order_id):
    """Retrieves the status of an order."""
    if PAPER_TRADING:
        if order_id in open_orders:
            return open_orders[order_id]['status']
        return "UNKNOWN"

    try:
        response = retry_api_call(smartApi.getOrderBook)
        if response and response.get('status') and response.get('data'):
            for order in response['data']:
                if order.get('orderid') == order_id:
                    status = order.get('orderstatus')
                    if order_id in open_orders:
                        open_orders[order_id]['status'] = status
                    return status
        logging.warning(f"Order {order_id} not found in order book.")
        return "NOT_FOUND"
    except Exception as e:
        logging.exception(f"Exception while getting order status for {order_id}: {e}")
        return "ERROR"

def get_live_price(symbol, token):
    """Retrieves the live price for a given instrument."""
    if PAPER_TRADING:
        # Simulate price for paper trading
        if symbol == "RELIANCE":
            # Just a dummy price, for a real paper trade, fetch from a free source or use a fixed one
            return 2500.00
        return 100.0 # Default dummy
    try:
        # SmartAPI allows fetching market data. You might need to subscribe to websockets for real-time.
        # For a one-off call, getCandleData or just a lookup using the instrument feed might work.
        # If no direct live price API, use the last close of the latest candle.
        today = datetime.datetime.now()
        yesterday = today - datetime.timedelta(days=1)
        params = {
            "exchange": EXCHANGE,
            "symboltoken": token,
            "interval": "ONE_MINUTE",  # Smallest interval for latest price
            "fromdate": yesterday.strftime('%Y-%m-%d %H:%M'),
            "todate": today.strftime('%Y-%m-%d %H:%M')
        }
        
        hist_data = retry_api_call(smartApi.getCandleData, params)
        if hist_data and hist_data.get('status') and hist_data.get('data'):
            latest_candle = hist_data['data'][-1]
            return float(latest_candle[4]) # Close price of the latest candle
        return 0.0
    except Exception as e:
        logging.error(f"Error getting live price for {symbol}: {e}")
        return 0.0

def get_current_positions():
    """Retrieves current open positions from the broker."""
    if PAPER_TRADING:
        return current_positions # Return the simulated positions

    try:
        response = retry_api_call(smartApi.getPosition)
        if response and response.get('status') and response.get('data'):
            positions = {}
            for pos in response['data']['daytradingposition']: # or netposition for holdings
                symbol = pos.get('tradingsymbol')
                qty = int(pos.get('netqty', 0))
                # Only consider non-zero quantity positions
                if qty != 0:
                    positions[symbol] = {
                        'quantity': qty,
                        'entry_price': float(pos.get('avgnetprice', 0)),
                        'product_type': pos.get('producttype'),
                        'symboltoken': pos.get('symboltoken')
                    }
            logging.info(f"Current live positions: {positions}")
            return positions
        return {}
    except Exception as e:
        logging.exception(f"Exception while getting current positions: {e}")
        return {}

def close_position(symbol, token, current_qty):
    """Closes an existing position for a given symbol."""
    if current_qty == 0:
        logging.info(f"No position to close for {symbol}.")
        return

    transaction_type = "SELL" if current_qty > 0 else "BUY"
    quantity_to_close = abs(current_qty)

    logging.info(f"Attempting to close position: {transaction_type} {quantity_to_close} of {symbol}")
    order_id = place_order(symbol, token, transaction_type, quantity_to_close, order_type="MARKET", product_type=PRODUCT_TYPE)
    
    if order_id:
        logging.info(f"Position close order placed for {symbol}. Order ID: {order_id}")
        # Update our local record for paper trading
        if PAPER_TRADING and symbol in current_positions:
            current_positions[symbol]['quantity'] = 0 # Mark as closed
            current_positions.pop(symbol, None) # Remove fully closed position
        return True
    else:
        logging.error(f"Failed to place close order for {symbol}.")
        return False

# --- Angel One Authentication ---
def connect_angel_one():
    global smartApi, jwtToken, refreshToken, feedToken, clientProfile

    if smartApi is not None:
        try:
            # Check if existing session is valid by making a dummy API call
            profile_check = retry_api_call(smartApi.getProfile)
            if profile_check and profile_check.get('status'):
                logging.info("Existing Angel One session is active.")
                clientProfile = profile_check
                return True
        except Exception as e:
            logging.warning(f"Existing session check failed: {e}. Attempting to re-authenticate.")

    try:
        smartApi = sc.SmartConnect(api_key=API_KEY)
        
        data = smartApi.generateSession(CLIENT_ID, PASSWORD, get_totp())
        
        if data and data.get('status'):
            jwtToken = data['data']['jwtToken']
            refreshToken = data['data']['refreshToken']
            feedToken = data['data']['feedToken']
            clientProfile = retry_api_call(smartApi.getProfile)
            
            logging.info("Angel One session generated successfully.")
            logging.info(f"Client Profile: {clientProfile.get('data', {}).get('clientname')}")
            logging.info(f"Feed Token: {feedToken}")
            
            # Optional: Renew token proactively if it's nearing expiry (not directly exposed in SDK usually)
            # For now, rely on retry_api_call to re-login if token becomes invalid.
            return True
        else:
            logging.error(f"Failed to generate Angel One session: {data}")
            return False
    except Exception as e:
        logging.exception(f"Exception during Angel One authentication: {e}")
        return False

# --- Strategy Logic ---
def get_historical_data(symbol_token, interval, num_candles):
    """Downloads historical candle data."""
    today = datetime.datetime.now()
    from_date = today - datetime.timedelta(days=num_candles * 1.5) # Fetch enough data for 200 candles (1D)
    
    # Adjust for Angel One format (YYYY-MM-DD HH:MM)
    from_date_str = from_date.strftime('%Y-%m-%d %H:%M')
    to_date_str = today.strftime('%Y-%m-%d %H:%M')

    params = {
        "exchange": EXCHANGE,
        "symboltoken": symbol_token,
        "interval": interval,
        "fromdate": from_date_str,
        "todate": to_date_str
    }
    
    try:
        response = retry_api_call(smartApi.getCandleData, params)
        if response and response.get('status') and response.get('data'):
            df = pd.DataFrame(response['data'], columns=['date', 'open', 'high', 'low', 'close', 'volume'])
            df['date'] = pd.to_datetime(df['date'])
            df.set_index('date', inplace=True)
            df = df.astype(float) # Ensure numeric types
            logging.info(f"Successfully downloaded {len(df)} historical candles for {TRADING_SYMBOL}.")
            return df
        else:
            logging.error(f"Failed to download historical data: {response}")
            return pd.DataFrame()
    except Exception as e:
        logging.exception(f"Exception while downloading historical data for {TRADING_SYMBOL}: {e}")
        return pd.DataFrame()

def calculate_indicators(df):
    """Calculates EMA200."""
    if df.empty:
        logging.warning("No data to calculate indicators.")
        return df

    # EMA 200
    df['EMA200'] = calculate_ema(df['close'], 200)
    
    return df

def generate_signal(df):
    """Generates a trading signal based on the strategy rules."""
    if df.empty or len(df) < 200: # Need enough data for EMA200
        logging.warning("Insufficient data for signal generation (need at least 200 candles).")
        return "HOLD"

    current_close = df['close'].iloc[-1]
    prev_close = df['close'].iloc[-2]
    current_ema200 = df['EMA200'].iloc[-1]
    prev_ema200 = df['EMA200'].iloc[-2]

    logging.info(f"Current Close: {current_close}, EMA200: {current_ema200}")

    # Strategy: Buy above EMA200
    # Entry condition: Current Close crosses above EMA200 AND previous Close was below EMA200
    # OR simply Current Close is above EMA200 and we don't have a position
    
    if current_close > current_ema200:
        # Check if it was previously below (for a 'cross above' signal)
        # or if we are simply "above" and don't have a position
        if prev_close <= prev_ema200: # Cross above
            logging.info("SIGNAL: BUY (Close crossed above EMA200)")
            return "BUY"
        elif TRADING_SYMBOL not in current_positions or current_positions[TRADING_SYMBOL]['quantity'] <= 0:
            logging.info("SIGNAL: BUY (Close is above EMA200 and no existing position)")
            return "BUY"
        else:
            logging.info("SIGNAL: HOLD (Already in position and still above EMA200)")
            return "HOLD"
    
    # Exit condition: Current Close falls below EMA200 if we have a BUY position
    if current_close < current_ema200 and TRADING_SYMBOL in current_positions and current_positions[TRADING_SYMBOL]['quantity'] > 0:
        logging.info("SIGNAL: SELL (Close fell below EMA200, exiting long position)")
        return "SELL"

    logging.info("SIGNAL: HOLD")
    return "HOLD"

def execute_trade(signal, live_price, total_capital):
    """Executes trades based on the generated signal and manages risk."""
    global current_positions, last_order_timestamp

    current_qty = current_positions.get(TRADING_SYMBOL, {}).get('quantity', 0)
    last_order_time = last_order_timestamp.get(TRADING_SYMBOL, datetime.datetime.min)
    
    # Prevent duplicate orders within a short period (e.g., 5 minutes)
    if (datetime.datetime.now() - last_order_time).total_seconds() < 300: # 5 minutes
        logging.info(f"Skipping trade for {TRADING_SYMBOL} to prevent duplicate orders. Last order was placed recently.")
        return

    # --- Risk Management and Position Sizing ---
    if total_capital <= 0 or live_price <= 0:
        logging.error("Invalid capital or live price for position sizing. Cannot execute trade.")
        return

    # Calculate max risk amount per trade
    max_risk_amount = total_capital * (RISK_PERCENT / 100)
    
    # Simple stop loss (e.g., 1 ATR or fixed percentage below entry)
    # For EMA200 strategy, SL can be a fixed percentage or below a recent low.
    # Let's define a simple fixed percentage stop loss for this example.
    
    if signal == "BUY":
        if current_qty > 0:
            logging.info(f"Already holding a BUY position of {current_qty} for {TRADING_SYMBOL}. No new BUY order.")
            return

        # Close any existing SELL position first
        if current_qty < 0:
            logging.info(f"Closing existing SELL position of {current_qty} for {TRADING_SYMBOL} before BUY.")
            if not close_position(TRADING_SYMBOL, instrument_token, current_qty):
                logging.error(f"Failed to close SELL position for {TRADING_SYMBOL}. Aborting BUY.")
                return
            # Wait for position to close (not robust for real-time, but for daily this is fine)
            time.sleep(5)
            # Re-check positions, if not closed, don't proceed.
            updated_positions = get_current_positions()
            if updated_positions.get(TRADING_SYMBOL, {}).get('quantity', 0) < 0:
                logging.error(f"Previous SELL position for {TRADING_SYMBOL} did not close. Aborting BUY.")
                return

        # Calculate position size
        # Assuming a fixed 2% stop loss from entry for risk calculation for now.
        # In a real scenario, this stop_loss_price would be dynamically calculated (e.g., based on ATR or chart levels).
        hypothetical_stop_loss_percent = 0.02 # 2% below entry for a buy
        hypothetical_risk_per_share = live_price * hypothetical_stop_loss_percent
        
        # Avoid division by zero
        if hypothetical_risk_per_share <= 0:
            logging.warning("Hypothetical risk per share is zero or negative. Cannot calculate position size safely.")
            # Fallback to simple quantity based on capital allocation
            quantity = calculate_position_size(total_capital, live_price, 0)
        else:
            max_shares_by_risk = math.floor(max_risk_amount / hypothetical_risk_per_share)
            
            # Also consider position size based on quantity_percent
            max_shares_by_capital = math.floor((total_capital * (QUANTITY_PERCENT / 100)) / live_price)
            
            quantity = min(max_shares_by_risk, max_shares_by_capital)
            quantity = max(1, quantity) # Ensure at least 1 share

        if quantity == 0:
            logging.warning("Calculated quantity is 0. Not placing BUY order.")
            return

        buy_order_id = place_order(TRADING_SYMBOL, instrument_token, "BUY", quantity, price=live_price, order_type=ORDER_TYPE, product_type=PRODUCT_TYPE)
        if buy_order_id:
            current_positions[TRADING_SYMBOL] = {'quantity': quantity, 'entry_price': live_price, 'order_id': buy_order_id, 'status': 'OPEN'}
            last_order_timestamp[TRADING_SYMBOL] = datetime.datetime.now()
            logging.info(f"BUY order placed for {quantity} shares of {TRADING_SYMBOL} at {live_price}. Order ID: {buy_order_id}")
            # --- Trailing Stop and Take Profit Setup (Placeholder) ---
            # For a daily strategy, these might be managed at the end of day or next candle.
            # You would store SL/TP levels in current_positions and check them on subsequent runs.
            # stop_loss_price = live_price * (1 - hypothetical_stop_loss_percent)
            # take_profit_price = live_price * (1 + 0.05) # Example 5% take profit
            # current_positions[TRADING_SYMBOL]['stop_loss'] = stop_loss_price
            # current_positions[TRADING_SYMBOL]['take_profit'] = take_profit_price
            # logging.info(f"Initial SL: {stop_loss_price}, TP: {take_profit_price}")
        else:
            logging.error(f"Failed to place BUY order for {TRADING_SYMBOL}.")

    elif signal == "SELL":
        if current_qty <= 0:
            logging.info(f"No active BUY position to SELL for {TRADING_SYMBOL}. Current quantity: {current_qty}.")
            return
        
        # Close the existing BUY position
        sell_order_id = place_order(TRADING_SYMBOL, instrument_token, "SELL", current_qty, price=live_price, order_type=ORDER_TYPE, product_type=PRODUCT_TYPE)
        if sell_order_id:
            logging.info(f"SELL (close) order placed for {current_qty} shares of {TRADING_SYMBOL} at {live_price}. Order ID: {sell_order_id}")
            last_order_timestamp[TRADING_SYMBOL] = datetime.datetime.now()
            # Update local position tracking (for paper trading)
            if PAPER_TRADING:
                current_positions.pop(TRADING_SYMBOL, None)
            else:
                # For live, we'd wait for position to be closed and then update from get_current_positions
                pass
        else:
            logging.error(f"Failed to place SELL order to close position for {TRADING_SYMBOL}.")

    # --- Stop Loss / Take Profit Monitoring (if in position) ---
    if TRADING_SYMBOL in current_positions and current_positions[TRADING_SYMBOL]['quantity'] > 0:
        entry_price = current_positions[TRADING_SYMBOL]['entry_price']
        stop_loss_price = entry_price * (1 - hypothetical_stop_loss_percent) # Fixed SL for example
        # trailing_stop_price = current_positions[TRADING_SYMBOL].get('trailing_stop', stop_loss_price) # For trailing stop

        # Example Trailing Stop logic (simplified for daily)
        # For a daily strategy, trailing stop might only move up once a day or when a new high is formed.
        # This is a very basic example; real trailing stops are more complex.
        # if live_price > entry_price: # Only trail if in profit
        #    new_trailing_stop = live_price * (1 - hypothetical_stop_loss_percent) # Keep SL at 2% below current high
        #    if new_trailing_stop > trailing_stop_price:
        #        current_positions[TRADING_SYMBOL]['trailing_stop'] = new_trailing_stop
        #        logging.info(f"Trailing stop updated to {new_trailing_stop}")
        #        stop_loss_price = new_trailing_stop # Use the higher trailing stop

        if live_price <= stop_loss_price: # Check if stop loss hit
            logging.warning(f"STOP LOSS HIT for {TRADING_SYMBOL}! Live price {live_price} <= SL {stop_loss_price}")
            close_position(TRADING_SYMBOL, instrument_token, current_positions[TRADING_SYMBOL]['quantity'])
            if PAPER_TRADING:
                current_positions.pop(TRADING_SYMBOL, None)
            last_order_timestamp[TRADING_SYMBOL] = datetime.datetime.now()
        # elif live_price >= current_positions[TRADING_SYMBOL].get('take_profit', float('inf')): # Check if take profit hit
        #     logging.info(f"TAKE PROFIT HIT for {TRADING_SYMBOL}! Live price {live_price} >= TP {current_positions[TRADING_SYMBOL]['take_profit']}")
        #     close_position(TRADING_SYMBOL, instrument_token, current_positions[TRADING_SYMBOL]['quantity'])
        #     if PAPER_TRADING:
        #         current_positions.pop(TRADING_SYMBOL, None)
        #     last_order_timestamp[TRADING_SYMBOL] = datetime.datetime.now()

def main_strategy_loop():
    global instrument_token, lot_size, current_positions

    if not connect_angel_one():
        logging.critical("Failed to connect to Angel One. Exiting.")
        return

    # Find instrument token for the trading symbol
    instrument_token, lot_size_found = find_instrument_token(TRADING_SYMBOL, EXCHANGE)
    if instrument_token == "1" and TRADING_SYMBOL not in ["RELIANCE", "SBIN"]: # Only warn if not a known dummy
         logging.warning(f"Could not find exact instrument token for {TRADING_SYMBOL}. Using default.")
    lot_size = lot_size_found # Update global lot_size

    # Initial fetch of positions
    current_positions = get_current_positions()
    logging.info(f"Initial positions: {current_positions}")

    while True:
        try:
            logging.info(f"--- Running strategy for {TRADING_SYMBOL} at {datetime.datetime.now()} ---")

            # 1. Get Historical Data
            df = get_historical_data(instrument_token, TIME_FRAME, HISTORICAL_CANDLE_COUNT)
            if df.empty:
                logging.warning("Skipping strategy run due to empty historical data.")
                time.sleep(STRATEGY_INTERVAL)
                continue

            # 2. Calculate Indicators
            df = calculate_indicators(df)
            if df['EMA200'].isnull().all():
                logging.warning("EMA200 calculation failed. Skipping strategy run.")
                time.sleep(STRATEGY_INTERVAL)
                continue

            # 3. Get Live Price
            live_price = get_live_price(TRADING_SYMBOL, instrument_token)
            if live_price == 0.0:
                logging.error(f"Could not retrieve live price for {TRADING_SYMBOL}. Skipping trade execution.")
                time.sleep(STRATEGY_INTERVAL)
                continue
            logging.info(f"Live Price for {TRADING_SYMBOL}: {live_price}")

            # Add live price to dataframe for signal generation (optional, but good for consistency)
            # This simulates appending the current 'candle' for the latest close value.
            # For 1D timeframe, live_price is essentially the current day's close.
            # Make sure it's the *most recent* close, not necessarily a new candle.
            
            # For daily timeframe, the signal would typically be generated at the end of the day
            # based on the completed daily candle. If running intraday, then live_price is crucial.
            # For "1D" timeframe, we are making a decision based on the *last completed day's* candle
            # and current live price.
            
            # Assuming for daily, signal generation logic uses the last completed candle's close
            # and checks against live_price if a position exists.

            # 4. Generate Signal
            signal = generate_signal(df)
            logging.info(f"Generated Signal: {signal}")

            # 5. Get Total Capital for Position Sizing
            total_capital = get_total_funds()
            if total_capital <= 0:
                logging.error("Total capital is 0 or less. Cannot determine position size. Skipping trade.")
                time.sleep(STRATEGY_INTERVAL)
                continue
            logging.info(f"Available Capital: {total_capital}")
            
            # 6. Check and Update Positions
            # This is critical for preventing duplicate orders and managing risk
            current_positions = get_current_positions()
            logging.info(f"Updated Current Positions: {current_positions}")

            # 7. Execute Trade based on signal
            execute_trade(signal, live_price, total_capital)

        except Exception as e:
            logging.exception(f"An unhandled error occurred in the main strategy loop: {e}")
            # Graceful shutdown attempt on critical error
            smartApi.terminateSession(CLIENT_ID)
            logging.info("Angel One session terminated due to critical error.")
            break # Exit the loop on critical failure
        
        logging.info(f"Strategy run complete. Sleeping for {STRATEGY_INTERVAL} seconds...")
        time.sleep(STRATEGY_INTERVAL)

def graceful_shutdown():
    """Performs cleanup before exiting."""
    logging.info("Initiating graceful shutdown.")
    if smartApi:
        try:
            smartApi.terminateSession(CLIENT_ID)
            logging.info("Angel One session terminated.")
        except Exception as e:
            logging.error(f"Error terminating Angel One session: {e}")
    logging.info("Strategy gracefully shut down.")

if __name__ == "__main__":
    try:
        main_strategy_loop()
    except KeyboardInterrupt:
        logging.info("Strategy interrupted by user (Ctrl+C).")
    finally:
        graceful_shutdown()