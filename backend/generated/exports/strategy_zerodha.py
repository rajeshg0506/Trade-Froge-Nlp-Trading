import datetime
import logging
import math
import pandas as pd
import time

from kiteconnect import KiteConnect
from kiteconnect import exceptions as kws

# --- Configuration ---
API_KEY = "YOUR_API_KEY"
API_SECRET = "YOUR_API_SECRET"
ACCESS_TOKEN = "YOUR_ACCESS_TOKEN" # This needs to be generated via login flow or stored securely.
# For simplicity, if using a persistent access token, generate it once and paste here.
# For full production, implement proper token generation and refresh.

TRADING_SYMBOL = "RELIANCE"
EXCHANGE = "NSE"
TIME_FRAME = "15minute" # 'minute', '3minute', '5minute', '10minute', '15minute', '30minute', '60minute', 'day'
CANDLE_HISTORY_DAYS = 30 # Number of days to fetch historical data for indicator calculation
RSI_PERIOD = 14
RSI_OVERSOLD = 30
RSI_OVERBOUGHT = 70

# Risk Management
TRADING_CAPITAL = 100000.00 # Example trading capital
RISK_PERCENT_PER_TRADE = 0.01 # 1% risk per trade
ATR_PERIOD = 14 # Period for Average True Range calculation
ATR_MULTIPLIER_SL = 1.5 # Multiplier for ATR to set Stop Loss distance
RR_RATIO = 2.0 # Risk-Reward Ratio for Take Profit (e.g., 2.0 means 1:2 RR)

ORDER_TYPE = KiteConnect.ORDER_TYPE_MARKET
PRODUCT_TYPE = KiteConnect.PRODUCT_CNC # CNC for delivery, MIS for intraday. For stocks, CNC is common.
VARIETY = KiteConnect.VARIETY_REGULAR

# --- Logging Setup ---
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s',
                    handlers=[
                        logging.FileHandler("strategy_log.log"),
                        logging.StreamHandler()
                    ])
logger = logging.getLogger(__name__)

# --- Global Variables for State Management ---
kite = None
instrument_token = None
current_position = {
    'symbol': None,
    'type': 'NONE', # 'NONE', 'LONG', 'SHORT'
    'quantity': 0,
    'entry_price': 0.0,
    'stop_loss': 0.0,
    'take_profit': 0.0,
    'order_id': None,
    'sl_order_id': None, # In case SL is placed as a separate order
    'tp_order_id': None  # In case TP is placed as a separate order
}
last_signal = 'NONE' # To prevent duplicate entry signals


# --- Helper Functions ---

def calculate_rsi(df, period):
    """Calculates Relative Strength Index (RSI)."""
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)

    avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    df['rsi'] = rsi
    return df

def calculate_atr(df, period):
    """Calculates Average True Range (ATR)."""
    df['high-low'] = df['high'] - df['low']
    df['high-prev_close'] = abs(df['high'] - df['close'].shift(1))
    df['low-prev_close'] = abs(df['low'] - df['close'].shift(1))
    df['tr'] = df[['high-low', 'high-prev_close', 'low-prev_close']].max(axis=1)
    df['atr'] = df['tr'].ewm(com=period - 1, min_periods=period).mean()
    return df

def get_historical_data(instrument_token, from_date, to_date, interval):
    """Fetches historical OHLCV data."""
    try:
        data = kite.historical_data(instrument_token, from_date, to_date, interval, continuous=False, oi=False)
        df = pd.DataFrame(data)
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
            df.set_index('date', inplace=True)
            return df
        else:
            logger.warning("No historical data found for %s between %s and %s", TRADING_SYMBOL, from_date, to_date)
            return pd.DataFrame()
    except kws.TokenException as e:
        logger.error("Authentication failed during historical data fetch: %s", e)
        raise e
    except kws.KiteException as e:
        logger.error("Kite API error fetching historical data: %s - %s", e.code, e.message)
        return pd.DataFrame()
    except Exception as e:
        logger.error("An unexpected error occurred while fetching historical data: %s", e)
        return pd.DataFrame()

def get_ltp(trading_symbol):
    """Fetches Last Traded Price (LTP)."""
    try:
        ltp_data = kite.ltp([f"{EXCHANGE}:{trading_symbol}"])
        return ltp_data[f"{EXCHANGE}:{trading_symbol}"]['last_price']
    except kws.TokenException as e:
        logger.error("Authentication failed during LTP fetch: %s", e)
        raise e
    except kws.KiteException as e:
        logger.error("Kite API error fetching LTP: %s - %s", e.code, e.message)
        return None
    except Exception as e:
        logger.error("An unexpected error occurred while fetching LTP: %s", e)
        return None

