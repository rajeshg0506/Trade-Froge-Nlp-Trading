import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time
import math
import logging

# --- Configuration ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
EMA_PERIOD = 20
RISK_PERCENT = 1.0
STOP_LOSS_POINTS = 0  # As per strategy JSON, 0 means no fixed SL on order
TAKE_PROFIT_POINTS = 0 # As per strategy JSON, 0 means no fixed TP on order
MAGIC_NUMBER = 12345
DEVIATION = 10  # Slippage in points
REFRESH_RATE_SECONDS = 5

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        logging.error("Failed to initialize MT5: %s", mt5.last_error())
        return False
    terminal_info = mt5.terminal_info()
    if terminal_info:
        logging.info("MT5 Terminal connected: %s", terminal_info.name)
    else:
        logging.error("Failed to get MT5 terminal info.")
        mt5.shutdown()
        return False
    return True

# --- Helper Functions ---
def get_symbol_info(symbol):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        logging.error(f"Failed to get symbol info for {symbol}. Error: {mt5.last_error()}")
        return None
    if not symbol_info.visible:
        if not mt5.symbol_select(symbol, True):
            logging.error(f"Symbol {symbol} is not visible and failed to select it. Error: {mt5.last_error()}")
            return None
    
    info = {
        'point': symbol_info.point,
        'trade_tick_size': symbol_info.trade_tick_size,
        'trade_contract_size': symbol_info.trade_contract_size,
        'volume_min': symbol_info.volume_min,
        'volume_max': symbol_info.volume_max,
        'volume_step': symbol_info.volume_step,
        'currency_base': symbol_info.currency_base,
        'currency_profit': symbol_info.currency_profit,
        'digits': symbol_info.digits
    }
    return info

def calculate_lot_size(symbol_info, risk_percent, conceptual_stop_loss_points):
    # For XAUUSD, 1 lot = 100 oz. 1 point = $0.01. So, 1 lot * 1 point = $1.
    # Thus, a 100-point stop loss on 1 lot of XAUUSD would be $100.
    
    if conceptual_stop_loss_points <= 0:
        logging.warning("Conceptual Stop Loss points must be positive for risk-based lot calculation. Using a default 100 points for calculation if 0 provided.")
        conceptual_stop_loss_points = 100 # Default if 0 for calculation purposes
        
    account_info = mt5.account_info()
    if account_info is None:
        logging.error("Failed to get account info. Error: %s", mt5.last_error())
        return 0.0

    balance = account_info.balance
    risk_amount = balance * (risk_percent / 100.0)
    
    # Calculate the cost of 1 point movement for 1 standard lot
    # For XAUUSD, contract_size is 100, point is 0.01. So, cost_per_point_per_lot = 100 * 0.01 = 1 USD.
    cost_per_point_per_lot = symbol_info['trade_contract_size'] * symbol_info['point']
    
    if cost_per_point_per_lot == 0:
        logging.error("Cost per point per lot is zero, cannot calculate lot size.")
        return 0.0

    # Calculate the total risk (in account currency) for 1 standard lot given the conceptual stop loss
    risk_per_lot = conceptual_stop_loss_points * cost_per_point_per_lot
    
    if risk_per_lot <= 0:
        logging.error("Calculated risk per lot is zero or negative, cannot determine lot size.")
        return 0.0

    # Determine lot size based on allowed risk amount and risk per lot
    lot_size = risk_amount / risk_per_lot

    # Adjust lot size to be within allowed min/max/step
    lot_size = max(symbol_info['volume_min'], lot_size)
    lot_size = min(symbol_info['volume_max'], lot_size)
    lot_size = round(lot_size / symbol_info['volume_step']) * symbol_info['volume_step']

    logging.info(f"Calculated Lot Size: {lot_size:.2f} (Risk Amount: {risk_amount:.2f}, Risk per Lot: {risk_per_lot:.2f})")
    return lot_size

