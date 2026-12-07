import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import datetime
import time
import pytz

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
EMA_PERIOD = 200
RISK_PERCENT = 1.0 # 1% risk per trade for lot calculation
MAGIC_NUMBER = 123456
DEVIATION = 10 # Slippage in points
MAX_HISTORY_CANDLES = EMA_PERIOD + 200 # Sufficient candles for EMA and initial history
REFRESH_RATE_SECONDS = 60 # Check for new candles every minute

# --- MT5 Timeframe Mapping ---
_timeframe_map = {
    mt5.TIMEFRAME_M1: "M1",
    mt5.TIMEFRAME_M5: "M5",
    mt5.TIMEFRAME_M15: "M15",
    mt5.TIMEFRAME_M30: "M30",
    mt5.TIMEFRAME_H1: "H1",
    mt5.TIMEFRAME_H4: "H4",
    mt5.TIMEFRAME_D1: "D1",
    mt5.TIMEFRAME_W1: "W1",
    mt5.TIMEFRAME_MN1: "MN1"
}

def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MetaTrader5: retcode={}".format(mt5.last_error()))
        return False
    print("MetaTrader5 initialized successfully.")
    # Set timezone to UTC
    timezone = pytz.timezone("Etc/UTC")
    mt5.set_current_prices_type(mt5.CURRENT_ASK_BID)
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MetaTrader5 shut down.")

def get_historical_data(symbol, timeframe, num_candles):
    utc_from = datetime.datetime.now(pytz.timezone("Etc/UTC")) - datetime.timedelta(days=num_candles * 2) # Fetch enough data
    rates = mt5.copy_rates_from(symbol, timeframe, utc_from, num_candles)
    if rates is None:
        print(f"Failed to get rates for {symbol}, {mt5.last_error()}")
        return pd.DataFrame()
    if not rates.size:
        print(f"No rates retrieved for {symbol}")
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df = df.set_index('time')
    return df.iloc[-num_candles:] # Ensure we have the exact number of candles

def calculate_indicators(df):
    if df.empty:
        return df
    df['EMA'] = ta.ema(df['close'], length=EMA_PERIOD)
    # Calculate ATR for conceptual SL for lot sizing
    df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=14)
    return df

def get_open_positions(magic_number):
    positions = mt5.positions_get(magic=magic_number)
    if positions is None:
        print(f"No positions found, error: {mt5.last_error()}")
        return []
    return list(positions)

