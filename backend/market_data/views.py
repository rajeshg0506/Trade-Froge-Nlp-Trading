from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
import yfinance as yf
import pandas as pd


class CandleDataView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        symbol = request.GET.get("symbol", "RELIANCE").upper().strip()
        interval = request.GET.get("interval", "5m").lower().strip()

        clean_sym = symbol.replace("NSE:", "").replace("BSE:", "").replace("FX:", "").replace("BINANCE:", "").replace("INDEX:", "")
        if clean_sym in ["NIFTY", "NIFTY50", "NIFTY 50", "NIFTY1!"]:
            ticker = "^NSEI"
        elif clean_sym in ["BANKNIFTY", "NIFTYBANK", "BANKNIFTY1!"]:
            ticker = "^NSEBANK"
        elif clean_sym in ["FINNIFTY", "FINNIFTY1!"]:
            ticker = "NIFTY_FIN_SERVICE.NS"
        elif clean_sym.endswith("USD") and len(clean_sym) == 6:
            ticker = f"{clean_sym}=X"
        elif "BTC" in clean_sym or "ETH" in clean_sym or "SOL" in clean_sym:
            ticker = f"{clean_sym.replace('USDT', 'USD')}-USD"
        else:
            ticker = f"{clean_sym}.NS" if not clean_sym.endswith(".NS") and not any(c in clean_sym for c in ["=", "-"]) else clean_sym

        yf_interval_map = {
            "1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "60m", "1d": "1d", "d": "1d", "day": "1d"
        }
        yf_int = yf_interval_map.get(interval, "5m")
        period = "7d" if yf_int == "1m" else ("60d" if yf_int in ["5m", "15m", "30m", "60m"] else "2y")

        try:
            df = yf.download(ticker, period=period, interval=yf_int, progress=False, auto_adjust=False)
            if df is not None and not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)

                candles = []
                for idx, row in df.iterrows():
                    open_val = float(row.get("Open", 0))
                    high_val = float(row.get("High", 0))
                    low_val = float(row.get("Low", 0))
                    close_val = float(row.get("Close", 0))
                    vol_val = float(row.get("Volume", 0))

                    if close_val > 0:
                        candles.append({
                            "datetime": str(idx),
                            "open": open_val,
                            "high": high_val,
                            "low": low_val,
                            "close": close_val,
                            "volume": vol_val,
                        })
                if candles:
                    return Response(candles)
        except Exception as e:
            print(f"Error fetching yfinance candles for {ticker}: {e}")

        return Response([])
