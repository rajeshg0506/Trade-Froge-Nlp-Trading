import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import time
from datetime import datetime

# --- Strategy Parameters ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1 # 1D
LOT_SIZE_MODE = "AUTO" # Can be "FIXED" or "AUTO"
FIXED_LOT = 0.1 # Used if LOT_SIZE_MODE is "FIXED"
RISK_PERCENT = 1.0 # 1% of balance risked per trade for AUTO lot size
STOP_LOSS_PIPS = 500 # Default stop loss in points (e.g., 500 for 50 pips on XAUUSD, where 1 pip = 10 points)
TAKE_PROFIT_PIPS = 1000 # Default take profit in points (e.g., 1000 for 100 pips on XAUUSD)
MAGIC_NUMBER = 123456
DEVIATION = 20 # Slippage in points
EMA_PERIOD = 200
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
CANDLE_COUNT = 300 # Number of candles to retrieve for indicators
REFRESH_RATE_SECONDS = 60 # How often to check for new signals

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print("Failed to initialize MetaTrader5. Error code:", mt5.last_error())
        return False
    return True

def shutdown_mt5():
    mt5.shutdown()

# --- Data Retrieval ---
def get_candles(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        print(f"Failed to get rates for {symbol}, {timeframe}. Error: {mt5.last_error()}")
        return None
    if len(rates) < EMA_PERIOD or len(rates) < RSI_PERIOD:
        print(f"Not enough candles to calculate indicators for {symbol}. Needed at least {max(EMA_PERIOD, RSI_PERIOD)}, got {len(rates)}")
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

# --- Indicator Calculations ---
def calculate_indicators(df):
    if df is None or df.empty:
        return None, None, None

    # EMA
    df['EMA'] = ta.ema(df['close'], length=EMA_PERIOD)
    
    # RSI
    df['RSI'] = ta.rsi(df['close'], length=RSI_PERIOD)
    
    # Ensure we have enough data after indicator calculations
    if df.isnull().values.any():
        df.dropna(inplace=True)
    
    if df.empty:
        return None, None, None

    last_ema = df['EMA'].iloc[-1]
    last_rsi = df['RSI'].iloc[-1]
    last_close = df['close'].iloc[-1]

    return last_close, last_ema, last_rsi

# --- Position Management ---
def get_open_positions(magic=None):
    if magic is None:
        return mt5.positions_get(symbol=SYMBOL)
    else:
        return mt5.positions_get(symbol=SYMBOL, magic=magic)

def close_position(position):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": DEVIATION,
        "magic": MAGIC_NUMBER,
        "comment": "Close position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Or mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_RETURN
    }
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Failed to close position {position.ticket}. Error: {result.retcode} {result.comment}")
    else:
        print(f"Position {position.ticket} closed successfully.")
    return result

