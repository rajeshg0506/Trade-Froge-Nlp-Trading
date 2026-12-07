import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
import numpy as np
from datetime import datetime
import time

# --- Strategy Parameters ---
SYMBOL = "BTCUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
LOT_SIZE_DEFAULT = 0.01 # Fallback lot size if risk calculation fails or SL is 0
RISK_PERCENT = 1.0 # 1% risk per trade
STOP_LOSS_POINTS = 300 # Stop loss in points
TAKE_PROFIT_POINTS = 0 # 0 means no fixed take profit
MAGIC_NUMBER = 1234567

# --- Indicator Periods ---
EMA_PERIOD = 200
RSI_PERIOD = 14
MACD_FAST_PERIOD = 12
MACD_SLOW_PERIOD = 26
MACD_SIGNAL_PERIOD = 9
ADX_PERIOD = 14

# --- Timeframe to Seconds Mapping ---
TIMEFRAME_TO_SECONDS = {
    mt5.TIMEFRAME_M1: 60,
    mt5.TIMEFRAME_M5: 300,
    mt5.TIMEFRAME_M15: 900,
    mt5.TIMEFRAME_M30: 1800,
    mt5.TIMEFRAME_H1: 3600,
    mt5.TIMEFRAME_H4: 14400,
    mt5.TIMEFRAME_D1: 86400,
    mt5.TIMEFRAME_W1: 604800,
    mt5.TIMEFRAME_MN1: 2592000,
}

# --- MT5 Initialization and Connection ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    # Optional: connect to a specific account
    # if not mt5.login(ACCOUNT_NUMBER, password="YOUR_PASSWORD", server="YOUR_SERVER"):
    #     print(f"Failed to connect to account {ACCOUNT_NUMBER}")
    #     mt5.shutdown()
    #     return False
    print("MT5 initialized and connected.")
    return True

# --- Data Retrieval ---
def get_ohlc(symbol, timeframe, count):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None:
        print(f"Failed to get rates for {symbol}, error: {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) == 0:
        print(f"No rates retrieved for {symbol}")
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    df.set_index('time', inplace=True)
    return df

# --- Position Management ---
def get_position(symbol, magic_number, position_type=None):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        # print(f"Error retrieving positions: {mt5.last_error()}")
        return None
    
    filtered_positions = [pos for pos in positions if pos.magic == magic_number]
    
    if position_type == "buy":
        return next((pos for pos in filtered_positions if pos.type == mt5.ORDER_TYPE_BUY), None)
    elif position_type == "sell":
        return next((pos for pos in filtered_positions if pos.type == mt5.ORDER_TYPE_SELL), None)
    else: # Any position for this magic number
        return filtered_positions[0] if filtered_positions else None

def calculate_lot_size(symbol, stop_loss_points, risk_percent):
    if stop_loss_points <= 0:
        print("Stop loss points must be greater than 0 for risk-based lot calculation. Using default lot.")
        return LOT_SIZE_DEFAULT

    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Failed to get symbol info for {symbol}")
        return LOT_SIZE_DEFAULT

    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info: {mt5.last_error()}")
        return LOT_SIZE_DEFAULT

    account_balance = account_info.balance
    if account_balance <= 0:
        print("Account balance is zero or negative. Cannot calculate lot size.")
        return LOT_SIZE_DEFAULT

    # Calculate value per point per standard lot
    # trade_tick_value is the value of a tick (minimal price change) for one standard lot
    # trade_tick_size is the minimum price change step
    if symbol_info.trade_tick_value == 0 or symbol_info.trade_tick_size == 0:
        print("Tick value or tick size is zero, cannot calculate lot size. Using default.")
        return LOT_SIZE_DEFAULT

    value_per_point_per_lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size
    
    # Risk in currency per standard lot for the given stop_loss_points
    risk_per_standard_lot = stop_loss_points * value_per_point_per_lot

    if risk_per_standard_lot <= 0:
        print("Calculated risk per standard lot is zero or negative. Using default lot.")
        return LOT_SIZE_DEFAULT
    
    # Calculate total risk amount based on account balance
    max_risk_amount = (risk_percent / 100) * account_balance

    if max_risk_amount <= 0:
        print("Maximum risk amount is zero or negative. Using default lot.")
        return LOT_SIZE_DEFAULT

    # Calculate desired lot size
    calculated_lot = max_risk_amount / risk_per_standard_lot
    
    # Adjust to symbol's allowed volume
    min_volume = symbol_info.volume_min
    max_volume = symbol_info.volume_max
    volume_step = symbol_info.volume_step

    # Round down to the nearest step
    calculated_lot = np.floor(calculated_lot / volume_step) * volume_step
    
    calculated_lot = max(min_volume, min(calculated_lot, max_volume))

    if calculated_lot < min_volume:
        print(f"Calculated lot size {calculated_lot} is less than minimum volume. Using minimum: {min_volume}")
        return min_volume
    
    print(f"Calculated lot size for {symbol}: {calculated_lot}")
    return calculated_lot

def send_order(symbol, order_type, lot, price, sl, tp, deviation=20):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": float(lot),
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "magic": MAGIC_NUMBER,
        "comment": "TradeForge AI Strategy",
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill
        "type_time": mt5.ORDER_TIME_GTC, # Good Till Cancelled
    }

    if sl > 0:
        request["sl"] = sl
    if tp > 0:
        request["tp"] = tp
    
    print(f"Sending order: {request}")
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed, retcode={result.retcode}")
        print(f"Result: {result}")
        if result.request:
            print(f"Request: {result.request}")
        return None
    
    print(f"Order sent successfully: {result}")
    return result

