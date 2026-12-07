import os
import time
from datetime import datetime, timedelta

DEBUG = False

from brokers.broker_factory import BrokerFactory
from broker_accounts.models import BrokerAccount
from broker_accounts.utils import decrypt

from strategy_engine.services.indicators import IndicatorEngine
from strategy_engine.services.condition_engine import ConditionEngine

from engine.order_manager import OrderManager
from engine.angel_order_manager import AngelOrderManager
from engine.candle_loader import CandleLoader

print("=" * 80)
print("RUNNING FILE")
print(os.path.abspath(__file__))
print("=" * 80)


class StrategyRunner:

    def __init__(self, strategy):
        self.strategy = strategy

        tf = str(strategy["timeframe"]).upper()
        mapping = {
            "1M": "M1",
            "5M": "M5",
            "15M": "M15",
            "30M": "M30",
            "1H": "H1",
            "4H": "H4",
            "1D": "D1"
        }
        self.strategy["timeframe"] = mapping.get(tf, tf)

        self.broker_name = self.strategy.get("broker", "mt5").lower()

        user_id = self.strategy.get("user_id")
        if not user_id:
            raise ValueError("Strategy must include 'user_id' to connect to broker.")

        try:
            broker_account = BrokerAccount.objects.get(user_id=user_id, broker=self.broker_name)
        except BrokerAccount.DoesNotExist:
            raise Exception(f"Broker account for user {user_id} and broker {self.broker_name} not found.")

        credentials = {}
        if self.broker_name == "mt5":
            credentials["login"] = broker_account.login
            credentials["password"] = decrypt(broker_account.password) if broker_account.password else ""
            credentials["server"] = broker_account.server
        elif self.broker_name == "angelone":
            credentials["api_key"] = decrypt(broker_account.api_key) if broker_account.api_key else os.environ.get("ANGEL_API_KEY", "")
            credentials["client_code"] = broker_account.client_id if broker_account.client_id else os.environ.get("ANGEL_CLIENT_CODE", "")
            pass_val = decrypt(broker_account.password) if broker_account.password else (decrypt(broker_account.api_secret) if broker_account.api_secret else "")
            credentials["password"] = pass_val if pass_val else os.environ.get("ANGEL_PASSWORD", "")
            credentials["totp_secret"] = decrypt(broker_account.totp_secret) if broker_account.totp_secret else os.environ.get("ANGEL_TOTP_SECRET", "")


        self.broker = BrokerFactory.create(self.broker_name)
        self.broker.connect(credentials)

        self.indicators = IndicatorEngine()
        self.conditions = ConditionEngine()

        if self.broker_name == "angelone":
            self.orders = AngelOrderManager(self.broker)
        else:
            self.orders = OrderManager(self.broker)

        self.loader = CandleLoader(self.broker)
        self.running = False

        print("=" * 60)
        print("BROKER :", self.broker_name.upper())
        print("=" * 60)

    # -----------------------------------------------------

    def get_market_status(self):
        """
        Determines whether the market for the strategy symbol/broker is currently OPEN or CLOSED.
        Returns a tuple: (is_open: bool, status_str: str)
        """
        broker = self.broker_name.lower()
        market = str(self.strategy.get("market", "")).lower()
        now = datetime.now()

        # Indian Stock Market (AngelOne, Zerodha, Upstox, Dhan, Fyers, or market in ['stocks', 'equity', 'options', 'futures'])
        is_indian_broker = broker in ["angelone", "zerodha", "upstox", "dhan", "fyers"]
        is_indian_stock = is_indian_broker or market in ["stocks", "equity", "options", "futures"]

        if is_indian_stock:
            # Weekend check (Saturday=5, Sunday=6)
            if now.weekday() >= 5:
                return False, "CLOSED (Weekend)"

            # Indian Stock Market trading hours: 09:15 AM to 03:30 PM (IST)
            market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
            market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)

            if market_open <= now <= market_close:
                return True, "OPEN"
            elif now < market_open:
                return False, "CLOSED (Opens today at 09:15 AM IST)"
            else:
                return False, "CLOSED (Market closed at 03:30 PM IST)"

        # Crypto Market
        if market == "crypto":
            return True, "OPEN (24/7)"

        # Forex Market
        if market == "forex" or broker == "mt5":
            if now.weekday() >= 5:
                return False, "CLOSED (Weekend)"
            return True, "OPEN"

        # Default fallback
        if now.weekday() >= 5:
            return False, "CLOSED (Weekend)"
        return True, "OPEN"

    # -----------------------------------------------------

    def start(self):
        if not getattr(self.broker, "connected", False):
            raise Exception("Broker is not connected. Please connect the broker first.")

        self.running = True

        is_open, status_desc = self.get_market_status()

        print()
        print("=" * 70)
        print("TRADEFORGE TRADING ENGINE")
        print("=" * 70)
        print(f"Broker      : {self.strategy['broker'].upper()}")
        print(f"Mode        : {self.strategy.get('execution_mode', 'live').upper()}")
        print(f"Strategy    : {self.strategy.get('name', 'Unnamed')}")
        print(f"Market      : {self.strategy.get('market', 'Forex')}")
        print(f"Symbol      : {self.strategy['symbol']}")
        print(f"Timeframe   : {self.strategy['timeframe']}")
        print(f"Market Status: {status_desc if not is_open else 'OPEN'}")
        print("=" * 70)

        while self.running:
            try:
                self.execute_cycle()
            except Exception:
                import traceback
                traceback.print_exc()

            wait = self.get_wait_time_to_next_candle()
            is_open, status_desc = self.get_market_status()

            hours = wait // 3600
            mins = (wait % 3600) // 60
            secs = wait % 60

            if hours > 0:
                time_str = f"{hours:02}:{mins:02}:{secs:02}"
            else:
                time_str = f"{mins:02}:{secs:02}"

            status_label = status_desc if not is_open else "OPEN"

            print()
            print(f"Market Status : {status_label}")
            print(f"Next candle in {time_str}")
            time.sleep(wait)

    # -----------------------------------------------------

    def stop(self):
        self.running = False
        self.broker.disconnect()

    # -----------------------------------------------------

    def get_wait_time_to_next_candle(self):
        now = datetime.now()
        tf = self.strategy["timeframe"].upper()

        if tf == "M1":
            next_time = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        elif tf == "M5":
            minute = ((now.minute // 5) + 1) * 5
            if minute == 60:
                next_time = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            else:
                next_time = now.replace(minute=minute, second=0, microsecond=0)
        elif tf == "M15":
            minute = ((now.minute // 15) + 1) * 15
            if minute == 60:
                next_time = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            else:
                next_time = now.replace(minute=minute, second=0, microsecond=0)
        elif tf == "M30":
            minute = ((now.minute // 30) + 1) * 30
            if minute == 60:
                next_time = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            else:
                next_time = now.replace(minute=minute, second=0, microsecond=0)
        elif tf == "H1":
            next_time = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        elif tf == "H4":
            hour = ((now.hour // 4) + 1) * 4
            next_time = now.replace(hour=hour % 24, minute=0, second=0, microsecond=0)
            if hour >= 24:
                next_time += timedelta(days=1)
        elif tf == "D1":
            next_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        else:
            next_time = now + timedelta(minutes=1)

        wait = int((next_time - now).total_seconds())
        return max(wait, 1)

    # -----------------------------------------------------

    def execute_cycle(self):
        candles = self.loader.load(
            symbol=self.strategy["symbol"],
            timeframe=self.strategy["timeframe"],
            count=300
        )

        if candles is None or candles.empty:
            print("No candle data received.")
            return

        if DEBUG:
            print()
            print("=" * 60)
            print("Loaded candles :", len(candles))
            print("=" * 60)

        is_new = self.loader.has_new_candle(candles)
        if not is_new:
            return

        last = candles.iloc[-1]
        print()
        print("=" * 70)
        print("NEW CANDLE RECEIVED")
        print("=" * 70)
        print("Time       :", last["datetime"])
        print("Open       :", last["open"])
        print("High       :", last["high"])
        print("Low        :", last["low"])
        print("Close      :", last["close"])
        print("Volume     :", last["volume"])
        print("=" * 70)

        self.run_strategy(candles)

    # -----------------------------------------------------

    def run_strategy(self, candles):
        # ------------------------------------------
        # Step 1: Calculate Indicators
        # ------------------------------------------
        print()
        print("  [OK] Strategy evaluated")
        try:
            indicator_values = self.indicators.calculate(
                candles,
                self.strategy
            )
        except Exception as e:
            print(f"  [ERROR] Indicator Error: {e}")
            return

        # ------------------------------------------
        # Step 2: Evaluate Conditions
        # ------------------------------------------
        signals = self.conditions.evaluate(
            self.strategy,
            indicator_values,
            verbose=True
        )

        print("  [OK] Signals:", signals)

        # ------------------------------------------
        # Step 3: Get Positions
        # ------------------------------------------
        symbol = self.strategy["symbol"]
        positions = self.broker.positions(symbol)

        print(f"  [OK] Positions checked: {len(positions)} open for {symbol}")

        if DEBUG and positions:
            for i, pos in enumerate(positions):
                if isinstance(pos, dict):
                    print(f"    Position {i}: ticket={pos.get('ticket')} type={pos.get('type')} vol={pos.get('volume')}")
                else:
                    print(f"    Position {i}: {pos}")

        # ------------------------------------------
        # NO POSITION — Open new trade
        # ------------------------------------------
        if len(positions) == 0:
            if signals.get("buy"):
                print()
                print("=" * 70)
                print("  [OK] BUY SIGNAL DETECTED")
                print("=" * 70)

                try:
                    result = self.orders.open_buy(self.strategy)
                    self._print_order_result("BUY", result)
                except Exception as e:
                    print(f"  [ERROR] BUY order failed: {e}")
                    import traceback
                    traceback.print_exc()
                return

            elif signals.get("sell"):
                print()
                print("=" * 70)
                print("  [OK] SELL SIGNAL DETECTED")
                print("=" * 70)

                try:
                    result = self.orders.open_sell(self.strategy)
                    self._print_order_result("SELL", result)
                except Exception as e:
                    print(f"  [ERROR] SELL order failed: {e}")
                    import traceback
                    traceback.print_exc()
                return

            else:
                print("  [WAIT] No entry signal — waiting...")
                return

        # ------------------------------------------
        # POSITION EXISTS — Check for exit/reverse
        # ------------------------------------------
        position = positions[0]

        if isinstance(position, dict):
            side = position.get("side")
            pos_type = position.get("type", 0)
        else:
            side = getattr(position, "side", None)
            pos_type = getattr(position, "type", 0)

        if side:
            is_buy = (str(side).upper() == "BUY")
        elif self.broker_name == "angelone":
            is_buy = (str(position.get("side", "")).upper() == "BUY") if isinstance(position, dict) else False
        else:
            is_buy = (pos_type == 0)  # 0 is MT5 POSITION_TYPE_BUY

        # =====================================================
        # BUY POSITION ACTIVE
        # =====================================================
        if is_buy:
            self._print_position("BUY", position)

            # Duplicate check: don't open another BUY
            if signals.get("buy"):
                print("  [WARN] Already in BUY position — skipping duplicate BUY signal")
                return

            if signals.get("exit_buy"):
                print()
                print("  -> EXIT BUY SIGNAL")
                try:
                    result = self.orders.close_position(symbol)
                    print("  [OK] BUY position closed")
                    print("  Result:", result)
                except Exception as e:
                    print(f"  [ERROR] Close failed: {e}")
                    import traceback
                    traceback.print_exc()
                return

            if signals.get("sell"):
                print()
                print("  -> REVERSING BUY -> SELL")
                try:
                    result = self.orders.reverse_to_sell(self.strategy)
                    self._print_order_result("SELL (reverse)", result)
                except Exception as e:
                    print(f"  [ERROR] Reverse failed: {e}")
                    import traceback
                    traceback.print_exc()
                return

            print("  [WAIT] Holding BUY position")
            return

        # =====================================================
        # SELL POSITION ACTIVE
        # =====================================================
        self._print_position("SELL", position)

        # Duplicate check: don't open another SELL
        if signals.get("sell"):
            print("  [WARN] Already in SELL position — skipping duplicate SELL signal")
            return

        if signals.get("exit_sell"):
            print()
            print("  -> EXIT SELL SIGNAL")
            try:
                result = self.orders.close_position(symbol)
                print("  [OK] SELL position closed")
                print("  Result:", result)
            except Exception as e:
                print(f"  [ERROR] Close failed: {e}")
                import traceback
                traceback.print_exc()
            return

        if signals.get("buy"):
            print()
            print("  -> REVERSING SELL -> BUY")
            try:
                result = self.orders.reverse_to_buy(self.strategy)
                self._print_order_result("BUY (reverse)", result)
            except Exception as e:
                print(f"  [ERROR] Reverse failed: {e}")
                import traceback
                traceback.print_exc()
            return

        print("  [WAIT] Holding SELL position")
        return

    # --------------------------------------------------
    # Helper: Print position details
    # --------------------------------------------------
    def _print_position(self, side, position):
        print()
        print("=" * 70)
        print(f"  {side} POSITION ACTIVE")
        print("=" * 70)

        if self.broker_name == "mt5":
            if isinstance(position, dict):
                print(f"    Ticket      : {position.get('ticket')}")
                print(f"    Volume      : {position.get('volume')}")
                print(f"    Open Price  : {position.get('price_open')}")
                print(f"    Current     : {position.get('price_current')}")
                print(f"    Profit      : {round(float(position.get('profit', 0) or 0), 2)}")
            else:
                print(f"    Ticket      : {getattr(position, 'ticket', '?')}")
                print(f"    Volume      : {getattr(position, 'volume', '?')}")
                print(f"    Open Price  : {getattr(position, 'price_open', '?')}")
                print(f"    Current     : {getattr(position, 'price_current', '?')}")
                print(f"    Profit      : {round(float(getattr(position, 'profit', 0) or 0), 2)}")
        else:
            if isinstance(position, dict):
                print(f"    Order ID    : {position.get('orderid')}")
                print(f"    Quantity    : {position.get('qty')}")
                print(f"    Entry Price : {position.get('price')}")
                print(f"    PnL         : {position.get('pnl')}")
            else:
                print(f"    Position    : {position}")

        print("=" * 70)

    # --------------------------------------------------
    # Helper: Print order result
    # --------------------------------------------------
    def _print_order_result(self, side, result):
        if result is None:
            print(f"  ✗ {side} order returned None")
            return

        if isinstance(result, dict):
            retcode = result.get("retcode")
            print()
            print("=" * 70)
            if retcode == 10009:  # TRADE_RETCODE_DONE
                print(f"  ✓ {side} ORDER EXECUTED SUCCESSFULLY")
            else:
                print(f"  ⚠ {side} ORDER RESULT (retcode={retcode})")
            print("=" * 70)
            print(f"    Ticket      : {result.get('order') or result.get('ticket')}")
            print(f"    Price       : {result.get('price') or result.get('entry')}")
            print(f"    Volume      : {result.get('volume') or result.get('qty')}")
            print(f"    Retcode     : {result.get('retcode')}")
            print(f"    Comment     : {result.get('comment')}")
            print(f"    Deal        : {result.get('deal')}")
            req = result.get("request")
            if isinstance(req, dict):
                print(f"    SL          : {req.get('sl')}")
                print(f"    TP          : {req.get('tp')}")
            print("=" * 70)
        else:
            print(f"  {side} result: {result}")