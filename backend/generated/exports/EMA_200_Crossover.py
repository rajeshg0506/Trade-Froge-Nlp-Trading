import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import time
from datetime import datetime

# --- Configuration --- 
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
EMA_PERIOD = 200
RISK_PERCENT = 1.0 # 1% of account balance risked per trade
MAX_POSITIONS = 1 # Max one position (either long or short)
REFRESH_RATE_SECONDS = 60 # How often to check for signals

# Hypothetical stop loss in ATRs for lot calculation if no fixed stop loss is provided.
# This is *only* for lot size calculation, not for order_send if strategy.risk.stop_loss is 0.
DEFAULT_SL_ATR_MULTIPLIER = 2.0
ATR_PERIOD = 14

# --- MT5 Initialization ---
if not mt5.initialize():
    print("mt5.initialize() failed, error code =", mt5.last_error())
    mt5.shutdown()
    exit()

# --- Helper Functions ---
def get_historical_data(symbol, timeframe, bars):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    if rates is None or len(rates) == 0:
        print(f"Error getting historical data for {symbol} at {timeframe}. Error: {mt5.last_error()}")
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

def calculate_indicators(df):
    if len(df) < EMA_PERIOD:
        return df # Not enough data for EMA
    df['EMA'] = ta.ema(df['close'], length=EMA_PERIOD)
    
    # Calculate ATR for dynamic lot sizing if SL is not specified
    if len(df) >= ATR_PERIOD:
        df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=ATR_PERIOD)
    else:
        df['ATR'] = None # Not enough data for ATR
    return df

def get_current_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        print("Error getting positions:", mt5.last_error())
        return []
    return list(positions)

def calculate_lot_size(symbol_info, account_info, risk_percent, entry_price, hypothetical_sl_points):
    if hypothetical_sl_points <= 0:
        print("Warning: Hypothetical SL for lot calculation is zero or negative. Lot size cannot be calculated accurately.")
        return 0.0 # Cannot calculate risk-based lot size without a valid stop loss distance

    account_balance = account_info.balance
    risk_amount = account_balance * (risk_percent / 100)

    # Calculate per-point value of a lot for the symbol
    # This is a bit tricky and can vary by broker/asset
    # For XAUUSD, usually 1 lot = 100 units, and 1 point = 0.01 (tick size).
    # If tick_value is 0.01 and tick_size is 0.01, then 1 lot move by 1 point changes value by tick_value * (contract_size / point_size)
    # Assuming 1 lot is 100 units for Gold. 1 point is 0.01. So 1 lot move by 1 point is 100 * 0.01 = $1
    # This is a common simplification for XAUUSD.
    # More robust: symbol_info.trade_tick_value * (symbol_info.trade_contract_size / symbol_info.point) 
    
    # Let's use simplified calculation for XAUUSD (assuming $1 per pip for 1 lot, and 1 point = 0.01, so 1 point move is $0.01 for 1 unit)
    # If contract size is 100, then 1 lot is 100 units. A 1 point move is 100 * symbol_info.point = 1
    # So, value_per_point_per_lot = symbol_info.trade_tick_value (if tick value is for 1 unit)
    # Or, if symbol_info.trade_tick_value is for the entire lot, then it's simpler.
    
    # Most robust way to calculate lot value per point (value of 1 standard lot for 1 point movement):
    # value_per_point_per_lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size * symbol_info.point
    # Example: tick_value=0.01, tick_size=0.01, point=0.01. Then 0.01/0.01*0.01 = 0.01. This is for 1 unit.
    # For 1 standard lot (100 units of XAUUSD), it would be 100 * 0.01 = $1 per point.
    # So, 1 lot for XAUUSD, 1 point move = $1. (This assumes symbol_info.point = 0.01)

    # Using a common approximation for XAUUSD if point = 0.01, lot size 1 = 100 units
    # Risk per lot per point = symbol_info.trade_tick_value / symbol_info.trade_tick_size * symbol_info.point * symbol_info.volume_step * 100 (for 100 units in a lot)
    # A safer approach for XAUUSD: if point is 0.01, 1 lot (100 units) will change $1 for 1 point move.
    # So if SL is 1000 points, 1 lot risk is $1000. For 0.1 lot, $100.
    
    # Let's assume for XAUUSD (typically 1 lot = 100 oz), 1 point (0.01 USD) move is $1 for 1 standard lot.
    # So 1000 points SL means $1000 risk for 1 standard lot.
    # Correct calculation: profit_per_point = mt5.symbol_info(symbol).trade_tick_value / mt5.symbol_info(symbol).trade_tick_size * mt5.symbol_info(symbol).point * mt5.symbol_info(symbol).trade_contract_size
    # No, this is wrong. Simpler for XAUUSD:
    # Value change for 1 lot, 1 point move = symbol_info.point * symbol_info.trade_contract_size
    # For XAUUSD, point=0.01, contract_size=100. So 0.01 * 100 = 1 USD per point per lot.
    # If symbol_info.point is 0.01 and contract size is 100 for 1 standard lot
    value_per_point_per_lot = symbol_info.point * symbol_info.trade_contract_size # E.g., 0.01 * 100 = 1.0 ($1 per point for 1 lot)
    
    # Total risk per lot = hypothetical_sl_points * value_per_point_per_lot
    total_risk_per_lot = hypothetical_sl_points * value_per_point_per_lot
    
    if total_risk_per_lot == 0:
        print("Error: Total risk per lot is zero. Cannot calculate lot size.")
        return 0.0

    lot = risk_amount / total_risk_per_lot

    # Adjust lot size to be within min/max/step
    lot = max(symbol_info.volume_min, round(lot / symbol_info.volume_step) * symbol_info.volume_step)
    lot = min(lot, symbol_info.volume_max)
    
    if lot < symbol_info.volume_min:
        print(f"Calculated lot size {lot} is less than minimum volume {symbol_info.volume_min}. Returning 0.")
        return 0.0

    return lot

