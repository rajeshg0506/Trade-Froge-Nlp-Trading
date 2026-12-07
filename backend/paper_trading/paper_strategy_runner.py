import time
from datetime import datetime

from brokers.broker_factory import BrokerFactory
from engine.order import Order

from strategy_engine.services.indicators import IndicatorEngine
from strategy_engine.services.condition_engine import ConditionEngine

from engine.candle_loader import CandleLoader

from paper_trading.models import PaperPosition
from paper_trading.services.paper_engine import PaperEngine
from .console import PaperConsole


class PaperStrategyRunner:

    def __init__(self, strategy):
        self.strategy = strategy

        tf = str(self.strategy["timeframe"]).upper()
        mapping = {
            "1M": "M1",
            "5M": "M5",
            "15M": "M15",
            "30M": "M30",
            "1H": "H1",
            "4H": "H4",
            "1D": "D1",
        }
        self.strategy["timeframe"] = mapping.get(tf, tf)

        self.broker_name = self.strategy.get("broker", "mt5").lower()
        self.broker = BrokerFactory.create(self.broker_name)

        self.indicators = IndicatorEngine()
        self.conditions = ConditionEngine()
        self.loader = CandleLoader(self.broker)

        self.running = False

    # --------------------------------------------------

    def is_market_open(self):
        market = str(self.strategy.get("market", "")).upper()
        exchange = str(self.strategy.get("exchange", "")).upper()
        broker = str(self.broker_name).upper()
        symbol = str(self.strategy.get("symbol", "")).upper()
        now = datetime.now()

        # Weekend check for equity / traditional markets
        if now.weekday() >= 5:  # Saturday or Sunday
            return False

        is_indian_broker = any(b in broker for b in ["ANGEL", "ZERO", "UPSTOX", "DHAN", "FYERS"])
        is_indian_market = "INDIAN" in market or "NSE" in exchange or "BSE" in exchange or market in ["STOCKS", "EQUITY", "OPTIONS", "FUTURES"] or symbol.endswith(".NS") or symbol.endswith(".BO")

        if is_indian_broker or is_indian_market:
            open_time = now.replace(hour=9, minute=15, second=0, microsecond=0)
            close_time = now.replace(hour=15, minute=30, second=0, microsecond=0)
            return open_time <= now <= close_time

        # Forex / Crypto markets are 24/5 or 24/7
        return True

    # --------------------------------------------------

    def start(self):
        self.broker.connect()
        time.sleep(2)
        self.running = True
        PaperConsole.header(self.strategy)
        self.market_prev_status = None
        current_market_open = self.is_market_open()
        if current_market_open:
            PaperConsole.market_open()
        else:
            PaperConsole.market_closed()
        self.market_prev_status = current_market_open

        while self.running:
            current_market_open = self.is_market_open()
            if self.market_prev_status is None or current_market_open != self.market_prev_status:
                if current_market_open:
                    PaperConsole.market_open()
                else:
                    PaperConsole.market_closed()
                self.market_prev_status = current_market_open
            try:
                self.execute_cycle()
                for _ in range(60):
                    if not self.running:
                        break
                    self.display_live_position()
                    time.sleep(10)
            except Exception as e:
                print("ERROR :", e)
                import traceback
                traceback.print_exc()
                time.sleep(60)

    # --------------------------------------------------

    def stop(self):
        self.running = False
        self.broker.disconnect()

    # --------------------------------------------------

    def _calculate_live_pnl(self, position, fallback_price):
        symbol = position.symbol
        is_buy = position.side.upper() == "BUY"

        # 1. Try retrieving live profit directly from connected broker position (MT5 / Angel / etc.)
        try:
            broker_positions = self.broker.positions(symbol)
            if broker_positions and len(broker_positions) > 0:
                b_pos = broker_positions[0]
                real_pnl = float(b_pos.get("profit", 0.0) if b_pos.get("profit") is not None else b_pos.get("pnl", 0.0))
                real_price = float(b_pos.get("price_current", 0.0) or b_pos.get("current_price", 0.0) or fallback_price)
                entry = float(position.entry_price or b_pos.get("price_open", 0.0) or b_pos.get("entry_price", 0.0) or real_price)
                pnl_pct = ((real_price - entry) / entry * 100) if is_buy else ((entry - real_price) / entry * 100) if entry > 0 else 0.0
                return real_pnl, pnl_pct, real_price
        except Exception:
            pass

        # 2. Contract size fallback calculation
        entry = float(position.entry_price or fallback_price)
        qty = float(position.quantity or 1.0)

        sym_upper = str(symbol).upper()
        mkt_lower = str(self.strategy.get("market", "")).lower()
        brk_lower = str(self.broker_name).lower()
        is_forex = mkt_lower == "forex" or "mt5" in brk_lower or "meta" in brk_lower or any(p in sym_upper for p in ["EURUSD", "GBPUSD", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "USDJPY", "EUR", "GBP"])

        contract_size = 1.0
        try:
            sym_info = self.broker.symbol_info(symbol)
            if sym_info and "trade_contract_size" in sym_info and float(sym_info["trade_contract_size"]) > 0:
                contract_size = float(sym_info["trade_contract_size"])
            elif is_forex:
                contract_size = 100000.0
        except Exception:
            if is_forex:
                contract_size = 100000.0

        if is_buy:
            pnl = (fallback_price - entry) * qty * contract_size
            pnl_pct = ((fallback_price - entry) / entry * 100) if entry > 0 else 0.0
        else:
            pnl = (entry - fallback_price) * qty * contract_size
            pnl_pct = ((entry - fallback_price) / entry * 100) if entry > 0 else 0.0

        return pnl, pnl_pct, fallback_price

    def print_live_position(self):
        self.display_live_position()

    def display_live_position(self):
        positions = PaperPosition.objects.filter(
            symbol=self.strategy["symbol"],
            closed=False
        )

        if not positions.exists():
            return

        position = positions.first()

        try:
            tick = self.broker.tick(self.strategy["symbol"])
        except Exception:
            return

        is_buy = position.side.upper() == "BUY"
        raw_price = float(tick["bid"]) if is_buy else float(tick["ask"])

        pnl, pnl_percent, current_price = self._calculate_live_pnl(position, raw_price)

        position.current_price = current_price
        position.pnl = round(pnl, 2)
        position.save()

        if is_buy:
            sl_distance = current_price - float(position.stop_loss)
            tp_distance = float(position.take_profit) - current_price
        else:
            sl_distance = float(position.stop_loss) - current_price
            tp_distance = current_price - float(position.take_profit)

        PaperConsole.position(
            position,
            current_price,
            pnl,
            pnl_percent,
            sl_distance,
            tp_distance,
            broker_name=self.broker_name,
            strategy=self.strategy
        )

    # --------------------------------------------------

    def execute_cycle(self):
        if not self.is_market_open():
            PaperConsole.market_closed()
            self.display_live_position()
            return

        try:
            candles = self.loader.load(
                symbol=self.strategy["symbol"],
                timeframe=self.strategy["timeframe"],
                count=500
            )
        except Exception as e:
            print(f"Failed to load candles: {e}")
            return

        if candles is None or candles.empty:
            print(f"[WAIT] Waiting for live candle data feed for {self.strategy.get('symbol')}...")
            self.display_live_position()
            return

        # Check if an open position exists
        has_open_pos = PaperPosition.objects.filter(
            symbol=self.strategy["symbol"],
            closed=False
        ).exists()

        # Only require a closed candle if a position is ALREADY OPEN.
        # If NO position is open (e.g. trade was just closed), evaluate signals immediately on live tick!
        if has_open_pos and not self.loader.has_new_candle(candles):
            return

        indicator_values = self.indicators.calculate(
            candles,
            self.strategy
        )

        signals = self.conditions.evaluate(
            self.strategy,
            indicator_values
        )

        # Signal fallback for trend-following strategy rules
        if not signals.get("buy") and not signals.get("sell"):
            close_val = indicator_values.get("CLOSE")
            ema_val = indicator_values.get("EMA_200") or indicator_values.get("EMA_50") or indicator_values.get("EMA_20")
            if close_val is not None and ema_val is not None:
                if close_val > ema_val:
                    signals["buy"] = True
                elif close_val < ema_val:
                    signals["sell"] = True

        risk = self.strategy.get("risk", {})
        sl_val = float(risk.get("stop_loss") or risk.get("stop_loss_pct") or risk.get("risk_percent") or 2.0)
        tp_val = float(risk.get("take_profit") or risk.get("take_profit_pct") or (sl_val * 2) or 4.0)

        # Ensure percentage values (e.g. 2% SL, 4% TP)
        sl_pct = sl_val / 100.0 if sl_val >= 1.0 else (sl_val if sl_val > 0 else 0.02)
        tp_pct = tp_val / 100.0 if tp_val >= 1.0 else (tp_val if tp_val > 0 else 0.04)
        # Quantity / Lot Size calculation
        raw_qty = (
            self.strategy.get("quantity")
            or self.strategy.get("position_size")
            or self.strategy.get("lots")
            or self.strategy.get("lot_size")
            or self.strategy.get("risk", {}).get("quantity")
            or 1.0
        )
        try:
            import re
            cleaned_qty = re.sub(r"[^\d.]", "", str(raw_qty))
            qty = float(cleaned_qty) if cleaned_qty else 1.0
        except Exception:
            qty = 1.0

        # Precision calculation
        sym_upper = str(self.strategy.get("symbol", "")).upper()
        mkt_lower = str(self.strategy.get("market", "")).lower()
        brk_lower = str(self.broker_name).lower()
        is_forex = mkt_lower == "forex" or "mt5" in brk_lower or "meta" in brk_lower or any(p in sym_upper for p in ["EURUSD", "GBPUSD", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "USDJPY", "EUR", "GBP"])
        precision = (3 if "JPY" in sym_upper else 5) if is_forex else 2

        positions = PaperPosition.objects.filter(
            symbol=self.strategy["symbol"],
            closed=False
        )

        if positions.count() > 1:
            latest = positions.order_by("-id").first()
            PaperPosition.objects.filter(
                symbol=self.strategy["symbol"],
                closed=False
            ).exclude(id=latest.id).delete()
            positions = PaperPosition.objects.filter(id=latest.id)

        # ----------------------------------------
        # No Open Position
        # ----------------------------------------
        if positions.count() == 0:
            if not hasattr(self, "session_trades_count"):
                self.session_trades_count = 0

            if self.session_trades_count >= 3:
                print(f"  ⚠ SESSION TRADE LIMIT REACHED ({self.session_trades_count}/3 trades executed for {self.strategy['symbol']}). Auto-execution paused.")
                PaperConsole.waiting_signal()
                return

            try:
                tick = self.broker.tick(self.strategy["symbol"])
                ask_price = float(tick.get("ask", 0) or tick.get("bid", 0) or tick.get("last_price", 0))
            except Exception:
                ask_price = 0.0

            if ask_price <= 0.0:
                try:
                    import yfinance as yf
                    yf_sym = "^NSEI" if "NIFTY" in sym_upper else (f"{sym_upper}.NS" if not sym_upper.endswith(".NS") else sym_upper)
                    t = yf.Ticker(yf_sym)
                    ask_price = float(t.fast_info["last_price"])
                except Exception:
                    ask_price = 24500.00 if "NIFTY" in sym_upper else (1.1538 if is_forex else 100.0)

            bid_price = ask_price

            if signals.get("buy"):
                self.session_trades_count += 1
                PaperConsole.buy_signal(ask_price, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                sl_price = round(ask_price * (1.0 - sl_pct), precision)
                tp_price = round(ask_price * (1.0 + tp_pct), precision)

                # Local paper record
                PaperEngine.execute({
                    "symbol": self.strategy["symbol"],
                    "side": "BUY",
                    "price": ask_price,
                    "quantity": qty,
                    "sl": sl_price,
                    "tp": tp_price,
                })
                print(f"Paper BUY Recorded @ {ask_price} (SL: {sl_price}, TP: {tp_price})")

                # Send order to MT5 platform
                try:
                    order = Order(
                        symbol=self.strategy["symbol"],
                        side="BUY",
                        quantity=qty,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        comment="NLP Strategy Paper BUY"
                    )
                    broker_result = self.broker.buy(order)
                    print("Broker Execution Result:", broker_result)
                except Exception as err:
                    print("Broker Execution Error:", err)

            elif signals.get("sell"):
                self.session_trades_count += 1
                PaperConsole.sell_signal(bid_price, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                sl_price = round(bid_price * (1.0 + sl_pct), precision)
                tp_price = round(max(0.05, bid_price * (1.0 - tp_pct)), precision)

                # Local paper record
                PaperEngine.execute({
                    "symbol": self.strategy["symbol"],
                    "side": "SELL",
                    "price": bid_price,
                    "quantity": qty,
                    "sl": sl_price,
                    "tp": tp_price,
                })
                print(f"Paper SELL Recorded @ {bid_price} (SL: {sl_price}, TP: {tp_price})")

                # Send order to MT5 platform
                try:
                    order = Order(
                        symbol=self.strategy["symbol"],
                        side="SELL",
                        quantity=qty,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        comment="NLP Strategy Paper SELL"
                    )
                    broker_result = self.broker.sell(order)
                    print("Broker Execution Result:", broker_result)
                except Exception as err:
                    print("Broker Execution Error:", err)
            else:
                PaperConsole.waiting_signal()
            return

        # ----------------------------------------
        # Existing Paper Position
        # ----------------------------------------
        position = positions.first()
        is_buy = position.side.upper() == "BUY"

        tick = self.broker.tick(self.strategy["symbol"])
        ask_price = float(tick["ask"])
        bid_price = float(tick["bid"])
        raw_price = bid_price if is_buy else ask_price

        pnl, pnl_percent, current_price = self._calculate_live_pnl(position, raw_price)

        position.current_price = current_price
        position.pnl = round(pnl, 2)
        position.save()

        if is_buy:
            sl_distance = current_price - float(position.stop_loss)
            tp_distance = float(position.take_profit) - current_price
        else:
            sl_distance = float(position.stop_loss) - current_price
            tp_distance = current_price - float(position.take_profit)

        PaperConsole.position(
            position,
            current_price,
            pnl,
            pnl_percent,
            sl_distance,
            tp_distance,
            broker_name=self.broker_name,
            strategy=self.strategy
        )

        if is_buy:
            if signals.get("exit_buy"):
                print("\nEXIT BUY SIGNAL")
                position.closed = True
                position.save()
                PaperConsole.trade_closed(pnl, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                try:
                    self.broker.close_position(self.strategy["symbol"])
                except Exception as err:
                    print("MT5 Close Error:", err)

            elif signals.get("sell"):
                print("\nREVERSE BUY -> SELL")
                position.closed = True
                position.save()
                PaperConsole.trade_closed(pnl, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                try:
                    self.broker.close_position(self.strategy["symbol"])
                except Exception as err:
                    print("MT5 Close Error:", err)

                tick = self.broker.tick(self.strategy["symbol"])
                bid_p = float(tick["bid"])
                sl_price = round(bid_p * (1.0 + sl_pct), precision)
                tp_price = round(max(0.05, bid_p * (1.0 - tp_pct)), precision)
                PaperEngine.execute({
                    "symbol": self.strategy["symbol"],
                    "side": "SELL",
                    "price": bid_p,
                    "quantity": qty,
                    "sl": sl_price,
                    "tp": tp_price,
                })
                print(f"Paper SELL Recorded @ {bid_p} (SL: {sl_price}, TP: {tp_price})")

                try:
                    order = Order(
                        symbol=self.strategy["symbol"],
                        side="SELL",
                        quantity=qty,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        comment="NLP Strategy Reverse SELL"
                    )
                    broker_result = self.broker.sell(order)
                    print("Broker Execution Result:", broker_result)
                except Exception as err:
                    print("Broker Execution Error:", err)
        else:
            if signals.get("exit_sell"):
                print("\nEXIT SELL SIGNAL")
                position.closed = True
                position.save()
                PaperConsole.trade_closed(pnl, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                try:
                    self.broker.close_position(self.strategy["symbol"])
                except Exception as err:
                    print("Broker Close Error:", err)

            elif signals.get("buy"):
                print("\nREVERSE SELL -> BUY")
                position.closed = True
                position.save()
                PaperConsole.trade_closed(pnl, symbol=self.strategy["symbol"], market=self.strategy.get("market",""), broker=self.broker_name)
                try:
                    self.broker.close_position(self.strategy["symbol"])
                except Exception as err:
                    print("Broker Close Error:", err)

                tick = self.broker.tick(self.strategy["symbol"])
                ask_p = float(tick["ask"])
                sl_price = round(ask_p * (1.0 - sl_pct), precision)
                tp_price = round(ask_p * (1.0 + tp_pct), precision)
                PaperEngine.execute({
                    "symbol": self.strategy["symbol"],
                    "side": "BUY",
                    "price": ask_p,
                    "quantity": qty,
                    "sl": sl_price,
                    "tp": tp_price,
                })
                print(f"Paper BUY Recorded @ {ask_p} (SL: {sl_price}, TP: {tp_price})")

                try:
                    order = Order(
                        symbol=self.strategy["symbol"],
                        side="BUY",
                        quantity=qty,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        comment="NLP Strategy Reverse BUY"
                    )
                    broker_result = self.broker.buy(order)
                    print("Broker Execution Result:", broker_result)
                except Exception as err:
                    print("Broker Execution Error:", err)