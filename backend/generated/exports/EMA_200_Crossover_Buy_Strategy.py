import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time
import pytz

# --- Configuration ---
SYMBOL = "XAUUSD"
TIMEFRAME = mt5.TIMEFRAME_D1
MAGIC_NUMBER = 12345
DEVIATION = 10  # Slippage in points
RISK_PERCENT = 1.0  # 1% of account balance

# If the strategy JSON specifies stop_loss: 0, we use a conceptual SL for lot size calculation ONLY.
# This SL is NOT passed to mt5.order_send, respecting the user's wish for no SL on the order.
# For XAUUSD, a typical point value is 0.01 USD. 500 points = 5 USD price movement.
DEFAULT_SL_POINTS_FOR_RISK_CALC = 500  # Example: 50 pips for XAUUSD (500 points)

# --- MT5 Initialization ---
def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    print("MT5 initialized successfully.")
    return True

def shutdown_mt5():
    mt5.shutdown()
    print("MT5 shutdown.")

# --- Data Retrieval ---
def get_historical_data(symbol, timeframe, bars):
    utc_now = datetime.now(pytz.utc)
    # Adjust for timeframe to ensure enough data, roughly 2x bars needed to cover gaps/weekends
    if timeframe == mt5.TIMEFRAME_M1:
        utc_from = utc_now - pd.Timedelta(minutes=bars * 2)
    elif timeframe == mt5.TIMEFRAME_M5:
        utc_from = utc_now - pd.Timedelta(minutes=bars * 5 * 2)
    elif timeframe == mt5.TIMEFRAME_M15:
        utc_from = utc_now - pd.Timedelta(minutes=bars * 15 * 2)
    elif timeframe == mt5.TIMEFRAME_M30:
        utc_from = utc_now - pd.Timedelta(minutes=bars * 30 * 2)
    elif timeframe == mt5.TIMEFRAME_H1:
        utc_from = utc_now - pd.Timedelta(hours=bars * 2)
    elif timeframe == mt5.TIMEFRAME_H4:
        utc_from = utc_now - pd.Timedelta(hours=bars * 4 * 2)
    elif timeframe == mt5.TIMEFRAME_D1:
        utc_from = utc_now - pd.Timedelta(days=bars * 2)
    elif timeframe == mt5.TIMEFRAME_W1:
        utc_from = utc_now - pd.Timedelta(weeks=bars * 2)
    elif timeframe == mt5.TIMEFRAME_MN1:
        utc_from = utc_now - pd.Timedelta(days=bars * 30 * 2)
    else:
        print(f"Unsupported timeframe: {timeframe}")
        return pd.DataFrame()

    rates = mt5.copy_rates_range(symbol, timeframe, utc_from, utc_now)
    if rates is None:
        print(f"Error getting rates for {symbol}, {timeframe}: {mt5.last_error()}")
        return pd.DataFrame()
    if len(rates) < bars:
        print(f"Warning: Not enough historical data for {symbol}, got {len(rates)} bars, need at least {bars}.")
    
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s', tz='UTC')
    df.set_index('time', inplace=True)
    return df

# --- Indicator Calculation ---
def calculate_indicators(df):
    if len(df) < 200:
        print("Not enough data to calculate EMA(200).")
        return df 
    df['EMA_200'] = ta.ema(df['close'], length=200)
    return df

# --- Lot Size Calculation ---
def calculate_lot_size(symbol_info, current_price_ask, risk_percent, conceptual_sl_points_for_calc):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Failed to get account info: {mt5.last_error()}")
        return 0.0

    balance = account_info.balance
    if balance <= 0:
        print("Account balance is zero or negative.")
        return 0.0

    risk_amount = balance * (risk_percent / 100)

    if conceptual_sl_points_for_calc <= 0:
        print("Conceptual SL points for risk calculation is 0 or negative. Using minimum volume as fallback.")
        return symbol_info.volume_min

    # Calculate conceptual SL price for lot sizing
    sl_price_for_calc = current_price_ask - (conceptual_sl_points_for_calc * symbol_info.point)
    
    # Calculate the risk in account currency for one standard lot (1.0) if it hits this conceptual SL
    # For XAUUSD, contract size is typically 100 units (ounces) per standard lot.
    # Assuming account currency is USD and XAUUSD is USD quoted, conversion rate is 1.0.
    risk_per_standard_lot = abs(current_price_ask - sl_price_for_calc) * symbol_info.trade_contract_size

    if risk_per_standard_lot <= 0:
        print("Calculated risk per standard lot is zero or negative. Using minimum volume as fallback.")
        return symbol_info.volume_min

    calculated_lot = risk_amount / risk_per_standard_lot
    
    # Adjust lot size according to symbol's volume step and min/max
    calculated_lot = round(calculated_lot / symbol_info.volume_step) * symbol_info.volume_step
    
    # Ensure lot is within min/max limits
    if calculated_lot < symbol_info.volume_min:
        calculated_lot = symbol_info.volume_min
    elif calculated_lot > symbol_info.volume_max:
        calculated_lot = symbol_info.volume_max
            
    return calculated_lot

# --- Position Management ---
def get_current_positions(symbol):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        # Handle case where no positions are open, mt5.last_error() returns (10009, 'No more data')
        return [] if mt5.last_error()[0] == 10009 else [] 
    return list(positions)

