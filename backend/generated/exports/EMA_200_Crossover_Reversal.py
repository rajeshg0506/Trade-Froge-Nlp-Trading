import MetaTrader5 as mt5
import pandas as pd
import pandas_ta as ta
from datetime import datetime
import time
import pytz

def initialize_mt5():
    if not mt5.initialize():
        print(f"Failed to initialize MT5: {mt5.last_error()}")
        return False
    return True

def shutdown_mt5():
    mt5.shutdown()

def get_mt5_timeframe(timeframe_str):
    timeframe_map = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
        "D1": mt5.TIMEFRAME_D1,
        "W1": mt5.TIMEFRAME_W1,
        "MN1": mt5.TIMEFRAME_MN1,
    }
    return timeframe_map.get(timeframe_str)

def get_historical_data(symbol, timeframe, num_candles):
    rate_time_from = datetime.now(pytz.timezone('Etc/UTC')) - pd.Timedelta(days=num_candles * 5) # Get enough data for indicators
    rates = mt5.copy_rates_from(symbol, timeframe, rate_time_from, num_candles)
    if rates is None:
        print(f"Error getting historical data for {symbol}, {timeframe}: {mt5.last_error()}")
        return None
    if len(rates) < num_candles:
        print(f"Warning: Not enough historical data for {symbol}, {timeframe}. Got {len(rates)} candles, needed {num_candles}")
    return pd.DataFrame(rates)

def calculate_indicators(df):
    if df is None or df.empty:
        return None
    df['EMA_200'] = ta.ema(df['close'], length=200)
    df['ATR'] = ta.atr(df['high'], df['low'], df['close'], length=14)
    df.dropna(inplace=True)
    return df

def calculate_lot_size(symbol, risk_percent, stop_loss_pips):
    account_info = mt5.account_info()
    if account_info is None:
        print(f"Error getting account info: {mt5.last_error()}")
        return 0.0
    balance = account_info.balance
    
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None:
        print(f"Error getting symbol info for {symbol}: {mt5.last_error()}")
        return 0.0

    if not symbol_info.visible:
        print(f"{symbol} is not visible, trying to select it")
        if not mt5.symbol_select(symbol, True):
            print(f"Failed to select {symbol}: {mt5.last_error()}")
            return 0.0
    
    point = symbol_info.point
    tick_value = symbol_info.trade_tick_value
    tick_size = symbol_info.trade_tick_size
    contract_size = symbol_info.trade_contract_size

    if stop_loss_pips <= 0:
        print("Stop loss pips must be positive for lot size calculation.")
        return 0.0

    risk_amount = balance * (risk_percent / 100)
    
    # Convert stop_loss_pips to actual price difference
    stop_loss_price_diff = stop_loss_pips * point
    
    # Calculate value per lot for the stop loss
    # For XAUUSD, profit is usually calculated in USD based on volume. 
    # A standard lot of XAUUSD is 100 ounces.
    # So 1 lot = 100 * price. A 1 point movement changes value by $1 per lot (if 1 point = 0.01)
    # If symbol_info.trade_tick_value is already accounting for a lot of 1, then we can use it directly.
    # Let's assume trade_tick_value is for 1 unit of volume (0.01 lot for XAUUSD typically).

    # Simplified lot calculation based on risk amount and stop loss in monetary terms
    # value_per_lot_at_sl = stop_loss_price_diff * contract_size # This is for currency pairs typically

    # For XAUUSD, 1 point often means $1 per 0.01 lot, or $100 per 1 lot. Let's verify this.
    # If the profit/loss per point (or pip) is X amount per standard lot:
    # X = mt5.symbol_info(symbol).trade_tick_value / mt5.symbol_info(symbol).trade_tick_size * mt5.symbol_info(symbol).point
    # The actual profit calculation in MT5 is complex and dependent on symbol settings.
    # A more robust way is to calculate margin requirement for 1 lot and then infer value.
    # Or use a dummy order to find the actual SL value for 1 lot.

    # A safer approach is to estimate based on currency conversion for XAUUSD
    # For XAUUSD, a 1 pip move (0.1 points) on 1 standard lot (100 oz) is $10 USD.
    # So 1 point move (0.01 price change) on 1 lot is $1 USD. This means 1 pip = 10 points.
    # If stop_loss_pips is in actual price difference, say 10 USD then stop_loss_pips = 10.
    # The risk per lot is then stop_loss_price_diff * 1 (value per unit change).

    # Let's use the stop_loss_pips directly as the number of points (price changes) for simplicity.
    # Then, value_per_point = mt5.symbol_info_tick(symbol).last / 100000.0 (example for 5-digit forex)
    # For XAUUSD, 1 point is usually 0.01 USD. 
    # So, loss_per_lot = stop_loss_pips (in points) * mt5.symbol_info(symbol).trade_tick_value / mt5.symbol_info(symbol).trade_tick_size
    # This is often for 1 standard lot = 1 unit of volume.

    # The most accurate way to get the monetary value of a pip/point is through a test order or careful reading of symbol specifications.
    # Assuming 1 pip in XAUUSD is 0.1, and 1 standard lot (1.0 volume) has a value of 100 ounces, 
    # a 1 unit move in price for XAUUSD on 1 standard lot is $100.
    # If SL is 50 pips (500 points), then risk_per_lot = 50 * (mt5.symbol_info(symbol).trade_tick_value / mt5.symbol_info(symbol).trade_tick_size)

    # For XAUUSD, a common rule of thumb is that 1 standard lot (1.0) has a pip value of $10 for a 0.01 price movement
    # If stop_loss_pips are actual price difference (e.g., 5.0 for $5), then
    # loss_per_lot = stop_loss_pips * contract_size (if contract_size is 1 for currency, but for gold, it's 100) * point_value_in_quote_currency
    # This needs to be extremely precise based on broker. Let's use a simpler heuristic for calculation for now.

    # For simplicity, let's assume `stop_loss_pips` is the number of 'points' in MT5 sense.
    # Value of one point per lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size
    value_per_point_per_lot = symbol_info.trade_tick_value / symbol_info.trade_tick_size
    risk_per_lot = stop_loss_pips * value_per_point_per_lot # Total monetary risk for 1 lot based on given stop_loss_pips

    if risk_per_lot <= 0:
        print("Calculated risk per lot is zero or negative.")
        return 0.0
        
    lots = risk_amount / risk_per_lot

    # Adjust for minimum, maximum, and step volume
    lots = max(symbol_info.volume_min, lots)
    lots = min(symbol_info.volume_max, lots)
    lots = round(lots / symbol_info.volume_step) * symbol_info.volume_step
    
    if lots < symbol_info.volume_min:
        print(f"Calculated lot size {lots} is below minimum {symbol_info.volume_min}. Adjusting to minimum.")
        lots = symbol_info.volume_min

    return round(lots, 2)