def send_order(symbol, order_type, lot, price, sl, tp, comment):
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None or not symbol_info.visible:
        print(f"Symbol {symbol} not found or not visible.")
        return None

    point = symbol_info.point
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot,
        "type": order_type,
        "price": price,
        "deviation": 20, # Max price deviation from current (in points)
        "magic": 202401, # Magic number to identify orders
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill, can use IOC or RETURN as well
    }
    
    # SL/TP are 0 as per strategy JSON. If you want actual SL/TP, define them in strategy.risk
    # For 0 SL/TP, MT5 does not set them.
    if sl > 0:
        request["sl"] = sl
    if tp > 0:
        request["tp"] = tp

    # Send order
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed: {result.comment}, retcode={result.retcode}")
        print(f"Request: {request}")
        if result.request:
            print(f"Request info: {result.request}")
        if result.deal_volume is not None:
            print(f"Deal volume: {result.deal_volume}")
        if result.position is not None:
            print(f"Position: {result.position}")
        return None
    else:
        print(f"Order placed successfully: {comment}, Ticket={result.order}, Volume={result.volume}")
        return result

def close_position(position, comment=""):    
    close_price = mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.POSITION_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "position": position.ticket,
        "price": close_price,
        "deviation": 20,
        "magic": 202401,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Position close failed for ticket {position.ticket}: {result.comment}, retcode={result.retcode}")
        return False
    else:
        print(f"Position {position.ticket} closed successfully: {comment}")
        return True