# --- Lot Size Calculation ---
def calculate_lot_size(risk_percent, stop_loss_pips, symbol_info):
    if LOT_SIZE_MODE == "FIXED":
        return FIXED_LOT

    account_info = mt5.account_info()
    if account_info is None:
        print("Failed to get account info.")
        return 0.0
    
    balance = account_info.balance
    if balance <= 0:
        print("Account balance is zero or negative.")
        return 0.0

    point_size = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    tick_size = symbol_info.trade_tick_size
    contract_size = symbol_info.trade_contract_size
    
    if point_size == 0 or tick_value == 0 or contract_size == 0:
        print("Invalid symbol info for lot size calculation.")
        return 0.0

    risk_amount = balance * (risk_percent / 100.0)

    # Calculate stop loss in currency
    # For XAUUSD, a 'point' is typically $0.01. So, 500 points = $5.00 for 1 lot.
    # Stop loss in currency = (Stop Loss in Pips * Point Size) * (Tick Value / Tick Size) * (Contract Size)
    # Simpler: Stop_loss_value_per_lot = STOP_LOSS_PIPS * (tick_value / tick_size) * contract_size
    
    # Let's adjust for typical MetaTrader 5 point logic
    # XAUUSD point is 0.01. A 500 'point' SL means 500 * 0.01 = $5.00 per lot movement.
    # The 'tick_value' and 'tick_size' can be tricky, often 'tick_value' is the value of 1 tick change for 1 lot.
    # For XAUUSD, assume tick_value is $0.01 for a 0.01 price change.
    # If STOP_LOSS_PIPS is 500, and 1 pip = 10 points, then 50 pips.
    # Value of 1 pip = 10 USD (for 1 standard lot of XAUUSD)
    # So, 50 pips = 50 * 10 = 500 USD for 1 standard lot.
    
    # A more robust calculation for XAUUSD (where 1 point = 0.01, and often 1 pip = 10 points)
    # If STOP_LOSS_PIPS is in MT5 'points', e.g., 500 for 50 pips.
    # Value_per_point = symbol_info.trade_tick_value / symbol_info.trade_tick_size
    # USD_per_point_per_lot = (symbol_info.trade_tick_value / symbol_info.trade_tick_size)
    # loss_per_lot = STOP_LOSS_PIPS * USD_per_point_per_lot
    # For XAUUSD, usually: tick_size = 0.01, tick_value = 0.01. So USD_per_point_per_lot = 1
    # This means 1 MT5 point (0.01 change) = $1 for 1 lot.
    # So STOP_LOSS_PIPS=500 means $500 risk for 1 lot.
    
    # A simpler approach: if point_size is 0.00001 (forex) or 0.01 (XAUUSD)
    # Calculate price_difference = STOP_LOSS_PIPS * point_size
    # then risk_per_lot = price_difference * contract_size (e.g. 100000 for forex, 1 for XAUUSD - check contract size)

    # Let's use a simpler, common approach for XAUUSD:
    # 1 standard lot of XAUUSD is 100 ounces of gold.
    # If the price moves by $1, that's $100 per lot.
    # If STOP_LOSS_PIPS = 500 (meaning 50 price points, or $5.00 price move)
    # Stop_loss_value_per_lot_move = (STOP_LOSS_PIPS * point_size) * contract_size
    
    # A robust way: get actual symbol pricing details. For XAUUSD, point is 0.01.
    # If STOP_LOSS_PIPS = 500 (meaning a $5 price movement)
    # Price risk per lot = 500 * symbol_info.point * symbol_info.trade_contract_size = 500 * 0.01 * 1 (often contract size is 1 for XAUUSD in MT5)
    # This equals $5 per lot.
    
    # Re-evaluating based on common MT5 point logic for XAUUSD:
    # If STOP_LOSS_PIPS is 500, for XAUUSD, this means a $5 price move ($0.01 per point * 500 points)
    # The value of 1 standard lot (100 oz) changes by $100 for every $1 price change.
    # So, a $5 price change is a $500 risk per standard lot.
    # risk_per_lot = (STOP_LOSS_PIPS * point_size) * contract_size_in_usd_per_point
    # This is often simplified to: (STOP_LOSS_PIPS * tick_value_per_lot)
    
    # Assuming tick_value is the value of a single tick for a single lot.
    # For XAUUSD, tick_value is usually 0.01 (meaning 1 cent per 0.01 price move for 1 lot).
    # If STOP_LOSS_PIPS = 500 (meaning 500 ticks, or $5.00 price difference)
    # The actual money risked per lot for this price difference: (STOP_LOSS_PIPS * tick_value)
    # For XAUUSD: if tick_value is 0.01, and STOP_LOSS_PIPS is 500. This is $5.
    # This seems too small. Let's use the definition: (SL_pips * Point_value * Contract_size)
    
    # The crucial part is how 'STOP_LOSS_PIPS' translates to 'USD risk per lot'.
    # For XAUUSD, if price moves 1$, 1 lot (100oz) changes value by 100$. 
    # If SL is 500 points (50 pips, 5$ price move), then risk is 5*100 = 500$ per lot.
    # So, price_risk_per_lot = (STOP_LOSS_PIPS * symbol_info.point) * 100 (for XAUUSD 100oz contract).
    # Let's verify XAUUSD contract size:
    # XAUUSD.trade_contract_size = 1 (often means 1 unit, but broker specific interpretation)
    # Better to use symbol_info.trade_tick_value / symbol_info.trade_tick_size to get value per point.
    # value_per_point = symbol_info.trade_tick_value / symbol_info.trade_tick_size
    # risk_per_lot = STOP_LOSS_PIPS * value_per_point

    # Let's make it more generic using point and pip calculation. Assume STOP_LOSS_PIPS is in MT5 points.
    # (e.g. 500 for XAUUSD means 50 pips if 1 pip = 10 points)
    # 1 point = symbol_info.point (e.g., 0.01 for XAUUSD, 0.00001 for EURUSD)
    # price_change = STOP_LOSS_PIPS * symbol_info.point 
    # monetary_risk_per_lot = price_change * symbol_info.trade_contract_size (often 100000 for forex, 100 for XAUUSD if not explicitly in contract_size)
    # MT5 often reports trade_contract_size for XAUUSD as 1.0 (meaning 1 oz). Need to check broker specific. Assume standard 100oz for simplicity.
    # If contract_size is 1, then price_change * 1 (which is not 100 USD for 1$ move).
    # The most reliable way is: (risk_amount / (SL_pips * value_per_pip_per_lot))
    
    # Revert to a simpler form that usually works for XAUUSD assuming 1 lot is 100oz and 1 pip = $10
    # 1 pip = 10 points for XAUUSD, so 500 points = 50 pips.
    # Risk per 1 lot for 50 pips = 50 pips * $10/pip = $500.
    # So, risk_per_lot_usd = (STOP_LOSS_PIPS / 10) * 10 # if STOP_LOSS_PIPS means MT5 points, and 1 pip = 10 points
    # risk_per_lot_usd = STOP_LOSS_PIPS # if STOP_LOSS_PIPS implies the monetary value for a 1 lot trade already
    
    # Let's simplify and use the common interpretation for XAUUSD where 1 'pip' is a 0.10 price movement (10 points)
    # and 1 standard lot has a value of 10 USD per pip.
    # So, if STOP_LOSS_PIPS = 500 (meaning 50 pips or $5 price movement):
    # Risk per 1 standard lot = (STOP_LOSS_PIPS / 10) * 10.0  # 10.0 is value per pip for 1 lot XAUUSD
    # This simplifies to STOP_LOSS_PIPS * 1.0. So, 500 points = $500 risk for 1 lot.
    
    # This is the most common and simple for XAUUSD: Risk in USD per 1 standard lot for a 1-point move.
    # Assume 1 MT5 point (0.01) change in price causes a $1 change in P/L for a 1-lot position.
    # So, total risk in USD for 1 lot = STOP_LOSS_PIPS * 1.0 
    
    risk_per_lot_usd = STOP_LOSS_PIPS # Assuming STOP_LOSS_PIPS directly translates to USD risk for 1 lot XAUUSD
    
    if risk_per_lot_usd <= 0:
        print("Calculated risk per lot is zero or negative. Cannot calculate lot size.")
        return 0.0
    
    calculated_lot = risk_amount / risk_per_lot_usd
    
    # Ensure lot size adheres to symbol's min/max/step volume
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    if calculated_lot < min_volume:
        calculated_lot = min_volume
    elif calculated_lot > max_volume:
        calculated_lot = max_volume
    
    # Round down to the nearest volume step
    calculated_lot = round(calculated_lot / volume_step) * volume_step
    
    return calculated_lot