def close_position(position_ticket):
    if not isinstance(position_ticket, int):
        print(f"Invalid position ticket type: {type(position_ticket)}. Expected int.")
        return None

    position = mt5.positions_get(ticket=position_ticket)
    if position is None or not position:
        print(f"Position with ticket {position_ticket} not found.")
        return None
    
    position = position[0] # positions_get returns a tuple if found

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": position.ticket,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": mt5.symbol_info_tick(position.symbol).bid if position.type == mt5.ORDER_TYPE_BUY else mt5.symbol_info_tick(position.symbol).ask,
        "deviation": 20,
        "magic": MAGIC_NUMBER,
        "comment": "Closing TradeForge AI Strategy Position",
        "type_filling": mt5.ORDER_FILLING_FOC,
        "type_time": mt5.ORDER_TIME_GTC,
    }

    print(f"Closing position {position_ticket}: {request}")
    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Close order failed, retcode={result.retcode}")
        print(f"Result: {result}")
        return None
    
    print(f"Position {position_ticket} closed successfully.")
    return result

# --- Main Trading Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    while True:
        print(f"\n{datetime.now()}: Checking for signals...")
        
        # Get historical data
        # Need enough bars for all indicators (EMA 200, MACD 26, ADX 14) + a buffer
        required_bars = max(EMA_PERIOD, MACD_SLOW_PERIOD + MACD_SIGNAL_PERIOD, ADX_PERIOD) + 50 # Add buffer
        df = get_ohlc(SYMBOL, TIMEFRAME, required_bars)

        if df.empty or len(df) < required_bars:
            print(f"Not enough data for {SYMBOL}. Retrying in 60 seconds...")
            time.sleep(60)
            continue
        
        # Calculate Indicators
        df['EMA_200'] = ta.ema(df['close'], length=EMA_PERIOD)
        df['RSI'] = ta.rsi(df['close'], length=RSI_PERIOD)
        
        macd_data = ta.macd(df['close'], fast=MACD_FAST_PERIOD, slow=MACD_SLOW_PERIOD, signal=MACD_SIGNAL_PERIOD)
        df['MACD'] = macd_data[f'MACD_{MACD_FAST_PERIOD}_{MACD_SLOW_PERIOD}_{MACD_SIGNAL_PERIOD}']
        df['MACD_SIGNAL'] = macd_data[f'MACDs_{MACD_FAST_PERIOD}_{MACD_SLOW_PERIOD}_{MACD_SIGNAL_PERIOD}']
        
        adx_data = ta.adx(df['high'], df['low'], df['close'], length=ADX_PERIOD)
        df['ADX'] = adx_data[f'ADX_{ADX_PERIOD}']

        # Drop NaN values introduced by indicators
        df.dropna(inplace=True)

        if df.empty or len(df) < 2: # Need at least two rows for previous/current comparisons
            print("DataFrame empty after dropping NaNs, likely not enough data for indicators.")
            time.sleep(60)
            continue

        # Get latest indicator values (for the last *completed* candle)
        last_close = df['close'].iloc[-1]
        last_ema_200 = df['EMA_200'].iloc[-1]
        last_rsi = df['RSI'].iloc[-1]
        last_macd = df['MACD'].iloc[-1]
        prev_macd = df['MACD'].iloc[-2]
        last_macd_signal = df['MACD_SIGNAL'].iloc[-1]
        prev_macd_signal = df['MACD_SIGNAL'].iloc[-2]
        last_adx = df['ADX'].iloc[-1]

        # Check for existing positions
        current_buy_position = get_position(SYMBOL, MAGIC_NUMBER, "buy")

        # --- BUY Entry Logic ---
        buy_signal = False
        if (last_close > last_ema_200 and # Price is above EMA 200
            last_rsi < 30 and # RSI is below 30
            (prev_macd < prev_macd_signal and last_macd > last_macd_signal) and # MACD crosses above signal
            last_adx > 25): # ADX is above 25
            buy_signal = True
            print("BUY Signal detected!")
        
        if buy_signal and current_buy_position is None:
            # Ensure no conflicting sell positions (not implemented as no sell logic exists)
            
            try:
                tick_info = mt5.symbol_info_tick(SYMBOL)
                if tick_info is None or tick_info.ask == 0:
                    print(f"Could not get current tick info for {SYMBOL}, skipping trade.")
                    time.sleep(10)
                    continue
                ask_price = tick_info.ask

                calculated_lot = calculate_lot_size(SYMBOL, STOP_LOSS_POINTS, RISK_PERCENT)
                
                symbol_info = mt5.symbol_info(SYMBOL)
                if symbol_info is None:
                    print(f"Failed to get symbol info for {SYMBOL}, cannot determine SL/TP precision.")
                    time.sleep(10)
                    continue

                # Calculate SL/TP prices
                sl_price = ask_price - (STOP_LOSS_POINTS * symbol_info.point)
                tp_price = 0 # No fixed TP

                # Round SL/TP to appropriate digits
                sl_price = round(sl_price, symbol_info.digits)
                tp_price = round(tp_price, symbol_info.digits) if tp_price > 0 else 0

                send_order(SYMBOL, mt5.ORDER_TYPE_BUY, calculated_lot, ask_price, sl_price, tp_price)
            except Exception as e:
                print(f"Error during BUY order execution: {e}")
        elif buy_signal and current_buy_position:
            print("BUY signal present, but a BUY position already exists.")

        # --- BUY Exit Logic ---
        if current_buy_position:
            buy_exit_signal = False
            # Exit when Price closes below EMA 200 OR RSI is above 70
            if (last_close < last_ema_200) or (last_rsi > 70):
                buy_exit_signal = True
                print("BUY Exit Signal detected!")
            
            if buy_exit_signal:
                print(f"Closing BUY position {current_buy_position.ticket}")
                close_position(current_buy_position.ticket)
            else:
                print(f"No BUY Exit Signal for position {current_buy_position.ticket}.")
        
        # Short entries/exits are not defined in the strategy.

        print("Waiting for next candle period...")
        time.sleep(TIMEFRAME_TO_SECONDS.get(TIMEFRAME, 300)) # Default to 5 minutes if timeframe not mapped

    mt5.shutdown()

# Python main execution block
if __name__ == "__main__":
    try:
        run_strategy()
    except KeyboardInterrupt:
        print("Strategy stopped by user.")
    except Exception as e:
        print(f"An unhandled error occurred: {e}")
    finally:
        if mt5.is_connected():
            mt5.shutdown()