def calculate_position_size(entry_price, current_atr, trade_type):
    """Calculates position size based on risk management rules."""
    risk_amount = TRADING_CAPITAL * RISK_PERCENT_PER_TRADE
    sl_distance = current_atr * ATR_MULTIPLIER_SL

    if trade_type == KiteConnect.TRANSACTION_TYPE_BUY: # Long position
        stop_loss_price = entry_price - sl_distance
        if stop_loss_price <= 0: # Prevent division by zero or negative risk
            logger.warning("Calculated SL price is non-positive. Cannot determine position size safely. Returning 0 quantity.")
            return 0, 0.0, 0.0
        per_share_risk = entry_price - stop_loss_price
        take_profit_price = entry_price + (sl_distance * RR_RATIO)
    elif trade_type == KiteConnect.TRANSACTION_TYPE_SELL: # Short position
        stop_loss_price = entry_price + sl_distance
        per_share_risk = stop_loss_price - entry_price
        if per_share_risk <= 0: # Prevent division by zero or non-positive risk
            logger.warning("Calculated SL price is non-positive. Cannot determine position size safely. Returning 0 quantity.")
            return 0, 0.0, 0.0
        take_profit_price = entry_price - (sl_distance * RR_RATIO)
    else:
        logger.error("Invalid trade_type for position sizing: %s", trade_type)
        return 0, 0.0, 0.0

    if per_share_risk <= 0:
        logger.warning("Calculated per_share_risk is non-positive. Cannot determine position size safely. Returning 0 quantity.")
        return 0, 0.0, 0.0

    quantity = math.floor(risk_amount / per_share_risk)
    if quantity == 0:
        logger.warning("Calculated quantity is 0 for %s trade at %s. Risk_amount: %.2f, Per_share_risk: %.2f",
                       trade_type, entry_price, risk_amount, per_share_risk)

    return max(1, quantity), round(stop_loss_price, 2), round(take_profit_price, 2) # Ensure min 1 quantity

def place_order(transaction_type, quantity, price=None, trigger_price=None):
    """Places a market order."""
    try:
        if quantity <= 0:
            logger.warning("Attempted to place an order with non-positive quantity: %s", quantity)
            return None

        order_params = {
            "variety": VARIETY,
            "exchange": EXCHANGE,
            "tradingsymbol": TRADING_SYMBOL,
            "transaction_type": transaction_type,
            "quantity": quantity,
            "product": PRODUCT_TYPE,
            "order_type": ORDER_TYPE, # Always Market for simplicity
            "price": price, # Not needed for MARKET order, but keeping for flexibility
            "trigger_price": trigger_price, # Not needed for MARKET order
            "squareoff": 0, # Not placing bracket orders or cover orders directly
            "stoploss": 0,
            "trailing_stoploss": 0,
            "tag": "TradeForge_Strategy"
        }
        order_id = kite.place_order(**order_params)
        logger.info("%s order placed for %s quantity %s. Order ID: %s",
                    transaction_type, quantity, TRADING_SYMBOL, order_id)
        return order_id
    except kws.InputException as e:
        logger.error("Input error placing order: %s - %s", e.code, e.message)
    except kws.TokenException as e:
        logger.error("Authentication failed during order placement: %s", e)
        raise e
    except kws.KiteException as e:
        logger.error("Kite API error placing order (%s %s): %s - %s", transaction_type, quantity, e.code, e.message)
    except Exception as e:
        logger.error("An unexpected error occurred while placing order: %s", e)
    return None

def exit_position():
    """Exits the current open position."""
    global current_position
    if current_position['type'] == 'NONE':
        logger.info("No open position to exit.")
        return

    logger.info("Attempting to exit current %s position for %s quantity %s...",
                current_position['type'], current_position['quantity'], TRADING_SYMBOL)

    transaction_type = KiteConnect.TRANSACTION_TYPE_SELL if current_position['type'] == 'LONG' else KiteConnect.TRANSACTION_TYPE_BUY
    exit_order_id = place_order(transaction_type, current_position['quantity'])

    if exit_order_id:
        logger.info("Exit order placed for %s position. Order ID: %s", current_position['type'], exit_order_id)
        # Reset position after placing exit order
        current_position = {
            'symbol': None,
            'type': 'NONE',
            'quantity': 0,
            'entry_price': 0.0,
            'stop_loss': 0.0,
            'take_profit': 0.0,
            'order_id': None
        }
    else:
        logger.error("Failed to place exit order for %s position.", current_position['type'])

