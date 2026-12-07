import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import time
from datetime import datetime
import logging

# --- Configure Logging ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1 # D1 for 1 day
EMA_PERIOD = 200
RISK_PERCENT = 1.0 # 1% of balance
STOP_LOSS_POINTS = 300 # 300 points stop loss (e.g., 30 pips for 5-digit broker)
TAKE_PROFIT_POINTS = 0 # 0 for no fixed take profit
MAGIC_NUMBER = 12345
DEVIATION = 20 # Slippage in points

def initialize_mt5():
    """Initializes MetaTrader 5 connection."""
    if not mt5.initialize():
        logging.error(f"mt5.initialize() failed, error code: {mt5.last_error()}")
        return False
    # Check connection status
    if not mt5.terminal_info().connected:
        logging.error("MetaTrader 5 terminal not connected.")
        mt5.shutdown()
        return False
    logging.info("MetaTrader 5 initialized and connected.")
    return True

def get_symbol_info(symbol):
    """Retrieves symbol information."""
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        logging.error(f"Failed to get symbol info for {symbol}")
        mt5.shutdown()
        return None
    if not symbol_info.visible:
        logging.info(f"{symbol} is not visible, trying to select it")
        if not mt5.symbol_select(symbol, True):
            logging.error(f"mt5.symbol_select({symbol}, True) failed, error code: {mt5.last_error()}")
            mt5.shutdown()
            return None
    logging.info(f"Symbol {symbol} info retrieved successfully.")
    return symbol_info

def get_account_info():
    """Retrieves account information."""
    account_info = mt5.account_info()
    if account_info is None:
        logging.error(f"Failed to get account info, error code: {mt5.last_error()}")
        return None
    return account_info

def get_historical_data(symbol, timeframe, count):
    """Fetches historical OHLCV data."""
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        logging.error(f"Failed to get rates for {symbol}, {timeframe}, error code: {mt5.last_error()}")
        return None
    if len(rates) < count:
        logging.warning(f"Insufficient historical data for {symbol}. Got {len(rates)} candles, need {count}.")
        return None
    rates_frame = pd.DataFrame(rates)
    rates_frame['time'] = pd.to_datetime(rates_frame['time'], unit='s')
    rates_frame.set_index('time', inplace=True)
    return rates_frame

def calculate_indicators(data, ema_period):
    """Calculates EMA indicator."""
    data['EMA'] = ta.ema(data['close'], length=ema_period)
    return data

def get_current_positions(magic_number):
    """Retrieves current open positions for the strategy's magic number."""
    positions = mt5.positions_get(symbol=SYMBOL)
    if positions is None:
        logging.error(f"Failed to get positions, error code: {mt5.last_error()}")
        return [], []
    
    buy_positions = [pos for pos in positions if pos.type == mt5.ORDER_TYPE_BUY and pos.magic == magic_number]
    sell_positions = [pos for pos in positions if pos.type == mt5.ORDER_TYPE_SELL and pos.magic == magic_number]
    
    return buy_positions, sell_positions

def calculate_lot_size(symbol_info, account_info, risk_percent, stop_loss_points, current_price):
    """Calculates optimal lot size based on risk percentage."""
    if symbol_info is None or account_info is None:
        logging.error("Cannot calculate lot size: symbol_info or account_info is missing.")
        return 0.0
    
    balance = account_info.balance
    risk_amount = balance * (risk_percent / 100)
    
    if STOP_LOSS_POINTS == 0:
        logging.warning("Stop loss points set to 0, lot size calculation will be arbitrary or risk will be uncontrolled. Using minimum volume.")
        return symbol_info.volume_min

    # For XAUUSD, symbol_info.point is typically 0.01, trade_contract_size is 100 (for 1 lot)
    # Value of 1 point for 1 lot (e.g., 100 oz for XAUUSD) = symbol_info.point * symbol_info.trade_contract_size
    value_per_point_per_lot = symbol_info.point * symbol_info.trade_contract_size
    loss_per_lot_at_sl = STOP_LOSS_POINTS * value_per_point_per_lot

    if loss_per_lot_at_sl <= 0:
        logging.error("Calculated loss per lot is zero or negative. Cannot determine lot size safely. Returning 0.")
        return 0.0

    calculated_lot = risk_amount / loss_per_lot_at_sl

    # Adjust lot size to be within allowed min/max/step
    lot = max(symbol_info.volume_min, round(calculated_lot / symbol_info.volume_step) * symbol_info.volume_step)
    lot = min(lot, symbol_info.volume_max)
    
    if lot < symbol_info.volume_min:
        logging.warning(f"Calculated lot {lot} is less than minimum volume {symbol_info.volume_min}. Using minimum volume.")
        lot = symbol_info.volume_min
    
    logging.info(f"Calculated lot size: {lot} (Risk: {risk_amount:.2f}, Balance: {balance:.2f})")
    return lot