def get_historical_data(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        logging.error(f"Failed to get rates for {symbol}, {timeframe}. Error: {mt5.last_error()}")
        return None
    if len(rates) < EMA_PERIOD + 1: 
        logging.warning(f"Not enough historical data for {symbol}, {timeframe}. Needed at least {EMA_PERIOD+1} bars for EMA calculation, got {len(rates)}.")
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_indicators(df, ema_period):
    df['EMA'] = ta.ema(df['close'], length=ema_period)
    df.dropna(subset=['EMA'], inplace=True)
    return df

def get_current_positions(magic_number):
    positions = mt5.positions_get(symbol=SYMBOL)
    if positions is None:
        logging.error("Failed to get positions. Error: %s", mt5.last_error())
        return []
    
    strategy_positions = [
        pos for pos in positions 
        if pos.magic == magic_number and pos.symbol == SYMBOL
    ]
    return strategy_positions

def close_position(position_ticket):
    position = mt5.positions_get(ticket=position_ticket)
    if not position:
        logging.warning(f"Position {position_ticket} not found to close.")
        return False
    
    position = position[0] 
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": DEVIATION,
        "magic": MAGIC_NUMBER,
        "comment": "Close Position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, 
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Failed to close position {position_ticket}: {result.comment}, retcode={result.retcode}")
        return False
    else:
        logging.info(f"Position {position_ticket} successfully closed. Result: {result}")
        return True

def send_order(order_type, symbol_info, lot_size, price, sl, tp, deviation, magic_number, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": lot_size,
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "magic": magic_number,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK, 
    }
    
    # Only add SL/TP to the request if they are explicitly greater than 0
    if sl > 0:
        request["sl"] = price - sl * symbol_info['point'] if order_type == mt5.ORDER_TYPE_BUY else price + sl * symbol_info['point']
    if tp > 0:
        request["tp"] = price + tp * symbol_info['point'] if order_type == mt5.ORDER_TYPE_BUY else price - tp * symbol_info['point']

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Order failed for {comment} ({SYMBOL}, {lot_size} lots): {result.comment}, retcode={result.retcode}")
        result_dict = result._asdict()
        for field in result_dict:
            if field not in ['request']:
                logging.error(f"  {field}={result_dict[field]}")
        order_check_result = mt5.last_error()
        if order_check_result:
             logging.error(f"  MT5 Last Error: {order_check_result}")
        return None
    else:
        logging.info(f"Order successful for {comment} ({SYMBOL}, {lot_size} lots). Result: {result}")
        return result

# --- Main Trading Loop ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = get_symbol_info(SYMBOL)
    if symbol_info is None:
        mt5.shutdown()
        return

    while True:
        try:
            df = get_historical_data(SYMBOL, TIMEFRAME, EMA_PERIOD + 5) 
            if df is None or df.empty:
                logging.warning("No sufficient data to process. Retrying in %d seconds.", REFRESH_RATE_SECONDS)
                time.sleep(REFRESH_RATE_SECONDS)
                continue
            
            df = calculate_indicators(df, EMA_PERIOD)
            
            if df.empty:
                logging.warning("Not enough data after indicator calculation. Retrying in %d seconds.", REFRESH_RATE_SECONDS)
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            last_close = df['close'].iloc[-1]
            last_ema = df['EMA'].iloc[-1]
            
            logging.info(f"Current Close: {last_close:.{symbol_info['digits']}f}, EMA({EMA_PERIOD}): {last_ema:.{symbol_info['digits']}f}")

            current_positions = get_current_positions(MAGIC_NUMBER)
            has_buy_position = any(pos.type == mt5.ORDER_TYPE_BUY for pos in current_positions)
            has_sell_position = any(pos.type == mt5.ORDER_TYPE_SELL for pos in current_positions)

            tick = mt5.symbol_info_tick(SYMBOL)
            if tick is None:
                logging.error(f"Failed to get tick info for {SYMBOL}. Error: {mt5.last_error()}")
                time.sleep(REFRESH_RATE_SECONDS)
                continue
            
            buy_price = tick.ask
            sell_price = tick.bid

            # --- Lot size calculation ---
            # If strategy specifies risk_percent but STOP_LOSS_POINTS is 0, 
            # a conceptual_sl_for_lot_calc is used to determine lot size based on risk.
            # The actual order will still be sent with STOP_LOSS_POINTS=0 as per strategy JSON.
            conceptual_sl_for_lot_calc = STOP_LOSS_POINTS
            if conceptual_sl_for_lot_calc <= 0:
                conceptual_sl_for_lot_calc = 100 # Default to 100 points for calculation if not specified
                logging.debug("Using conceptual SL of %d points for lot size calculation as no fixed SL is defined in strategy.", conceptual_sl_for_lot_calc)
            
            lot_size = calculate_lot_size(symbol_info, RISK_PERCENT, conceptual_sl_for_lot_calc)
            if lot_size <= 0:
                logging.error("Calculated lot size is zero or negative. Cannot place orders.")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            # --- Entry/Exit Logic ---
            buy_signal = last_close > last_ema
            sell_signal = last_close < last_ema

            # Manage existing positions: Close opposite position on reverse signal
            if has_buy_position and sell_signal:
                logging.info("Sell signal detected while holding BUY position. Closing BUY positions.")
                for pos in current_positions:
                    if pos.type == mt5.ORDER_TYPE_BUY:
                        close_position(pos.ticket)
                has_buy_position = False 

            if has_sell_position and buy_signal:
                logging.info("Buy signal detected while holding SELL position. Closing SELL positions.")
                for pos in current_positions:
                    if pos.type == mt5.ORDER_TYPE_SELL:
                        close_position(pos.ticket)
                has_sell_position = False 
            
            # Execute new trades if no conflicting positions exist
            if buy_signal and not has_buy_position:
                logging.info(f"BUY signal confirmed. Placing BUY order for {SYMBOL} at {buy_price} with {lot_size} lots.")
                send_order(mt5.ORDER_TYPE_BUY, symbol_info, lot_size, buy_price, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS, DEVIATION, MAGIC_NUMBER, "BUY EMA Crossover")
                
            elif sell_signal and not has_sell_position:
                logging.info(f"SELL signal confirmed. Placing SELL order for {SYMBOL} at {sell_price} with {lot_size} lots.")
                send_order(mt5.ORDER_TYPE_SELL, symbol_info, lot_size, sell_price, STOP_LOSS_POINTS, TAKE_PROFIT_POINTS, DEVIATION, MAGIC_NUMBER, "SELL EMA Crossover")
            
            time.sleep(REFRESH_RATE_SECONDS)

        except Exception as e:
            logging.error(f"An unexpected error occurred: {e}", exc_info=True)
            time.sleep(REFRESH_RATE_SECONDS) 

    mt5.shutdown()

if __name__ == "__main__":
    run_strategy()