def send_order(symbol, order_type, lots, price, sl, tp, magic, comment):
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lots,
        "type": order_type,
        "price": price,
        "sl": sl,
        "tp": tp,
        "deviation": 20, # Slippage in points
        "magic": magic,
        "comment": comment,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC, # Fill or Kill, or IOC, or RETURN
    }
    
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Order send failed: {result.retcode} - {result.comment}, {mt5.last_error()}")
        print(f"Request: {request}")
        if result.retcode == mt5.TRADE_RETCODE_NO_CHANGES:
            print("No changes to the market state, might be a network issue or order already processed.")
        return None
    
    print(f"Order successfully sent: {comment} {order_type} {lots} at {price}. Result: {result.deal} {result.order}")
    return result

def close_position(position_ticket):
    position = mt5.positions_get(ticket=position_ticket)
    if not position:
        print(f"Position {position_ticket} not found.")
        return None
    
    position = position[0]
    
    order_type = mt5.ORDER_TYPE_SELL if position.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
    price = mt5.symbol_info_tick(position.symbol).bid if order_type == mt5.ORDER_TYPE_SELL else mt5.symbol_info_tick(position.symbol).ask

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": position.symbol,
        "volume": position.volume,
        "type": order_type,
        "position": position.ticket,
        "price": price,
        "deviation": 20,
        "magic": position.magic,
        "comment": "Close Position",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOC,
    }
    
    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"Position close failed: {result.retcode} - {result.comment}, {mt5.last_error()}")
        print(f"Request: {request}")
        return None
    
    print(f"Position {position_ticket} successfully closed. Result: {result.deal}")
    return result

def get_open_positions(symbol, magic):
    positions = mt5.positions_get(symbol=symbol)
    if positions is None:
        print(f"Error getting positions: {mt5.last_error()}")
        return []
    
    # Filter by magic number if necessary (though positions_get(symbol=...) should be enough)
    # positions_filtered = [pos for pos in positions if pos.magic == magic]
    return positions