def send_order(order_type, symbol_info, lot_size, sl_price, tp_price):
    """Sends a buy or sell order."""
    price = mt5.symbol_info_tick(symbol_info.name).ask if order_type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(symbol_info.name).bid
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol_info.name,
        "volume": lot_size,
        "type": order_type,
        "price": price,
        "deviation": DEVIATION,
        "magic": MAGIC_NUMBER,
        "comment": "TradeForge AI",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, # Or mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN if FOK fails
    }

    if sl_price > 0:
        request["sl"] = sl_price
    if tp_price > 0:
        request["tp"] = tp_price

    logging.info(f"Sending {'BUY' if order_type == mt5.ORDER_TYPE_BUY else 'SELL'} order for {lot_size} lots at {price:.5f} SL:{sl_price:.5f} TP:{tp_price:.5f}")
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Order failed: {result.comment}, retcode={result.retcode}")
        logging.error(f"Request: {request}")
        if result.request:
            logging.error(f"Order request info: {result.request}")
    else:
        logging.info(f"Order successful: {result.comment}, Ticket: {result.order}")
    return result

def close_position(position):
    """Closes an individual position."""
    if position.type == mt5.ORDER_TYPE_BUY:
        close_price = mt5.symbol_info_tick(position.symbol).bid
        order_type = mt5.ORDER_TYPE_SELL
    else: # position.type == mt5.ORDER_TYPE_SELL
        close_price = mt5.symbol_info_tick(position.symbol).ask
        order_type = mt5.ORDER_TYPE_BUY

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": order_type,
        "position": position.ticket,
        "price": close_price,
        "deviation": DEVIATION,
        "magic": MAGIC_NUMBER,
        "comment": "Close TradeForge AI",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, # Or mt5.ORDER_FILLING_IOC
    }
    
    logging.info(f"Closing position {position.ticket} ({'BUY' if position.type == mt5.ORDER_TYPE_BUY else 'SELL'}) at {close_price:.5f}")
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Position close failed: {result.comment}, retcode={result.retcode}")
        logging.error(f"Request: {request}")
    else:
        logging.info(f"Position {position.ticket} closed successfully: {result.comment}")
    return result