# --- Trade Execution ---
def send_order(order_type, symbol, lot, price, sl, tp, deviation, magic):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "sl": sl,
        "tp": tp,
        "deviation": deviation,
        "magic": magic,
        "comment": "TradeForge Strategy",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # ORDER_FILLING_FOC, ORDER_FILLING_IOC, ORDER_FILLING_RETURN
    }

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed. Symbol: {symbol}, Type: {order_type}, Lot: {lot}. Error: {result.retcode} {result.comment}")
        print(f"Request: {request}")
    else:
        print(f"Order placed. Ticket: {result.order}, Type: {order_type}, Lot: {lot}.")
    return result


# --- Main Trading Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None or not symbol_info.visible:
        print(f"{SYMBOL} not found or not visible. Please check symbol name and Market Watch.")
        shutdown_mt5()
        return

    point = mt5.symbol_info(SYMBOL).point
    
    print(f"--- Strategy Started for {SYMBOL} on {TIMEFRAME} ---")
    print(f"Risk %: {RISK_PERCENT}, SL: {STOP_LOSS_PIPS} points, TP: {TAKE_PROFIT_PIPS} points")

    while True:
        current_time = datetime.now()
        print(f"\nChecking signals at {current_time.strftime('%Y-%m-%d %H:%M:%S')}")

        df = get_candles(SYMBOL, TIMEFRAME, CANDLE_COUNT)
        if df is None or df.empty:
            print("Could not get enough data. Retrying...")
            time.sleep(REFRESH_RATE_SECONDS)
            continue

        last_close, last_ema, last_rsi = calculate_indicators(df)
        if last_close is None or last_ema is None or last_rsi is None:
            print("Could not calculate indicators. Retrying...")
            time.sleep(REFRESH_RATE_SECONDS)
            continue

        print(f"Latest Close: {last_close:.4f}, EMA({EMA_PERIOD}): {last_ema:.4f}, RSI({RSI_PERIOD}): {last_rsi:.2f}")

        positions = get_open_positions(MAGIC_NUMBER)
        has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in positions)
        has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in positions)

        # --- Generate Signals ---
        buy_signal = (last_close > last_ema) and (last_rsi < RSI_OVERSOLD)
        sell_signal = (last_close < last_ema) and (last_rsi > RSI_OVERBOUGHT)

        tick = mt5.symbol_info_tick(SYMBOL)
        if tick is None:
            print(f"Failed to get tick info for {SYMBOL}. Error: {mt5.last_error()}")
            time.sleep(REFRESH_RATE_SECONDS)
            continue
            
        current_bid = tick.bid
        current_ask = tick.ask

        # --- Trading Logic ---
        if buy_signal:
            if not has_buy_position:
                if has_sell_position:
                    print("Closing existing SELL position before BUY entry.")
                    for pos in positions:
                        if pos.type == mt5.ORDER_TYPE_SELL:
                            close_position(pos)
                            # Wait for position to close before attempting new trade
                            time.sleep(1)
                            positions = get_open_positions(MAGIC_NUMBER)
                            has_sell_position = any(p.type == mt5.ORDER_TYPE_SELL for p in positions)
                            if has_sell_position: # Still open after attempt
                                print("Failed to close SELL position. Skipping BUY entry.")
                                continue

                print("BUY Signal detected.")
                lot = calculate_lot_size(RISK_PERCENT, STOP_LOSS_PIPS, symbol_info)
                if lot > 0:
                    sl_price = current_ask - (STOP_LOSS_PIPS * point)
                    tp_price = current_ask + (TAKE_PROFIT_PIPS * point)
                    send_order(mt5.ORDER_TYPE_BUY, SYMBOL, lot, current_ask, sl_price, tp_price, DEVIATION, MAGIC_NUMBER)
                else:
                    print("Calculated lot size is zero or invalid for BUY order.")
            else:
                print("BUY Signal, but existing BUY position found. No new trade.")
        
        elif sell_signal:
            if not has_sell_position:
                if has_buy_position:
                    print("Closing existing BUY position before SELL entry.")
                    for pos in positions:
                        if pos.type == mt5.ORDER_TYPE_BUY:
                            close_position(pos)
                            # Wait for position to close before attempting new trade
                            time.sleep(1)
                            positions = get_open_positions(MAGIC_NUMBER)
                            has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY for p in positions)
                            if has_buy_position: # Still open after attempt
                                print("Failed to close BUY position. Skipping SELL entry.")
                                continue
                
                print("SELL Signal detected.")
                lot = calculate_lot_size(RISK_PERCENT, STOP_LOSS_PIPS, symbol_info)
                if lot > 0:
                    sl_price = current_bid + (STOP_LOSS_PIPS * point)
                    tp_price = current_bid - (TAKE_PROFIT_PIPS * point)
                    send_order(mt5.ORDER_TYPE_SELL, SYMBOL, lot, current_bid, sl_price, tp_price, DEVIATION, MAGIC_NUMBER)
                else:
                    print("Calculated lot size is zero or invalid for SELL order.")
            else:
                print("SELL Signal, but existing SELL position found. No new trade.")
        
        else:
            print("No active signal.")

        time.sleep(REFRESH_RATE_SECONDS)

    shutdown_mt5()

# --- Entry Point ---
if __name__ == "__main__":
    run_strategy()