# --- Main Strategy Logic ---
def run_strategy():
    print("Starting EMA 200 Crossover Strategy...")
    
    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None or not symbol_info.visible:
        print(f"Symbol {SYMBOL} not found or not visible. Shutting down.")
        mt5.shutdown()
        return

    while True:
        account_info = mt5.account_info()
        if account_info is None:
            print("Error getting account info. Retrying...")
            time.sleep(REFRESH_RATE_SECONDS)
            continue

        df = get_historical_data(SYMBOL, TIMEFRAME, EMA_PERIOD + ATR_PERIOD + 10) # Enough bars for indicators
        if df is None or df.empty or len(df) < EMA_PERIOD + ATR_PERIOD:
            print("Not enough historical data to calculate indicators. Waiting...")
            time.sleep(REFRESH_RATE_SECONDS)
            continue

        df = calculate_indicators(df)
        
        last_close = df['close'].iloc[-1]
        last_ema = df['EMA'].iloc[-1]
        last_atr = df['ATR'].iloc[-1] if 'ATR' in df and not df['ATR'].isnull().iloc[-1] else None

        if pd.isna(last_ema):
            print("EMA not calculated for current bar. Waiting for more data.")
            time.sleep(REFRESH_RATE_SECONDS)
            continue
        
        # Determine hypothetical stop loss in points for lot calculation
        hypothetical_sl_points = 0
        if last_atr is not None and last_atr > 0:
            # ATR value needs to be converted to points: ATR value / symbol_info.point
            hypothetical_sl_points = (last_atr / symbol_info.point) * DEFAULT_SL_ATR_MULTIPLIER
        else:
            # Fallback if ATR is not available or 0 (e.g., initial bars). Use a fixed number of points.
            # For XAUUSD, 1000 points = 100 pips. A reasonable general fallback.
            hypothetical_sl_points = 1000.0 
        
        # Get current tick for accurate price for order sending and current spread checking
        tick = mt5.symbol_info_tick(SYMBOL)
        if tick is None:
            print(f"Error getting tick for {SYMBOL}. Retrying...")
            time.sleep(REFRESH_RATE_SECONDS)
            continue

        current_bid = tick.bid
        current_ask = tick.ask

        positions = get_current_positions(SYMBOL)
        has_long = any(p.type == mt5.POSITION_TYPE_BUY for p in positions)
        has_short = any(p.type == mt5.POSITION_TYPE_SELL for p in positions)

        # --- Entry and Reverse Logic ---
        buy_signal = last_close > last_ema
        sell_signal = last_close < last_ema

        # If buy signal, but short position exists: close short and then open long
        if buy_signal:
            if has_short:
                print(f"Buy signal detected. Closing existing short position(s) to reverse...")
                for pos in positions:
                    if pos.type == mt5.POSITION_TYPE_SELL:
                        close_position(pos, "Reverse to Buy Signal")
                # After closing, allow opening new long position in next iteration
                time.sleep(1) # Give a moment for order to process
                continue # Re-evaluate in the next loop cycle
            
            if not has_long and len(positions) < MAX_POSITIONS: # Only open if no long position and within max positions
                print(f"Buy signal detected. Preparing BUY order...")
                lot = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, current_ask, hypothetical_sl_points)
                if lot > 0:
                    send_order(SYMBOL, mt5.ORDER_TYPE_BUY, lot, current_ask, 0, 0, "EMA 200 Crossover Buy")
                else:
                    print("Calculated lot size is 0 or invalid for BUY order. Skipping.")
            elif has_long:
                print("Buy signal detected, but already in a long position. No new entry.")
        
        # If sell signal, but long position exists: close long and then open short
        elif sell_signal:
            if has_long:
                print(f"Sell signal detected. Closing existing long position(s) to reverse...")
                for pos in positions:
                    if pos.type == mt5.POSITION_TYPE_BUY:
                        close_position(pos, "Reverse to Sell Signal")
                time.sleep(1) # Give a moment for order to process
                continue # Re-evaluate in the next loop cycle
            
            if not has_short and len(positions) < MAX_POSITIONS: # Only open if no short position and within max positions
                print(f"Sell signal detected. Preparing SELL order...")
                lot = calculate_lot_size(symbol_info, account_info, RISK_PERCENT, current_bid, hypothetical_sl_points)
                if lot > 0:
                    send_order(SYMBOL, mt5.ORDER_TYPE_SELL, lot, current_bid, 0, 0, "EMA 200 Crossover Sell")
                else:
                    print("Calculated lot size is 0 or invalid for SELL order. Skipping.")
            elif has_short:
                print("Sell signal detected, but already in a short position. No new entry.")

        else:
            print("No active buy or sell signal. Current price not crossing EMA 200.")

        time.sleep(REFRESH_RATE_SECONDS)

# --- Script Entry Point ---
if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        print("Strategy stopped by user.")
    except Exception as e:
        print(f"An unhandled error occurred: {e}")
    finally:
        print("Shutting down MetaTrader5 connection.")
        mt5.shutdown()