# --- Order Execution ---
def send_order(symbol, order_type, price, volume, stop_loss, take_profit, deviation, magic, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": order_type,
        "price": price,
        "deviation": deviation,
        "magic": magic,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILL_RETURN, 
    }

    if stop_loss > 0: 
        request["sl"] = stop_loss
    if take_profit > 0: 
        request["tp"] = take_profit

    result = mt5.order_send(request)

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order failed: {result.comment}, retcode={result.retcode}")
        print(f"Request details: {request}")
        if result.retcode == mt5.TRADE_RETCODE_NO_MONEY:
            print("Not enough money for this operation. Check account balance and lot size.")
        return None
    
    print(f"Order successful: {result.comment}, deal={result.deal}, volume={result.volume}, price={result.price}, SL={result.sl}, TP={result.tp}")
    return result

# --- Main Logic ---
def run_strategy():
    if not initialize_mt5():
        return

    symbol_info = mt5.symbol_info(SYMBOL)
    if symbol_info is None:
        print(f"Symbol {SYMBOL} not found. Check if it's available in Market Watch.")
        shutdown_mt5()
        return

    if not symbol_info.visible:
        print(f"Symbol {SYMBOL} is not visible, attempting to show it.")
        if not mt5.symbol_select(SYMBOL, True):
            print(f"Failed to show symbol {SYMBOL}. Please add it to Market Watch manually.")
            shutdown_mt5()
            return

    print(f"Monitoring {SYMBOL} on {str(TIMEFRAME)} timeframe.")

    required_bars = 200 + 50 # 200 for EMA, 50 for buffer/lookback
    
    last_processed_candle_time = None

    while True:
        try:
            df = get_historical_data(SYMBOL, TIMEFRAME, required_bars)
            if df.empty or len(df) < required_bars:
                print(f"Not enough data for {SYMBOL}. Got {len(df)} bars, need {required_bars}. Waiting...")
                time.sleep(60)
                continue

            current_candle_time = df.index[-1]
            if last_processed_candle_time is not None and current_candle_time <= last_processed_candle_time:
                print(f"No new {str(TIMEFRAME)} candle. Last processed: {last_processed_candle_time}. Current candle: {current_candle_time}. Waiting...")
                time.sleep(5 * 60)
                continue
            
            last_processed_candle_time = current_candle_time
            print(f"Processing new {str(TIMEFRAME)} candle at {current_candle_time}...")

            df = calculate_indicators(df)
            if df.empty or df['EMA_200'].isnull().iloc[-1]:
                print("EMA_200 calculation failed or last value is NaN. Waiting...")
                time.sleep(60)
                continue

            latest_close = df['close'].iloc[-1]
            latest_ema_200 = df['EMA_200'].iloc[-1]

            tick = mt5.symbol_info_tick(SYMBOL)
            if tick is None:
                print(f"Failed to get tick for {SYMBOL}: {mt5.last_error()}. Retrying...")
                time.sleep(10)
                continue
            
            current_bid = tick.bid
            current_ask = tick.ask

            positions = get_current_positions(SYMBOL)
            has_buy_position = any(p.type == mt5.ORDER_TYPE_BUY and p.magic == MAGIC_NUMBER for p in positions)
            
            # --- Buy Signal ---
            if latest_close > latest_ema_200:
                if not has_buy_position:
                    print(f"BUY Signal: Close ({latest_close:.5f}) > EMA_200 ({latest_ema_200:.5f}). Placing order...")

                    calculated_lot = calculate_lot_size(symbol_info, current_ask, RISK_PERCENT, DEFAULT_SL_POINTS_FOR_RISK_CALC)
                    
                    if calculated_lot <= symbol_info.volume_min:
                         calculated_lot = symbol_info.volume_min
                         print(f"Calculated lot size was too small, adjusted to minimum lot: {symbol_info.volume_min}")
                    
                    if calculated_lot > symbol_info.volume_max:
                         calculated_lot = symbol_info.volume_max
                         print(f"Calculated lot size was too large, adjusted to maximum lot: {symbol_info.volume_max}")

                    if calculated_lot <= 0:
                        print("Calculated lot size is zero or negative after adjustments. Cannot place order.")
                        time.sleep(60)
                        continue

                    # User specified stop_loss: 0 and take_profit: 0 in the JSON.
                    order_sl = 0 
                    order_tp = 0 
                    
                    buy_result = send_order(
                        SYMBOL,
                        mt5.ORDER_TYPE_BUY,
                        current_ask,
                        calculated_lot,
                        order_sl,
                        order_tp,
                        DEVIATION,
                        MAGIC_NUMBER,
                        "EMA200_BUY"
                    )
                    if buy_result is not None:
                        print(f"Buy order successfully placed with {calculated_lot} lots. Deal: {buy_result.deal}")
                    else:
                        print("Buy order failed to place.")
                else:
                    print("BUY Signal present, but a BUY position already exists (by this EA). No new order.")
            else:
                print(f"No BUY Signal: Close ({latest_close:.5f}) <= EMA_200 ({latest_ema_200:.5f}).")

        except Exception as e:
            print(f"An error occurred in the main loop: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(60)

        time.sleep(5 * 60) # Check every 5 minutes for new candle or conditions

    shutdown_mt5()

if __name__ == "__main__":
    run_strategy()
