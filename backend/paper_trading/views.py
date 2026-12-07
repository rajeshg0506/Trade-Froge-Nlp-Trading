from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny

from .models import PaperPortfolio, PaperPosition
from .serializers import (
    PaperPortfolioSerializer,
    PaperPositionSerializer,
)


class PortfolioView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        portfolio, _ = PaperPortfolio.objects.get_or_create(id=1)
        serializer = PaperPortfolioSerializer(portfolio)
        return Response(serializer.data)


from broker_accounts.services import BrokerConnectionService


class PositionsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        synced_symbols = set()

        # 1. Sync real live positions directly from MT5 / AngelOne broker service if available
        for b_name in ["mt5", "angelone", "zerodha"]:
            try:
                service = BrokerConnectionService.get(b_name)
                broker_pos = service.positions()
                if broker_pos and isinstance(broker_pos, list):
                    for bp in broker_pos:
                        sym = str(bp.get("symbol", "")).upper()
                        if not sym:
                            continue
                        synced_symbols.add(sym)
                        profit_val = float(bp.get("profit") if bp.get("profit") is not None else bp.get("pnl", 0.0))
                        curr_p = float(bp.get("price_current") or bp.get("current_price", 0.0))
                        entry_p = float(bp.get("price_open") or bp.get("entry_price", 0.0))
                        sl_p = float(bp.get("sl") if bp.get("sl") is not None else bp.get("stop_loss", 0.0))
                        tp_p = float(bp.get("tp") if bp.get("tp") is not None else bp.get("take_profit", 0.0))
                        side_str = "SELL" if bp.get("type") == 1 or str(bp.get("side")).upper() == "SELL" else "BUY"
                        qty_val = float(bp.get("volume") or bp.get("quantity") or 1.0)

                        PaperPosition.objects.update_or_create(
                            symbol=sym,
                            closed=False,
                            defaults={
                                "side": side_str,
                                "quantity": qty_val,
                                "entry_price": entry_p if entry_p > 0 else curr_p,
                                "current_price": curr_p if curr_p > 0 else entry_p,
                                "stop_loss": sl_p,
                                "take_profit": tp_p,
                                "pnl": round(profit_val, 2),
                            }
                        )
            except Exception:
                pass

        include_closed = request.GET.get("include_closed") == "true" or request.GET.get("all") == "true"
        if include_closed:
            positions = PaperPosition.objects.all().order_by("-id")[:50]
        else:
            positions = PaperPosition.objects.filter(closed=False)

        # 2. For positions NOT actively synced from live broker feed, compute PnL using broker tick or yfinance
        for pos in positions:
            sym_upper = str(pos.symbol).strip().upper()
            if sym_upper in synced_symbols and not pos.closed:
                # Keep exact live broker PnL!
                continue

            is_forex = sym_upper.endswith("USD") or sym_upper.endswith("EUR") or sym_upper.endswith("GBP") or sym_upper.endswith("JPY") or any(p in sym_upper for p in ["EURUSD", "GBPUSD", "USDCHF", "AUDUSD", "NZDUSD", "USDCAD", "USDJPY"])
            contract_size = 100000.0 if is_forex else 1.0

            try:
                live_p = 0.0
                try:
                    service = BrokerConnectionService.get("mt5")
                    tick = service.tick(sym_upper)
                    is_buy = str(pos.side).upper() == "BUY"
                    live_p = float(tick.get("bid", 0.0) if is_buy else tick.get("ask", 0.0))
                except Exception:
                    pass

                if live_p <= 0.0:
                    import yfinance as yf
                    yf_sym = f"{sym_upper}=X" if is_forex and not sym_upper.endswith("=X") else (f"{sym_upper}.NS" if not sym_upper.endswith(".NS") and not any(c in sym_upper for c in ["=", "-"]) else sym_upper)
                    t = yf.Ticker(yf_sym)
                    live_p = float(t.fast_info["last_price"])

                entry = float(pos.entry_price or live_p)
                qty = float(pos.quantity or 1.0)
                is_buy = str(pos.side).upper() == "BUY"
                pnl = (live_p - entry) * qty * contract_size if is_buy else (entry - live_p) * qty * contract_size
                pos.current_price = live_p
                pos.pnl = round(pnl, 2)
                pos.save()
            except Exception:
                pass

        serializer = PaperPositionSerializer(positions, many=True)
        return Response(serializer.data)


