import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import datetime
import time
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME_MT5 = mt5.TIMEFRAME_D1
TIMEFRAME_SECONDS = 86400  # 1 Day in seconds for sleep interval
RISK_PERCENT = 1.0
STOP_LOSS_POINTS = 300  # in points
TAKE_PROFIT_POINTS = 0  # 0 means no TP

# Indicator parameters
EMA_PERIOD = 20

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        logging.error("MT5 initialization failed.")
        return False
    logging.info("MT5 initialized successfully.")
    return True

def shutdown_mt5():
    mt5.shutdown()
    logging.info("MT5 shutdown.")

# --- Helper Functions ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        logging.error(f"Failed to get symbol info for {symbol}")
        return None
    if not symbol_info.visible:
        logging.info(f"Symbol {symbol} is not visible, trying to select it.")
        if not mt5.symbol_select(symbol, True):
            logging.error(f"Failed to select {symbol}")
            return None
        symbol_info = mt5.symbol_info(symbol) # Re-get info after selecting
        if symbol_info is None:
            logging.error(f"Still failed to get symbol info for {symbol} after selection.")
            return None
    return symbol_info

def calculate_lot_size(symbol_info, stop_loss_points, risk_percent):
    account_info = mt5.account_info()
    if account_info is None:
        logging.error("Failed to get account info.")
        return 0.0

    balance = account_info.balance
    if balance <= 0:
        logging.error("Account balance is zero or negative.")
        return 0.0

    if stop_loss_points <= 0:
        logging.warning("Stop loss points is zero or negative, cannot calculate lot size.")
        return 0.0

    risk_amount = (balance * risk_percent) / 100
    point = symbol_info.point
    contract_size = symbol_info.trade_contract_size
    
    # Calculate value of one point for 1 lot
    # For XAUUSD, 1 lot = 100 ounces. Point value is per 1 ounce movement.
    # So for 1 lot, the value of 1 point movement is point * contract_size
    if contract_size == 0: # Avoid division by zero, though unlikely for XAUUSD
        logging.error("Contract size is zero.")
        return 0.0
        
    loss_per_lot = stop_loss_points * point * contract_size

    if loss_per_lot == 0:
        logging.error("Loss per lot is zero, cannot calculate lot size.")
        return 0.0

    calculated_lot = risk_amount / loss_per_lot

    # Adjust lot size based on symbol's volume restrictions
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    lot = round(calculated_lot / volume_step) * volume_step

    if lot < min_volume:
        lot = min_volume
    elif lot > max_volume:
        lot = max_volume

    if lot <= 0:
        logging.warning("Calculated lot size is zero or negative. Setting to minimum volume.")
        lot = min_volume

    return lot

def get_historical_data(symbol, timeframe, bars_count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars_count)
    if rates is None:
        logging.error(f"Failed to get historical data for {symbol}, error code: {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) < EMA_PERIOD + 1:
        logging.warning(f"Not enough data for calculations. Need at least {EMA_PERIOD + 1} bars, got {len(rates)}.")
        return pd.DataFrame()

    data = pd.DataFrame(rates)
    data['time'] = pd.to_datetime(data['time'], unit='s')
    data = data.set_index('time')
    return data

def calculate_indicators(data, ema_period):
    data['EMA'] = ta.ema(data['close'], length=ema_period)
    return data

def get_open_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        logging.error(f"Failed to get positions for {symbol}, error code: {mt5.last_error()}")
        return []
    return list(positions)

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": position.ticket,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": 20,
        "magic": 202404,
        "comment": "Close opposite position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Failed to close position {position.ticket}: {result.comment}, retcode: {result.retcode}")
        if result.request:
            logging.error(f"Request details: {result.request}")
        if result.deal:
            logging.error(f"Deal details: {result.deal}")
    else:
        logging.info(f"Position {position.ticket} closed successfully.")

def send_order(symbol_info, order_type, lot, sl_points, tp_points):
    symbol = symbol_info.name
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        logging.error(f"Failed to get tick info for {symbol}")
        return None

    price = tick.ask if order_type == mt5.ORDER_TYPE_BUY else tick.bid
    current_bid = tick.bid
    current_ask = tick.ask

    deviation = 20
    magic = 202404

    # Calculate SL/TP prices
    sl_price = 0.0
    if sl_points > 0:
        if order_type == mt5.ORDER_TYPE_BUY:
            sl_price = current_bid - sl_points * symbol_info.point
        else: # Sell
            sl_price = current_bid + sl_points * symbol_info.point
    
    tp_price = 0.0
    if tp_points > 0:
        if order_type == mt5.ORDER_TYPE_BUY:
            tp_price = current_ask + tp_points * symbol_info.point
        else: # Sell
            tp_price = current_ask - tp_points * symbol_info.point

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "sl": sl_price,
        "tp": tp_price,
        "magic": magic,
        "comment": "TradeForge Strategy",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }

    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Order failed: {result.comment}, retcode: {result.retcode}")
        if result.request:
            logging.error(f"Request details: {result.request}")
        if result.deal:
            logging.error(f"Deal details: {result.deal}")
        return None
    else:
        logging.info(f"Order placed successfully: {order_type} {lot} {symbol} @ {price}, SL: {sl_price}, TP: {tp_price}. Ticket: {result.order}")
        return result


