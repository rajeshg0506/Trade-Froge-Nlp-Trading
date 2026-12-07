from rest_framework.views import APIView
from rest_framework.response import Response

from .models import BrokerAccount
from .services import BrokerConnectionService
from .utils import encrypt


from rest_framework.permissions import AllowAny

class ConnectBrokerView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        broker = request.data.get("broker")

        credentials = {
            key: request.data.get(key)
            for key in request.data.keys()
            if key != "broker"
        }

        print("=" * 60)
        print("REQUEST DATA:", request.data)
        print("CREDENTIALS:", credentials)
        print("=" * 60)

        try:
            service = BrokerConnectionService.connect(
                broker,
                credentials
            )
        except Exception as e:
            print(f"Error connecting broker {broker}: {e}")
            return Response(
                {"connected": False, "message": str(e), "error": str(e)},
                status=400
            )

        if hasattr(request, "user") and request.user and request.user.is_authenticated:
            if broker == "mt5":
                BrokerAccount.objects.update_or_create(
                    user=request.user,
                    broker=broker,
                    defaults={
                        "login": credentials.get("login", ""),
                        "password": encrypt(credentials.get("password", "")),
                        "server": credentials.get("server", ""),
                        "connected": True,
                    },
                )
            else:
                BrokerAccount.objects.update_or_create(
                    user=request.user,
                    broker=broker,
                    defaults={
                        "client_id": credentials.get("client_code") or credentials.get("client_id", ""),
                        "api_key": encrypt(credentials.get("api_key", "")),
                        "password": encrypt(credentials.get("password") or credentials.get("pin", "") or credentials.get("api_secret", "")),
                        "api_secret": encrypt(credentials.get("api_secret", "")),
                        "totp_secret": encrypt(credentials.get("totp_secret", "")),
                        "connected": True,
                    },
                )

        if broker == "mt5":
            account = service.account_info()
        else:
            account = service.get_account_info()

        return Response({
            "connected": True,
            "broker": broker,
            "message": "Broker connected successfully",
            "account": account
        })


class DisconnectBrokerView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        broker = request.data["broker"]

        BrokerAccount.objects.filter(

            user=request.user,

            broker=broker

        ).update(

            connected=False

        )

        return Response({

            "success": True

        })


class BrokerStatusView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        brokers = BrokerAccount.objects.filter(

            user=request.user

        )

        return Response([

            {

                "broker": b.broker,

                "connected": b.connected

            }

            for b in brokers

        ])


class BrokerAccountView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        broker = request.GET["broker"]

        service = BrokerConnectionService.get(broker)

        return Response(

            service.account_info()

        )


class BrokerPositionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        broker = request.GET["broker"]

        symbol = request.GET.get("symbol")

        service = BrokerConnectionService.get(broker)

        return Response(

            service.positions(symbol)

        )


class BrokerOrdersView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):

        broker = request.GET["broker"]

        service = BrokerConnectionService.get(broker)

        return Response(

            service.orders()

        )


class TestBrokerView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):

        broker = request.data["broker"]

        credentials = dict(request.data)

        credentials.pop("broker", None)

        BrokerConnectionService.connect(

            broker,

            credentials

        )

        return Response({

            "success": True

        })


import threading
import time

class AutoTradeState:
    running_sessions = {}


class AutoTradeBrokerView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        broker = str(request.data.get("broker") or "mt5").lower()
        symbol = str(request.data.get("symbol") or "EURUSD").upper()
        count = int(request.data.get("count") or 2)

        session_id = f"{broker}_{symbol}"
        if session_id in AutoTradeState.running_sessions and AutoTradeState.running_sessions[session_id].get("status") == "RUNNING":
            return Response({
                "success": True,
                "message": f"Auto-trade sequence already running for {symbol} ({AutoTradeState.running_sessions[session_id].get('current_trade')}/{count} trades)",
                "session": AutoTradeState.running_sessions[session_id]
            })

        t = threading.Thread(target=self._run_2_broker_trades, args=(session_id, broker, symbol, count), daemon=True)
        t.start()

        return Response({
            "success": True,
            "message": f"Live Broker Auto-Trader initiated! Executing {count} live trades sequentially on {broker.upper()}.",
            "session_id": session_id,
            "status": "RUNNING"
        })

    def get(self, request):
        symbol = str(request.GET.get("symbol") or "EURUSD").upper()
        broker = str(request.GET.get("broker") or "mt5").lower()
        session_id = f"{broker}_{symbol}"
        data = AutoTradeState.running_sessions.get(session_id, {"status": "IDLE"})
        return Response(data)

    def _run_2_broker_trades(self, session_id, broker_name, symbol, max_trades=2):
        from engine.order import Order
        from paper_trading.models import PaperPosition

        session = {
            "status": "RUNNING",
            "current_trade": 1,
            "max_trades": max_trades,
            "symbol": symbol,
            "broker": broker_name,
            "completed_trades": 0,
        }
        AutoTradeState.running_sessions[session_id] = session

        try:
            service = BrokerConnectionService.get(broker_name)
            for trade_num in range(1, max_trades + 1):
                session["current_trade"] = trade_num
                print(f"⚡ LIVE BROKER AUTO-TRADER: Starting Trade {trade_num}/{max_trades} for {symbol} on {broker_name.upper()}")

                tick = service.tick(symbol)
                ask = float(tick.get("ask", 0.0) or tick.get("last_price", 1.1535))
                bid = float(tick.get("bid", 0.0) or tick.get("last_price", 1.1535))

                is_forex = symbol.endswith("USD") or any(p in symbol for p in ["EURUSD", "GBPUSD", "USDCHF"])
                sl_pct = 0.005 if is_forex else 0.01
                tp_pct = 0.01 if is_forex else 0.02
                precision = 5 if is_forex else 2

                sl_price = round(ask * (1.0 - sl_pct), precision)
                tp_price = round(ask * (1.0 + tp_pct), precision)

                order = Order(
                    symbol=symbol,
                    side="BUY",
                    quantity=1.0 if not is_forex else 0.1,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    comment=f"AutoTrade Live Trade {trade_num}/{max_trades}"
                )

                res = service.buy(order)
                print(f"⚡ Live Broker Trade {trade_num} Executed: {res}")

                PaperPosition.objects.create(
                    symbol=symbol,
                    side="BUY",
                    quantity=1.0 if not is_forex else 0.1,
                    entry_price=ask,
                    current_price=ask,
                    stop_loss=sl_price,
                    take_profit=tp_price,
                    closed=False
                )

                for _ in range(24):
                    time.sleep(5)
                    pos_list = service.positions(symbol) if hasattr(service, "positions") else []
                    if not pos_list:
                        break

                session["completed_trades"] = trade_num
                time.sleep(3)

            session["status"] = "COMPLETED"
            print(f"✓ LIVE BROKER AUTO-TRADER: Successfully executed all {max_trades} live trades for {symbol}.")
        except Exception as e:
            session["status"] = "ERROR"
            session["error"] = str(e)
            print(f"✗ Live Broker Auto-Trader error: {e}")


class BrokerClosePositionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        broker = str(request.data.get("broker") or "mt5").lower()
        order_id = request.data.get("order_id") or request.data.get("ticket")
        symbol = request.data.get("symbol")

        res = None
        for b_name in [broker, "mt5", "metatrader", "angelone", "zerodha", "upstox"]:
            try:
                service = BrokerConnectionService.get(b_name)
                res = service.close_position(symbol or order_id)
                if res:
                    break
            except Exception:
                pass

        return Response({"success": True, "result": res})


class BrokerListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            list(
                BrokerConnectionService._instances.keys()
            )
        )