def check_and_manage_position(ltp):
    """Checks for SL/TP hit for the current position."""
    global current_position

    if current_position['type'] == 'NONE' or current_position['quantity'] == 0:
        return

    logger.debug("Checking SL/TP for %s: LTP=%.2f, SL=%.2f, TP=%.2f",
                 TRADING_SYMBOL, ltp, current_position['stop_loss'], current_position['take_profit'])

    if current_position['type'] == 'LONG':
        # Check for Stop Loss (LTP <= SL) or Take Profit (LTP >= TP) for LONG
        if ltp <= current_position['stop_loss']:
            logger.info("STOP LOSS HIT for LONG position on %s! LTP: %.2f, SL: %.2f", TRADING_SYMBOL, ltp, current_position['stop_loss'])
            exit_position()
        elif ltp >= current_position['take_profit']:
            logger.info("TAKE PROFIT HIT for LONG position on %s! LTP: %.2f, TP: %.2f", TRADING_SYMBOL, ltp, current_position['take_profit'])
            exit_position()
    elif current_position['type'] == 'SHORT':
        # Check for Stop Loss (LTP >= SL) or Take Profit (LTP <= TP) for SHORT
        if ltp >= current_position['stop_loss']:
            logger.info("STOP LOSS HIT for SHORT position on %s! LTP: %.2f, SL: %.2f", TRADING_SYMBOL, ltp, current_position['stop_loss'])
            exit_position()
        elif ltp <= current_position['take_profit']:
            logger.info("TAKE PROFIT HIT for SHORT position on %s! LTP: %.2f, TP: %.2f", TRADING_SYMBOL, ltp, current_position['take_profit'])
            exit_position()

def authenticate_kite():
    """Authenticates with KiteConnect."""
    global kite, instrument_token
    try:
        kite = KiteConnect(api_key=API_KEY)
        kite.set_access_token(ACCESS_TOKEN)

        user_profile = kite.profile()
        logger.info("KiteConnect authenticated successfully for user: %s", user_profile['user_name'])

        # Fetch instruments and find token for TRADING_SYMBOL
        instruments = kite.instruments(EXCHANGE)
        for instrument in instruments:
            if instrument['tradingsymbol'] == TRADING_SYMBOL:
                instrument_token = instrument['instrument_token']
                logger.info("Found instrument token for %s: %s", TRADING_SYMBOL, instrument_token)
                break
        if instrument_token is None:
            raise ValueError(f"Instrument token not found for {TRADING_SYMBOL} on {EXCHANGE}")

    except kws.TokenException as e:
        logger.critical("Authentication failed. Invalid access token or session expired: %s", e)
        logger.critical("Please generate a new access token and update ACCESS_TOKEN variable.")
        raise
    except kws.KiteException as e:
        logger.critical("Kite API error during authentication or instrument lookup: %s - %s", e.code, e.message)
        raise
    except Exception as e:
        logger.critical("An unexpected error occurred during authentication: %s", e)
        raise

# --- Main Strategy Logic ---