class PlaceOrderView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        sym = str(data.get("symbol", "EURUSD")).upper()
        side = str(data.get("side", "BUY")).upper()
        qty = float(data.get("quantity") or 1.0)
        price = float(data.get("price") or 0.0)
        sl = float(data.get("stop_loss") or 0.0)
        tp = float(data.get("take_profit") or 0.0)

        from engine.order import Order
        is_forex = sym.endswith("USD") or any(p in sym for p in ["EURUSD", "GBPUSD", "USDCHF"])
        order = Order(
            symbol=sym,
            side=side,
            quantity=qty if not is_forex else 0.1,
            stop_loss=sl,
            take_profit=tp,
            comment="Project Order Placement"
        )
        for b_name in ["mt5", "angelone", "zerodha"]:
            try:
                service = BrokerConnectionService.get(b_name)
                if side == "BUY":
                    res = service.buy(order)
                else:
                    res = service.sell(order)
                print(f"[OK] Broker execution result ({b_name}): {res}")
                if res:
                    break
            except Exception as err:
                print(f"Broker order send notice ({b_name}): {err}")

        position = PaperPosition.objects.create(
            symbol=sym,
            side=side,
            quantity=qty,
            entry_price=price,
            current_price=price,
            stop_loss=sl,
            take_profit=tp,
        )

        serializer = PaperPositionSerializer(position)
        return Response(serializer.data)


class ClosePositionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, pk=None):
        position = None
        if pk:
            try:
                position = PaperPosition.objects.get(id=pk, closed=False)
            except PaperPosition.DoesNotExist:
                pass

        if not position:
            symbol_req = request.data.get("symbol", "")
            if symbol_req:
                positions = PaperPosition.objects.filter(symbol__iexact=symbol_req, closed=False)
            else:
                positions = PaperPosition.objects.filter(closed=False)
            if positions.exists():
                position = positions.first()

        sym = position.symbol if position else (request.data.get("symbol") or "EURUSD")
        pnl = float(position.pnl or 0.0) if position else 0.0

        # 1. Close open position directly on connected brokers (MT5, AngelOne, Zerodha, Upstox)
        closed_on_broker = False
        for b_name in ["mt5", "metatrader", "angelone", "zerodha", "upstox"]:
            try:
                service = BrokerConnectionService.get(b_name)
                res = service.close_position(sym)
                if res and isinstance(res, dict) and res.get("retcode") in [10009, 0]:
                    closed_on_broker = True
            except Exception as err:
                print(f"Broker {b_name} close_position notice: {err}")

        # 2. Mark position as closed in PaperPosition DB
        if position:
            position.closed = True
            position.save()

        # 3. Print terminal log banner via PaperConsole
        try:
            from .console import PaperConsole
            PaperConsole.trade_closed(pnl, symbol=sym, broker="METATRADER 5")
        except Exception:
            pass

        # 4. Auto re-execute next paper trade if paper strategy is active & under daily limit (max 3 trades/day)
        from datetime import datetime
        from paper_trading.services.paper_engine import PaperEngine
        today_now = datetime.now().date()
        trades_today = PaperPosition.objects.filter(symbol__iexact=sym, opened_at__date=today_now).count()

        new_auto_trade = None
        if trades_today < 3:
            try:
                service = BrokerConnectionService.get("mt5")
                tick = service.tick(sym) if hasattr(service, "tick") else {}
                ask_p = float(tick.get("ask", 0.0) or tick.get("last_price", 1.1538))
                bid_p = float(tick.get("bid", 0.0) or tick.get("last_price", 1.1538))

                is_forex = sym.endswith("USD") or any(p in sym for p in ["EURUSD", "GBPUSD", "USDCHF"])
                precision = 5 if is_forex else 2
                sl_pct = 0.01 if is_forex else 0.02
                tp_pct = 0.02 if is_forex else 0.04

                side = "SELL"
                entry_p = bid_p if side == "SELL" else ask_p
                sl_p = round(entry_p * (1.0 + sl_pct), precision) if side == "SELL" else round(entry_p * (1.0 - sl_pct), precision)
                tp_p = round(entry_p * (1.0 - tp_pct), precision) if side == "SELL" else round(entry_p * (1.0 + tp_pct), precision)

                new_auto_trade = PaperEngine.execute({
                    "symbol": sym,
                    "side": side,
                    "price": entry_p,
                    "quantity": 1.0 if not is_forex else 0.1,
                    "sl": sl_p,
                    "tp": tp_p,
                })
                print(f"[OK] AUTO RE-EXECUTION ({trades_today + 1}/3 today): Paper {side} order executed for {sym} @ {entry_p}")
            except Exception as auto_err:
                print(f"Auto re-execution notice: {auto_err}")

        return Response({
            "message": f"Position for {sym} closed successfully on project and broker",
            "broker_closed": closed_on_broker,
            "auto_reexecuted": new_auto_trade is not None,
            "trades_today": trades_today + (1 if new_auto_trade else 0)
        })


class ClearPositionsView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        count = PaperPosition.objects.filter(closed=False).update(closed=True)
        return Response({
            "success": True,
            "message": f"Cleared {count} open positions",
            "count": count
        })