def run_strategy():
    SYMBOL = "XAUUSD"
    TIMEFRAME_STR = "D1"
    TIMEFRAME = get_mt5_timeframe(TIMEFRAME_STR)
    RISK_PERCENT = 1.0
    MAGIC_NUMBER = 123456789
    CANDLES_TO_LOAD = 250 # 200 for EMA, plus buffer for ATR and initial dropna
    ATR_PERIOD = 14
    ATR_SL_MULTIPLIER = 1.5
    ATR_TP_MULTIPLIER = 3.0 # Reward/Risk of 2:1

    if not initialize_mt5():
        return

    while True:
        print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Checking {SYMBOL} on {TIMEFRAME_STR}...")

        df = get_historical_data(SYMBOL, TIMEFRAME, CANDLES_TO_LOAD)
        if df is None or df.empty:
            print("Failed to get data or data is empty. Retrying in 60 seconds.")
            time.sleep(60)
            continue

        df = calculate_indicators(df)
        if df is None or df.empty:
            print("Failed to calculate indicators or data is empty after calculation. Retrying in 60 seconds.")
            time.sleep(60)
            continue

        latest_candle = df.iloc[-1]
        previous_candle = df.iloc[-2] # To check for crossovers on the current (closed) candle

        current_price_close = latest_candle['close']
        ema_200 = latest_candle['EMA_200']
        atr_value = latest_candle['ATR']

        if pd.isna(ema_200) or pd.isna(atr_value):
            print("EMA_200 or ATR is NaN, likely not enough data after dropna. Waiting for more data. Retrying in 60 seconds.")
            time.sleep(60)
            continue

        buy_signal = current_price_close > ema_200
        sell_signal = current_price_close < ema_200

        current_positions = get_open_positions(SYMBOL, MAGIC_NUMBER)
        has_long_position = any(p.type == mt5.ORDER_TYPE_BUY for p in current_positions)
        has_short_position = any(p.type == mt5.ORDER_TYPE_SELL for p in current_positions)

        # Determine SL and TP based on ATR for the current trade
        # These will be set for new orders or when existing positions are reversed.
        # If prices move fast, the tick price might be different from the 'latest_candle['close']' used for signal
        tick = mt5.symbol_info_tick(SYMBOL)
        if tick is None:
            print(f"Error getting tick info for {SYMBOL}: {mt5.last_error()}")
            time.sleep(60)
            continue

        ask_price = tick.ask
        bid_price = tick.bid
        spread_pips = (ask_price - bid_price) / mt5.symbol_info(SYMBOL).point

        stop_loss_points = atr_value * ATR_SL_MULTIPLIER / mt5.symbol_info(SYMBOL).point # Convert ATR value (price) to points
        take_profit_points = atr_value * ATR_TP_MULTIPLIER / mt5.symbol_info(SYMBOL).point # Convert ATR value (price) to points

        # Ensure stop_loss_points is at least minimum for lot calculation
        if stop_loss_points < 10: # Minimum 10 points (1 pip) as a safe lower bound
            stop_loss_points = 10 

        calculated_lots = calculate_lot_size(SYMBOL, RISK_PERCENT, stop_loss_points)
        if calculated_lots <= 0:
            print("Calculated lot size is zero or invalid. Cannot open trade. Retrying in 60 seconds.")
            time.sleep(60)
            continue

        # Strategy Logic: Close existing opposite position and open new one
        if buy_signal and not has_long_position:
            if has_short_position:
                print("Sell signal reversed to Buy. Closing short position(s) and opening long.")
                for pos in current_positions:
                    if pos.type == mt5.ORDER_TYPE_SELL:
                        close_position(pos.ticket)
                        time.sleep(1) # Small delay between close and open
            
            if not any(p.type == mt5.ORDER_TYPE_BUY for p in get_open_positions(SYMBOL, MAGIC_NUMBER)):
                # Set SL/TP for the buy order
                sl_price = ask_price - (atr_value * ATR_SL_MULTIPLIER)
                tp_price = ask_price + (atr_value * ATR_TP_MULTIPLIER)
                
                # Ensure SL/TP are valid according to symbol info
                symbol_info = mt5.symbol_info(SYMBOL)
                if symbol_info:
                    sl_price = round(sl_price, symbol_info.digits)
                    tp_price = round(tp_price, symbol_info.digits)

                print(f"Opening BUY order for {SYMBOL} with {calculated_lots} lots at {ask_price}, SL: {sl_price}, TP: {tp_price}")
                send_order(SYMBOL, mt5.ORDER_TYPE_BUY, calculated_lots, ask_price, sl_price, tp_price, MAGIC_NUMBER, "EMA200_BUY")

        elif sell_signal and not has_short_position:
            if has_long_position:
                print("Buy signal reversed to Sell. Closing long position(s) and opening short.")
                for pos in current_positions:
                    if pos.type == mt5.ORDER_TYPE_BUY:
                        close_position(pos.ticket)
                        time.sleep(1) # Small delay between close and open

            if not any(p.type == mt5.ORDER_TYPE_SELL for p in get_open_positions(SYMBOL, MAGIC_NUMBER)):
                # Set SL/TP for the sell order
                sl_price = bid_price + (atr_value * ATR_SL_MULTIPLIER)
                tp_price = bid_price - (atr_value * ATR_TP_MULTIPLIER)

                # Ensure SL/TP are valid according to symbol info
                symbol_info = mt5.symbol_info(SYMBOL)
                if symbol_info:
                    sl_price = round(sl_price, symbol_info.digits)
                    tp_price = round(tp_price, symbol_info.digits)

                print(f"Opening SELL order for {SYMBOL} with {calculated_lots} lots at {bid_price}, SL: {sl_price}, TP: {tp_price}")
                send_order(SYMBOL, mt5.ORDER_TYPE_SELL, calculated_lots, bid_price, sl_price, tp_price, MAGIC_NUMBER, "EMA200_SELL")

        else:
            print("No new signal or position already open in correct direction.")

        time.sleep(60) # Check every 60 seconds, or adjust as needed for D1 timeframe.

    shutdown_mt5()

if __name__ == "__main__":
    run_strategy()