def calculate_lot_size(symbol_info, account_info, risk_percent, conceptual_stop_loss_points):
    if conceptual_stop_loss_points <= 0:
        print("Warning: Conceptual Stop Loss is zero or negative. Cannot calculate risk-based lot size. Using a fixed minimal lot of 0.01.")
        return 0.01 # Fallback to a minimal lot

    balance = account_info.balance
    if balance <= 0:
        print("Error: Account balance is zero or negative.")
        return 0.01 # Fallback

    risk_amount = balance * (risk_percent / 100)

    # Get symbol properties
    point = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    tick_size = symbol_info.trade_tick_size

    # Calculate stop loss in monetary value per lot
    # For XAUUSD, point is 0.01 (cents), tick_size is usually 0.01. So 1 point = 0.01 USD. Or 1 tick = 0.01 USD.
    # Assume conceptual_stop_loss_points are actual points (e.g., 500 points for 5 USD loss on XAUUSD, if point is 0.01).
    # tick_value is value of 1 tick (0.01 USD) for a lot of 1.
    # so, loss_per_lot = conceptual_stop_loss_points * (tick_value / tick_size) * point (This calculation is tricky and broker dependent).
    # A safer approach for XAUUSD where 1 pip usually means 0.01 and 1 lot is 100 ounces:
    # conceptual_stop_loss_points is difference in price. For XAUUSD, 1.0 point often means $1 per 100 units.
    # If 1 lot is 100 units of XAUUSD, 1 point ($0.01) movement means $1 per lot.
    # So, conceptual_stop_loss_points * 0.01 * 100 = conceptual_stop_loss_points USD per lot.
    # For XAUUSD, usually 1 point = 0.01 USD. The point variable is 0.01 for XAUUSD. So movement of 1 point is 0.01 USD. 
    # So a 100 point SL means a $1 movement. If 1 lot is 100 units, then for 1 lot, a 100 point move is $100.
    # Correct calculation: value_per_point_per_lot = mt5.symbol_info_tick(SYMBOL).profit_mode (or similar) or trade_tick_value. For most forex pairs, it's point * contract_size. For XAUUSD, 1 lot = 100 units.
    # The actual point value is symbol_info.point. If SL is in points, the actual price difference is conceptual_stop_loss_points * point.
    # The value of 1 lot for this price difference is (conceptual_stop_loss_points * point) * symbol_info.volume_min / symbol_info.volume_step (this is for contract size related calc) or directly use symbol_info.trade_tick_value_profit
    
    # Simplified lot calculation using standard risk formula:
    # Lot = (Risk Amount) / (Stop Loss in Currency Units per Lot)
    # Stop Loss in Currency Units per Lot = (SL_Points * Point) * Contract_Size
    # For XAUUSD, contract size is usually 100. Point is 0.01
    # So, 1 point of SL = 0.01 USD price movement. For 1 lot (100 units), this is 0.01 * 100 = 1 USD per point.
    # Therefore, total loss per lot for conceptual_stop_loss_points = conceptual_stop_loss_points * 1 USD.

    # A more robust way using MT5's actual calculation methods or a close approximation:
    # Assuming 1 lot of XAUUSD is 100 units.
    # The value of one pip (or point) for 1 standard lot = symbol_info.trade_tick_value (e.g. 0.01 for XAUUSD)
    # Total value of SL in account currency per lot = conceptual_stop_loss_points * (symbol_info.trade_tick_value / symbol_info.trade_tick_size)
    # This is often simplified to: conceptual_stop_loss_points * symbol_info.point * symbol_info.volume_min (for contract size if base currency is quote currency). 
    # A simpler way for XAUUSD where 1 point = $0.01, and 1 lot = 100 units, so 1 point SL = $1 per lot.
    # So loss_per_lot_usd = conceptual_stop_loss_points / 100.0 * 100.0 = conceptual_stop_loss_points USD for 1 lot (e.g. 1 point SL = $1, 100 point SL = $100)
    # This is correct if `conceptual_stop_loss_points` refers to price difference (e.g. $10, which is 1000 points on XAUUSD).
    # If conceptual_stop_loss_points is given in standard points (e.g. 500 points for 5.00 price difference), then it's: 
    loss_per_lot_usd = conceptual_stop_loss_points * symbol_info.point * symbol_info.trade_contract_size
    if loss_per_lot_usd == 0: # Avoid division by zero
        print("Error: Calculated loss per lot is zero. Using a minimal lot.")
        return 0.01

    lot = risk_amount / loss_per_lot_usd

    # Adjust lot to MT5 symbol specifications
    min_lot = symbol_info.volume_min
    max_lot = symbol_info.volume_max
    step_lot = symbol_info.volume_step

    lot = round(lot / step_lot) * step_lot # Round to nearest step
    lot = max(min_lot, min(lot, max_lot)) # Clamp within min/max

    if lot < min_lot: # Ensure minimum lot is always met
        lot = min_lot

    print(f"Calculated lot size: {lot:.2f}")
    return lot

def send_order(symbol, order_type, lots, deviation, magic_number, price, sl=0.0, tp=0.0):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lots,
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "magic": magic_number,
        "comment": "EMA 200 Reversal",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    if sl > 0:
        request["sl"] = sl
    if tp > 0:
        request["tp"] = tp

    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_OK:
        print(f"Order send failed: {result.retcode}. {result.comment}")
        print(f"Request: {request}")
        if result.request:
            print(f"Request info: {result.request}")
        return False
    
    print(f"Order placed successfully! Type: {order_type_to_str(order_type)}, Lots: {lots}, Price: {price}")
    return True

def order_type_to_str(order_type):
    if order_type == mt5.ORDER_TYPE_BUY:
        return "BUY"
    elif order_type == mt5.ORDER_TYPE_SELL:
        return "SELL"
    return "UNKNOWN"