def run_strategy():
    """Main function to run the trading strategy."""
    global current_position, last_signal

    logger.info("Starting strategy for %s...", TRADING_SYMBOL)

    try:
        authenticate_kite()
    except Exception:
        logger.critical("Strategy cannot proceed without successful authentication. Exiting.")
        return

    while True:
        try:
            to_date = datetime.datetime.now()
            from_date = to_date - datetime.timedelta(days=CANDLE_HISTORY_DAYS)

            df = get_historical_data(instrument_token, from_date, to_date, TIME_FRAME)

            if df.empty:
                logger.warning("No data to process. Retrying in 60 seconds.")
                time.sleep(60)
                continue

            # Calculate indicators
            df = calculate_rsi(df, RSI_PERIOD)
            df = calculate_atr(df, ATR_PERIOD)

            # Ensure enough data for indicators
            if df['rsi'].isnull().all() or df['atr'].isnull().all():
                logger.warning("Not enough data to calculate RSI/ATR. Retrying in 60 seconds.")
                time.sleep(60)
                continue

            current_rsi = df['rsi'].iloc[-1]
            previous_rsi = df['rsi'].iloc[-2] if len(df) >= 2 else None
            current_atr = df['atr'].iloc[-1]
            current_close = df['close'].iloc[-1]

            logger.info("Current RSI: %.2f, Prev RSI: %.2f, Current ATR: %.2f, Close: %.2f",
                        current_rsi, previous_rsi if previous_rsi is not None else -1, current_atr, current_close)

            # Check for live LTP
            ltp = get_ltp(TRADING_SYMBOL)
            if ltp is None:
                logger.error("Could not fetch LTP. Skipping current cycle.")
                time.sleep(15) # Wait less if LTP fetch failed
                continue

            # Check for SL/TP if position exists
            check_and_manage_position(ltp)

            # Determine signals
            buy_signal = False
            sell_signal = False

            if previous_rsi is not None:
                # BUY above RSI 30 implies RSI crossing above 30
                if current_rsi > RSI_OVERSOLD and previous_rsi <= RSI_OVERSOLD:
                    buy_signal = True
                    logger.info("BUY signal detected: RSI (%.2f) crossed above %s", current_rsi, RSI_OVERSOLD)
                # SELL below RSI 70 implies RSI crossing below 70
                elif current_rsi < RSI_OVERBOUGHT and previous_rsi >= RSI_OVERBOUGHT:
                    sell_signal = True
                    logger.info("SELL signal detected: RSI (%.2f) crossed below %s", current_rsi, RSI_OVERBOUGHT)

            # Execute trades based on signals
            if buy_signal:
                if current_position['type'] == 'SHORT':
                    logger.info("Closing existing SHORT position before going LONG.")
                    exit_position()
                    # Wait for a moment for order to potentially register
                    time.sleep(5)
                if current_position['type'] == 'NONE' and last_signal != 'BUY':
                    quantity, sl_price, tp_price = calculate_position_size(ltp, current_atr, KiteConnect.TRANSACTION_TYPE_BUY)
                    if quantity > 0:
                        logger.info("Placing BUY order for %s quantity %s at LTP %.2f. SL: %.2f, TP: %.2f",
                                    quantity, TRADING_SYMBOL, ltp, sl_price, tp_price)
                        order_id = place_order(KiteConnect.TRANSACTION_TYPE_BUY, quantity)
                        if order_id:
                            current_position = {
                                'symbol': TRADING_SYMBOL,
                                'type': 'LONG',
                                'quantity': quantity,
                                'entry_price': ltp, # Use LTP as entry price for MARKET order
                                'stop_loss': sl_price,
                                'take_profit': tp_price,
                                'order_id': order_id
                            }
                            last_signal = 'BUY'
                            logger.info("Entered LONG position: %s", current_position)
                    else:
                        logger.warning("Skipping BUY order, calculated quantity is 0.")
                elif current_position['type'] == 'LONG':
                    logger.info("Already in a LONG position. No new BUY order.")
                else:
                    logger.info("Already processed BUY signal for this candle. Skipping duplicate.")
            elif sell_signal:
                if current_position['type'] == 'LONG':
                    logger.info("Closing existing LONG position before going SHORT.")
                    exit_position()
                    # Wait for a moment for order to potentially register
                    time.sleep(5)
                if current_position['type'] == 'NONE' and last_signal != 'SELL':
                    quantity, sl_price, tp_price = calculate_position_size(ltp, current_atr, KiteConnect.TRANSACTION_TYPE_SELL)
                    if quantity > 0:
                        logger.info("Placing SELL order for %s quantity %s at LTP %.2f. SL: %.2f, TP: %.2f",
                                    quantity, TRADING_SYMBOL, ltp, sl_price, tp_price)
                        order_id = place_order(KiteConnect.TRANSACTION_TYPE_SELL, quantity)
                        if order_id:
                            current_position = {
                                'symbol': TRADING_SYMBOL,
                                'type': 'SHORT',
                                'quantity': quantity,
                                'entry_price': ltp, # Use LTP as entry price for MARKET order
                                'stop_loss': sl_price,
                                'take_profit': tp_price,
                                'order_id': order_id
                            }
                            last_signal = 'SELL'
                            logger.info("Entered SHORT position: %s", current_position)
                    else:
                        logger.warning("Skipping SELL order, calculated quantity is 0.")
                elif current_position['type'] == 'SHORT':
                    logger.info("Already in a SHORT position. No new SELL order.")
                else:
                    logger.info("Already processed SELL signal for this candle. Skipping duplicate.")
            else:
                # No strong signal, reset last_signal if currently no position
                if current_position['type'] == 'NONE':
                    last_signal = 'NONE'


        except kws.TokenException:
            logger.critical("Authentication token invalid or expired. Re-authenticating...")
            try:
                authenticate_kite()
            except Exception:
                logger.critical("Re-authentication failed. Exiting strategy.")
                break # Exit the loop if re-authentication fails
        except Exception as e:
            logger.error("An error occurred in the main strategy loop: %s", e, exc_info=True)

        # Wait for the next candle or a specific interval
        # For 15m timeframe, check every minute or few minutes.
        # This basic loop checks frequently. For production, consider scheduling based on candle close times.
        time.sleep(60) # Check every 60 seconds

# --- Entry Point ---
if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        logger.info("Strategy interrupted by user (KeyboardInterrupt). Exiting gracefully.")
        # Optionally, exit any open positions here before shutdown
        if current_position['type'] != 'NONE':
            logger.info("Exiting any open position due to graceful shutdown.")
            exit_position()
    except Exception as e:
        logger.critical("Critical error, strategy terminated: %s", e, exc_info=True)