def main_strategy_loop():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        mt5.shutdown()
        return

    account_info = get_account_info()
    if account_info is None:
        mt5.shutdown()
        return

    # To calculate EMA(200), we need at least 200 candles + a buffer for warm-up
    required_candles = EMA_PERIOD + 10 # Adding a buffer

    while True:
        try:
            current_time = datetime.now()
            logging.info(f"--- Checking signals at {current_time.strftime('%Y-%m-%d %H:%M:%S')} ---")

            rates_frame = get_historical_data(SYMBOL, TIMEFRAME, required_candles)
            if rates_frame is None or len(rates_frame) <= EMA_PERIOD:
                logging.warning("Not enough data to calculate indicators. Waiting...")
                time.sleep(60) # Wait for 1 minute
                continue
            
            rates_frame = calculate_indicators(rates_frame, EMA_PERIOD)
            
            latest_close = rates_frame['close'].iloc[-1]
            latest_ema = rates_frame['EMA'].iloc[-1]

            if pd.isna(latest_ema):
                logging.warning(f"EMA not calculated for the latest bar. Not enough data or calculation error. Waiting...")
                time.sleep(60)
                continue

            buy_signal = latest_close > latest_ema
            sell_signal = latest_close < latest_ema

            logging.info(f"Current Close: {latest_close:.5f}, EMA({EMA_PERIOD}): {latest_ema:.5f}")
            logging.info(f"Buy Signal: {buy_signal}, Sell Signal: {sell_signal}")

            buy_positions, sell_positions = get_current_positions(MAGIC_NUMBER)
            has_buy_position = bool(buy_positions)
            has_sell_position = bool(sell_positions)

            # --- Trading Logic ---
            if buy_signal:
                if has_sell_position:
                    logging.info("Buy signal detected, but a SELL position exists. Closing SELL position first.")
                    for pos in sell_positions:
                        close_position(pos)
                    time.sleep(1) # Give MT5 time to process
                    buy_positions, sell_positions = get_current_positions(MAGIC_NUMBER)
                    has_sell_position = bool(sell_positions)
                    if has_sell_position: 
                        logging.warning("Failed to close all SELL positions. Skipping new BUY order.")
                        time.sleep(60)
                        continue
                
                if not has_buy_position:
                    logging.info("Executing BUY order.")
                    lot_size = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, STOP_LOSS_POINTS, latest_close)
                    if lot_size > 0:
                        current_tick = mt5.symbol_info_tick(SYMBOL)
                        if current_tick is None:
                            logging.error(f"Failed to get current tick for {SYMBOL}")
                            time.sleep(60)
                            continue
                        
                        buy_price = current_tick.ask
                        sl_price = buy_price - STOP_LOSS_POINTS * symbol_info.point
                        tp_price = 0.0
                        if TAKE_PROFIT_POINTS > 0:
                            tp_price = buy_price + TAKE_PROFIT_POINTS * symbol_info.point
                        
                        send_order(mt5.ORDER_TYPE_BUY, symbol_info, lot_size, sl_price, tp_price)
                        time.sleep(5) # Wait a bit after sending order
                else:
                    logging.info("Buy signal detected, but a BUY position already exists. No action.")

            elif sell_signal:
                if has_buy_position:
                    logging.info("Sell signal detected, but a BUY position exists. Closing BUY position first.")
                    for pos in buy_positions:
                        close_position(pos)
                    time.sleep(1) # Give MT5 time to process
                    buy_positions, sell_positions = get_current_positions(MAGIC_NUMBER)
                    has_buy_position = bool(buy_positions)
                    if has_buy_position: 
                        logging.warning("Failed to close all BUY positions. Skipping new SELL order.")
                        time.sleep(60)
                        continue

                if not has_sell_position:
                    logging.info("Executing SELL order.")
                    lot_size = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, STOP_LOSS_POINTS, latest_close)
                    if lot_size > 0:
                        current_tick = mt5.symbol_info_tick(SYMBOL)
                        if current_tick is None:
                            logging.error(f"Failed to get current tick for {SYMBOL}")
                            time.sleep(60)
                            continue
                        
                        sell_price = current_tick.bid
                        sl_price = sell_price + STOP_LOSS_POINTS * symbol_info.point
                        tp_price = 0.0
                        if TAKE_PROFIT_POINTS > 0:
                            tp_price = sell_price - TAKE_PROFIT_POINTS * symbol_info.point

                        send_order(mt5.ORDER_TYPE_SELL, symbol_info, lot_size, sl_price, tp_price)
                        time.sleep(5) # Wait a bit after sending order
                else:
                    logging.info("Sell signal detected, but a SELL position already exists. No action.")
            else:
                logging.info("No clear buy or sell signal. Waiting...")

            # Sleep for a longer period for D1 timeframe (5 minutes)
            time.sleep(300)

        except Exception as e:
            logging.error(f"An error occurred in the main loop: {e}", exc_info=True)
            time.sleep(60) # Wait a minute before retrying

    mt5.shutdown()

if __name__ == "__main__":
    main_strategy_loop()