# --- Main Trading Logic ---
def run_trading_bot():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        shutdown_mt5()
        return

    last_candle_time = datetime.datetime.now()

    while True:
        try:
            current_time = datetime.datetime.now()
            # Only run logic if a new candle has formed (based on timeframe)
            if (current_time - last_candle_time).total_seconds() < TIMEFRAME_SECONDS and last_candle_time != datetime.datetime.now():
                time.sleep(1)  # Wait a bit if not yet a new candle
                continue

            # Update last_candle_time to ensure logic runs only on new candles
            # This approximation works for higher timeframes but can be made more precise.
            # For D1, running once a day is sufficient.
            if TIMEFRAME_MT5 == mt5.TIMEFRAME_D1 and current_time.day == last_candle_time.day:
                time.sleep(3600) # Sleep for an hour and check again
                continue
            last_candle_time = current_time
            logging.info(f"Processing new candle for {SYMBOL} at {current_time}")

            # 1. Get data and calculate indicators
            bars_needed = EMA_PERIOD + 10  # Get enough bars for EMA calculation and buffer
            data = get_historical_data(SYMBOL, TIMEFRAME_MT5, bars_needed)
            if data.empty or data['EMA'].isnull().all():
                logging.warning(f"Insufficient or invalid data for {SYMBOL}. Retrying...")
                time.sleep(300) # Wait 5 minutes before retrying
                continue

            data = calculate_indicators(data, EMA_PERIOD)

            latest_close = data['close'].iloc[-1]
            latest_ema = data['EMA'].iloc[-1]

            if pd.isna(latest_ema):
                logging.warning("EMA value is NaN, waiting for more data...")
                time.sleep(60) # Wait a minute
                continue

            buy_signal = latest_close > latest_ema
            sell_signal = latest_close < latest_ema

            logging.info(f"Current Close: {latest_close:.5f}, EMA({EMA_PERIOD}): {latest_ema:.5f}")
            if buy_signal:
                logging.info("BUY SIGNAL detected.")
            elif sell_signal:
                logging.info("SELL SIGNAL detected.")
            else:
                logging.info("NO SIGNAL detected.")

            # 2. Position Management
            current_positions = get_open_positions(SYMBOL)
            has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in current_positions)
            has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in current_positions)

            lot_size = calculate_lot_size(symbol_info, STOP_LOSS_POINTS, RISK_PERCENT)
            if lot_size <= 0:
                logging.error("Calculated lot size is zero or negative. Cannot place orders.")
                time.sleep(300)
                continue
            
            # Convert stop loss and take profit points to prices for order_send
            tick_info = mt5.symbol_info_tick(SYMBOL)
            if tick_info is None:
                logging.error(f"Failed to get tick info for {SYMBOL}")
                time.sleep(60)
                continue
            
            current_bid = tick_info.bid
            current_ask = tick_info.ask

            # Entry Logic
            if buy_signal:
                if has_sell_position:
                    logging.info("Closing SELL position before opening BUY.")
                    for pos in current_positions:
                        if pos.type == mt5.ORDER_TYPE_SELL:
                            close_position(pos)
                if not has_buy_position:
                    logging.info(f"Attempting to open BUY position with {lot_size} lots.")
                    send_order(symbol_info, mt5.ORDER_TYPE_BUY, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                else:
                    logging.info("Already have a BUY position. No new trade.")

            elif sell_signal:
                if has_buy_position:
                    logging.info("Closing BUY position before opening SELL.")
                    for pos in current_positions:
                        if pos.type == mt5.ORDER_TYPE_BUY:
                            close_position(pos)
                if not has_sell_position:
                    logging.info(f"Attempting to open SELL position with {lot_size} lots.")
                    send_order(symbol_info, mt5.ORDER_TYPE_SELL, lot_size, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS)
                else:
                    logging.info("Already have a SELL position. No new trade.")
            
            # Sleep for timeframe duration, or check more frequently for 1D
            # For 1D, we check once a day, so a longer sleep is appropriate.
            if TIMEFRAME_MT5 == mt5.TIMEFRAME_D1:
                logging.info("Sleeping for 1 hour for D1 timeframe check...")
                time.sleep(3600) # Sleep for 1 hour, then re-check time to ensure new day
            else:
                logging.info(f"Sleeping for {TIMEFRAME_SECONDS} seconds.")
                time.sleep(TIMEFRAME_SECONDS)

        except Exception as e:
            logging.exception(f"An error occurred in main loop: {e}")
            time.sleep(60) # Wait a minute before retrying


# --- Entry Point ---
if __name__ == "__main__":
    try:
        run_trading_bot()
    except KeyboardInterrupt:
        logging.info("Trading bot stopped by user.")
    finally:
        shutdown_mt5()
