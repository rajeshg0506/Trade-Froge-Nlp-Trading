import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time
import math
import logging

# --- Configure Logging ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME_STR = "5m"
TIMEFRAME_MT5 = mt5.TIMEFRAME_M5
LOT_SIZE_DEFAULT = 0.1  # Fallback lot size if auto calculation fails or SL=0
RISK_PERCENT = 1.0 # 1% risk per trade
STOP_LOSS_POINTS = 300 # Default Stop Loss in points (e.g., 300 for XAUUSD means 30 pips)
TAKE_PROFIT_POINTS = 0  # 0 for no fixed take profit
MAGIC_NUMBER = 123456 # Unique identifier for trades
MAX_POSITIONS = 1 # Maximum one position at a time (long or short)
ORDER_COOL_DOWN_SECONDS = 30 # Prevent rapid re-entry for the same signal direction

# --- Global Variables ---
last_order_time = {}

# --- MT5 Helper Functions ---

def initialize_mt5():
    if not mt5.initialize():
        logging.error(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    logging.info("MT5 initialized successfully.")
    if not mt5.terminal_info().connected:
        logging.error("MT5 terminal not connected to a broker.")
        mt5.shutdown()
        return False
    return True

def shutdown_mt5():
    mt5.shutdown()
    logging.info("MT5 shut down.")

def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        logging.error(f"Failed to get symbol info for {symbol}")
        return None
    if not symbol_info.visible:
        logging.info(f"Symbol {symbol} is not visible, trying to select it.")
        if not mt5.symbol_select(symbol, True):
            logging.error(f"Failed to select {symbol}, check symbol name or visibility in MT5 Market Watch.")
            return None
        symbol_info = mt5.symbol_info(symbol) # Re-fetch after selecting
    return symbol_info

def get_bars(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        logging.warning(f"No rates retrieved for {symbol} on {timeframe} with count {count}. Error: {mt5.last_error()}")
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_lot_size(symbol_info, stop_loss_points, risk_percent):
    if not symbol_info or stop_loss_points <= 0 or risk_percent <= 0:
        logging.warning(f"Invalid inputs for lot calculation: symbol_info={symbol_info}, SL={stop_loss_points}, Risk={risk_percent}. Using default lot size: {LOT_SIZE_DEFAULT}")
        return LOT_SIZE_DEFAULT

    account_info = mt5.account_info()
    if not account_info:
        logging.error("Account info not available for lot calculation. Using default lot size.")
        return LOT_SIZE_DEFAULT

    risk_amount_currency = account_info.balance * risk_percent / 100

    point = symbol_info.point
    if point == 0:
        logging.error(f"Symbol point is 0 for {symbol_info.name}. Cannot calculate lot size. Using default.")
        return LOT_SIZE_DEFAULT
    
    # Calculate loss in deposit currency per 1 full lot based on stop_loss_points.
    # This assumes the symbol's quote currency is the same as the account's deposit currency,
    # or that the 'trade_contract_size' correctly reflects the value per lot.
    # For XAUUSD with USD account, 1 lot = 100 units. Point = 0.01.
    # So, 1 point movement per lot is 0.01 (point) * 100 (contract size) = 1 USD.
    # 300 points SL = 300 * 1 USD = 300 USD loss per lot.
    
    if symbol_info.trade_contract_size > 0:
        loss_per_lot_currency = stop_loss_points * point * symbol_info.trade_contract_size
    else:
        # Fallback for symbols where trade_contract_size is not useful, using tick value directly.
        if symbol_info.tick_size > 0 and symbol_info.trade_tick_value > 0:
            loss_per_lot_currency = (stop_loss_points * point / symbol_info.tick_size) * symbol_info.trade_tick_value
        else:
            logging.error(f"Invalid symbol tick_size or trade_tick_value for {symbol_info.name}. Cannot calculate lot size. Using default.")
            return LOT_SIZE_DEFAULT
    
    if loss_per_lot_currency <= 0:
        logging.error("Calculated loss per lot is zero or negative. Using default lot size.")
        return LOT_SIZE_DEFAULT

    lot_size = risk_amount_currency / loss_per_lot_currency

    # Adjust lot size to be within min/max/step
    if lot_size < symbol_info.volume_min:
        return 0.0 # Cannot trade less than minimum volume
    
    lot_size = math.floor(lot_size / symbol_info.volume_step) * symbol_info.volume_step
    
    if lot_size < symbol_info.volume_min: # After floor, it might go below min_volume
        lot_size = symbol_info.volume_min
    
    if lot_size > symbol_info.volume_max: # Check max volume
        lot_size = symbol_info.volume_max
    
    return round(lot_size, 2) # Round for typical forex lot precision

def send_order(symbol, order_type, lot, price, stop_loss_price, take_profit_price, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "deviation": 20, # Max price deviation in points
        "magic": MAGIC_NUMBER,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill
    }

    if stop_loss_price > 0:
        request["sl"] = stop_loss_price
    if take_profit_price > 0:
        request["tp"] = take_profit_price

    result = mt5.order_send(request)

    if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Order send failed for {comment}. Retcode: {result.retcode if result else 'N/A'}, Error: {result.comment if result else 'N/A'}")
        logging.error(f"Request: {request}")
        return None
    
    logging.info(f"Order sent successfully for {comment}. Position: {result.order}, Ticket: {result.deal}, Volume: {lot}")
    return result

def get_open_positions(symbol, order_type=None):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        logging.error(f"Failed to get positions for {symbol}. Error: {mt5.last_error()}")
        return []

    if order_type is None:
        return list(positions)

    filtered_positions = []
    for pos in positions:
        if (order_type == mt5.ORDER_TYPE_BUY and pos.type == mt5.POSITION_TYPE_BUY) or \
           (order_type == mt5.ORDER_TYPE_SELL and pos.type == mt5.POSITION_TYPE_SELL):
            filtered_positions.append(pos)
    return filtered_positions

def close_position(position):
    tick = mt5.symbol_info_tick(position.symbol)
    if tick is None:
        logging.error(f"Failed to get tick info for {position.symbol} to close position {position.ticket}.")
        return False

    price = tick.bid if position.type == mt5.POSITION_TYPE_BUY else tick.ask
    if price == 0:
        logging.error(f"Current price is zero for {position.symbol}. Cannot close position {position.ticket}.")
        return False

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": position.ticket,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": price,
        "deviation": 20,
        "magic": MAGIC_NUMBER,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }

    result = mt5.order_send(request)
    if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Failed to close position {position.ticket}. Retcode: {result.retcode if result else 'N/A'}, Error: {result.comment if result else 'N/A'}")
        return False
    logging.info(f"Position {position.ticket} closed successfully.")
    return True

def close_all_opposite_positions(symbol, current_trade_type):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        logging.error(f"Error retrieving positions for closure: {mt5.last_error()}")
        return

    for pos in positions:
        if (current_trade_type == mt5.ORDER_TYPE_BUY and pos.type == mt5.POSITION_TYPE_SELL) or \
           (current_trade_type == mt5.ORDER_TYPE_SELL and pos.type == mt5.POSITION_TYPE_BUY):
            logging.info(f"Closing opposite position {pos.ticket} ({'BUY' if pos.type == mt5.POSITION_TYPE_BUY else 'SELL'}) before opening {'BUY' if current_trade_type == mt5.ORDER_TYPE_BUY else 'SELL'}.")
            close_position(pos)

# --- Main Trading Logic ---

def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if not symbol_info:
        shutdown_mt5()
        return

    point = symbol_info.point

    while True:
        current_check_time = datetime.now()
        logging.info(f"--- {current_check_time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")

        # Fetch enough bars for EMA calculation + a few extra for robustness
        df = get_bars(SYMBOL, TIMEFRAME_MT5, 250)
        if df.empty or len(df) < 200:
            logging.warning(f"Not enough data to calculate EMA (need 200 bars, got {len(df)}). Waiting...")
            time.sleep(10)
            continue

        # --- Indicator Calculations ---
        df['EMA_200'] = ta.ema(df['close'], length=200)

        # Ensure EMA is calculated and not NaN for the last complete candle
        if df['EMA_200'].isnull().iloc[-1] or df['EMA_200'].isnull().iloc[-2]:
            logging.warning("EMA_200 is NaN for recent bars. Not enough historical data for full calculation. Waiting...")
            time.sleep(10)
            continue

        last_close = df['close'].iloc[-1] # Current candle's close price
        ema_200_value = df['EMA_200'].iloc[-1]

        buy_signal = False
        sell_signal = False

        # --- Entry Conditions (based on current price relative to EMA 200) ---
        if last_close > ema_200_value:
            buy_signal = True
            logging.info(f"Buy signal detected: Close ({last_close}) > EMA_200 ({ema_200_value})")
        
        elif last_close < ema_200_value:
            sell_signal = True
            logging.info(f"Sell signal detected: Close ({last_close}) < EMA_200 ({ema_200_value})")

        # --- Position Management and Order Execution ---
        current_tick = mt5.symbol_info_tick(SYMBOL)
        if current_tick is None or current_tick.ask == 0 or current_tick.bid == 0:
            logging.warning("Current tick prices are zero or tick info not available. Skipping order execution.")
            time.sleep(5)
            continue

        open_buy_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_BUY)
        open_sell_positions = get_open_positions(SYMBOL, mt5.ORDER_TYPE_SELL)
        total_open_positions = len(open_buy_positions) + len(open_sell_positions)

        # Prevent rapid re-entry for a specific signal type using cool-down
        time_since_last_buy = (datetime.now() - last_order_time.get('buy', datetime.min)).total_seconds()
        time_since_last_sell = (datetime.now() - last_order_time.get('sell', datetime.min)).total_seconds()

        if buy_signal:
            if not open_buy_positions and total_open_positions < MAX_POSITIONS and time_since_last_buy > ORDER_COOL_DOWN_SECONDS:
                close_all_opposite_positions(SYMBOL, mt5.ORDER_TYPE_BUY) # Close any existing sell positions
                lot = calculate_lot_size(symbol_info, STOP_LOSS_POINTS, RISK_PERCENT)
                if lot > 0:
                    sl_price = current_tick.ask - STOP_LOSS_POINTS * point
                    tp_price = current_tick.ask + TAKE_PROFIT_POINTS * point if TAKE_PROFIT_POINTS > 0 else 0
                    
                    send_order(SYMBOL, mt5.ORDER_TYPE_BUY, lot, current_tick.ask, sl_price, tp_price, "BUY_EMA_SIGNAL")
                    last_order_time['buy'] = datetime.now()
                else:
                    logging.warning("Calculated lot size is 0 for BUY signal. Order not sent.")
            elif open_buy_positions:
                logging.info("Already in a BUY position. No new BUY order.")
            elif total_open_positions >= MAX_POSITIONS:
                logging.info("Max positions reached. No new BUY order.")
            elif time_since_last_buy <= ORDER_COOL_DOWN_SECONDS:
                logging.info(f"Cool-down period for BUY still active ({time_since_last_buy:.0f}s / {ORDER_COOL_DOWN_SECONDS}s). No new BUY order.")

        elif sell_signal:
            if not open_sell_positions and total_open_positions < MAX_POSITIONS and time_since_last_sell > ORDER_COOL_DOWN_SECONDS:
                close_all_opposite_positions(SYMBOL, mt5.ORDER_TYPE_SELL) # Close any existing buy positions
                lot = calculate_lot_size(symbol_info, STOP_LOSS_POINTS, RISK_PERCENT)
                if lot > 0:
                    sl_price = current_tick.bid + STOP_LOSS_POINTS * point
                    tp_price = current_tick.bid - TAKE_PROFIT_POINTS * point if TAKE_PROFIT_POINTS > 0 else 0

                    send_order(SYMBOL, mt5.ORDER_TYPE_SELL, lot, current_tick.bid, sl_price, tp_price, "SELL_EMA_SIGNAL")
                    last_order_time['sell'] = datetime.now()
                else:
                    logging.warning("Calculated lot size is 0 for SELL signal. Order not sent.")
            elif open_sell_positions:
                logging.info("Already in a SELL position. No new SELL order.")
            elif total_open_positions >= MAX_POSITIONS:
                logging.info("Max positions reached. No new SELL order.")
            elif time_since_last_sell <= ORDER_COOL_DOWN_SECONDS:
                logging.info(f"Cool-down period for SELL still active ({time_since_last_sell:.0f}s / {ORDER_COOL_DOWN_SECONDS}s). No new SELL order.")
        else:
            logging.info("No valid BUY or SELL signal. Waiting...")

        time.sleep(30) # Wait for 30 seconds before next check

# --- Entry Point ---
if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        logging.info("Strategy stopped by user.")
    except Exception as e:
        logging.critical(f"An unhandled error occurred: {e}", exc_info=True)
    finally:
        shutdown_mt5()