# --- Main Strategy Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"Failed to get symbol info for {SYMBOL}")
        shutdown_mt5()
        return
    if not symbol_info.visible:
        print(f"{SYMBOL} is not visible, trying to select it")
        if not mt5.symbol_select(SYMBOL, True):
            print(f"Failed to select {SYMBOL}, exiting.")
            shutdown_mt5()
            return
    
    print(f"Trading {SYMBOL} on {_timeframe_map.get(TIMEFRAME, TIMEFRAME)} timeframe")

    # Main loop
    while True:
        try:
            df = get_historical_data(SYMBOL, TIMEFRAME, MAX_HISTORY_CANDLES)
            if df.empty or len(df) < EMA_PERIOD + 1: # Need enough data for EMA calculation and current candle
                print(f"Not enough historical data for {SYMBOL}. Waiting...")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            df = calculate_indicators(df)
            
            current_close = df['close'].iloc[-1]
            current_ema = df['EMA'].iloc[-1]
            current_atr = df['ATR'].iloc[-1] # For conceptual SL calculation
            
            if pd.isna(current_ema) or pd.isna(current_atr):
                print(f"Not enough data to calculate EMA or ATR. Waiting...")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            buy_signal = current_close > current_ema
            sell_signal = current_close < current_ema

            positions = get_open_positions(MAGIC_NUMBER)
            has_buy_position = any(p.type == mt5.POSITION_TYPE_BUY for p in positions)
            has_sell_position = any(p.type == mt5.POSITION_TYPE_SELL for p in positions)

            account_info = mt5.account_info()
            if account_info is None:
                print(f"Failed to get account info: {mt5.last_error()}")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            # --- Lot Size Calculation ---
            # Conceptual Stop Loss for Lot Sizing: Use 2 * ATR of the last candle
            # ATR is in symbol's price units. Convert to points for lot calculation function.
            conceptual_sl_price_diff = current_atr * 2 
            # Convert price difference to points. For XAUUSD, point is 0.01. So, $1 difference is 100 points.
            conceptual_sl_points = int(conceptual_sl_price_diff / symbol_info.point) 
            
            lots = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, conceptual_sl_points)
            if lots <= 0:
                print("Calculated lot size is zero or invalid. Cannot place order. Waiting...")
                time.sleep(REFRESH_RATE_SECONDS)
                continue

            # --- Trading Logic ---
            if buy_signal:
                if has_sell_position:
                    print("Buy signal detected, but a SELL position is open. Closing SELL position...")
                    for pos in positions:
                        if pos.type == mt5.POSITION_TYPE_SELL:
                            mt5.ClosePosition(pos)
                    # Give some time for the position to close
                    time.sleep(5)
                    positions = get_open_positions(MAGIC_NUMBER) # Re-fetch positions
                    has_sell_position = any(p.type == mt5.POSITION_TYPE_SELL for p in positions)
                    if has_sell_position: # If still has sell position, wait for next cycle
                        print("Failed to close SELL position. Retrying next cycle.")
                        time.sleep(REFRESH_RATE_SECONDS)
                        continue

                if not has_buy_position:
                    print(f"BUY Signal: Close ({current_close:.2f}) > EMA ({current_ema:.2f}). Placing BUY order...")
                    current_ask = mt5.symbol_info_tick(SYMBOL).ask
                    send_order(SYMBOL, mt5.ORDER_TYPE_BUY, lots, DEVIATION, MAGIC_NUMBER, current_ask)
                else:
                    print("BUY signal, but a BUY position already exists. No action.")

            elif sell_signal:
                if has_buy_position:
                    print("SELL signal detected, but a BUY position is open. Closing BUY position...")
                    for pos in positions:
                        if pos.type == mt5.POSITION_TYPE_BUY:
                            mt5.ClosePosition(pos)
                    # Give some time for the position to close
                    time.sleep(5)
                    positions = get_open_positions(MAGIC_NUMBER) # Re-fetch positions
                    has_buy_position = any(p.type == mt5.POSITION_TYPE_BUY for p in positions)
                    if has_buy_position: # If still has buy position, wait for next cycle
                        print("Failed to close BUY position. Retrying next cycle.")
                        time.sleep(REFRESH_RATE_SECONDS)
                        continue

                if not has_sell_position:
                    print(f"SELL Signal: Close ({current_close:.2f}) < EMA ({current_ema:.2f}). Placing SELL order...")
                    current_bid = mt5.symbol_info_tick(SYMBOL).bid
                    send_order(SYMBOL, mt5.ORDER_TYPE_SELL, lots, DEVIATION, MAGIC_NUMBER, current_bid)
                else:
                    print("SELL signal, but a SELL position already exists. No action.")
            else:
                print("No clear BUY or SELL signal. Current Close not crossing EMA.")

        except Exception as e:
            print(f"An error occurred in the main loop: {e}")
        
        print(f"Waiting {REFRESH_RATE_SECONDS} seconds before next check...")
        time.sleep(REFRESH_RATE_SECONDS)

    shutdown_mt5()

if __name__ == "__main__":
    run_strategy()
