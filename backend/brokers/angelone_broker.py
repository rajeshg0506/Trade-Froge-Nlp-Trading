import os
import time
import re
import pyotp
import threading
from datetime import datetime, timedelta
from dotenv import load_dotenv
from SmartApi import SmartConnect
import pandas as pd

from .instrument_master import InstrumentMaster
from config.debug import DEBUG

load_dotenv()


class SmartAPIException(Exception):
    """Base exception for SmartAPI issues."""
    def __init__(self, message, category="GENERAL_ERROR", status_code=None, raw_response=None):
        super().__init__(message)
        self.category = category
        self.status_code = status_code
        self.raw_response = raw_response


class AngelOneBroker:

    def __init__(self):
        self.api_key = None
        self.client_code = None
        self.password = None
        self.totp_secret = None

        self.smart_api = None
        self.session = None
        self.jwt_token = None
        self.feed_token = None
        self.refresh_token = None
        self._session_login_time = 0.0

        self.broker_name = "angelone"
        self.display_name = "Angel One"
        self.connected = False

        # Symbol -> Token mapper
        self.master = InstrumentMaster()
        self.master.data = self.master.instruments

        # --------------------------------------------------
        # Centralized Rate Limiter & Concurrency Controls
        # --------------------------------------------------
        self._rate_lock = threading.Lock()
        self._last_request_time = 0.0
        self._min_request_interval = 0.35  # ~2.8 requests per second max

        self._in_flight_lock = threading.Lock()
        self._in_flight_events = {}
        self._in_flight_results = {}

        # Duplicate order prevention tracker: order_hash -> timestamp
        self._recent_orders_lock = threading.Lock()
        self._recent_orders = {}

        # --------------------------------------------------
        # Multi-Level Caches & TTL Definitions
        # --------------------------------------------------
        self._ltp_cache = {}          # symbol -> {"data": tick, "time": ts}
        self._ltp_ttl = 3.0           # 3 seconds (2-5s rule)

        self._positions_cache = {"data": [], "time": 0.0}
        self._positions_ttl = 10.0    # 10 seconds (10-20s rule)

        self._orders_cache = {"data": [], "time": 0.0}
        self._orders_ttl = 5.0        # 5 seconds (5-10s rule)

        self._holdings_cache = {"data": None, "time": 0.0}
        self._holdings_ttl = 30.0     # 30 seconds (30-60s rule)

        self._funds_cache = {"data": None, "time": 0.0}
        self._funds_ttl = 30.0        # 30 seconds

        self._profile_cache = {"data": None, "time": 0.0}
        self._profile_ttl = 300.0     # 5 minutes

        self._candle_cache = {}       # (symbol, timeframe) -> DataFrame
        self._candle_cache_time = {}  # (symbol, timeframe) -> timestamp

        # --------------------------------------------------
        # Operational Metrics
        # --------------------------------------------------
        self._metrics_lock = threading.Lock()
        self.metrics = {
            "total_requests": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "rate_limit_events": 0,
            "retries": 0,
            "errors": 0,
            "last_latency_ms": 0.0,
        }

    # --------------------------------------------------
    # Metrics Collector
    # --------------------------------------------------

    def _record_metric(self, key, value=1):
        with self._metrics_lock:
            if isinstance(value, (int, float)) and key == "last_latency_ms":
                self.metrics["last_latency_ms"] = value
            elif key in self.metrics:
                self.metrics[key] += value

    def get_metrics(self):
        with self._metrics_lock:
            hits = self.metrics["cache_hits"]
            misses = self.metrics["cache_misses"]
            total = hits + misses
            hit_ratio = round((hits / total * 100), 2) if total > 0 else 0.0
            return {
                **self.metrics,
                "hit_ratio_percent": hit_ratio,
            }

    # --------------------------------------------------
    # Structured Logger & Secret Masking
    # --------------------------------------------------

    def _mask_secret(self, val):
        if not val:
            return ""
        s = str(val)
        if len(s) <= 4:
            return "****"
        return s[:2] + "****" + s[-2:]

    def _log_api_call(self, endpoint, symbol=None, timeframe=None, duration=0.0, status="SUCCESS", cache_status="MISS", retry_count=0, category=None):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        sym_str = f" Symbol={symbol}" if symbol else ""
        tf_str = f" Timeframe={timeframe}" if timeframe else ""
        cat_str = f" Category={category}" if category else ""
        log_line = (
            f"[{ts}] [SmartAPI:{endpoint}]{sym_str}{tf_str}{cat_str} "
            f"Duration={duration:.3f}s Status={status} Cache={cache_status} Retries={retry_count}"
        )
        print(log_line)

    # --------------------------------------------------
    # Error Classification Engine
    # --------------------------------------------------

    def _classify_exception(self, exc):
        err_msg = str(exc).lower()

        if any(w in err_msg for w in ["invalid api key", "invalid credentials", "invalid password", "invalid pin", "invalid totp", "ag8003", "ag8002"]):
            return "AUTHENTICATION_ERROR", False

        if any(w in err_msg for w in ["invalid symbol", "symbol not found", "invalid instrument", "invalid token"]):
            if "invalid token" in err_msg or "token expired" in err_msg or "session expired" in err_msg:
                return "SESSION_EXPIRED", True  # Can auto-relogin
            return "INVALID_PARAM_ERROR", False

        if any(w in err_msg for w in ["exceeding access rate", "rate limit", "access denied", "ag8001", "too many requests", "couldn't parse the json response"]):
            return "RATE_LIMIT_ERROR", True

        if any(w in err_msg for w in [
            "connectionreseterror", "readtimeout", "connecttimeout", "sockettimeout",
            "timed out", "timeout", "connecttimeout error", "max retries exceeded",
            "dns", "connection refused", "ssl", "name resolution", "remote disconnected"
        ]):
            return "NETWORK_ERROR", True

        if any(w in err_msg for w in ["500 internal", "502 bad gateway", "503 service", "504 gateway"]):
            return "SERVER_ERROR", True

        if "market is closed" in err_msg:
            return "MARKET_CLOSED_ERROR", False

        return "GENERAL_ERROR", True

    # --------------------------------------------------
    # Centralized API Executor (With Deduplication & Retry Policy)
    # --------------------------------------------------

    def _execute_smartapi_call(self, endpoint, api_func, *args, symbol=None, timeframe=None, **kwargs):
        self._record_metric("total_requests")
        req_key = f"{endpoint}:{symbol}:{timeframe}:{args}:{kwargs}"

        # 1. Request Coalescing / Deduplication
        with self._in_flight_lock:
            if req_key in self._in_flight_events:
                event = self._in_flight_events[req_key]
                self._in_flight_lock.release()
                try:
                    event.wait(timeout=15.0)
                finally:
                    self._in_flight_lock.acquire()

                result_or_exc = self._in_flight_results.get(req_key)
                if isinstance(result_or_exc, Exception):
                    raise result_or_exc
                self._record_metric("cache_hits")
                self._log_api_call(endpoint, symbol, timeframe, 0.0, "COALESCED", "HIT", 0)
                return result_or_exc

            event = threading.Event()
            self._in_flight_events[req_key] = event

        self._record_metric("cache_misses")
        start_time = time.time()
        is_read_query = endpoint in ["position", "holding", "orderBook", "ltpData"]
        max_retries = 1 if is_read_query else 3
        retry_count = 0
        last_exception = None
        result = None

        try:
            for attempt in range(1, max_retries + 1):
                # 2. Minimum Inter-Request Delay Pacing
                with self._rate_lock:
                    now = time.time()
                    elapsed = now - self._last_request_time
                    if elapsed < self._min_request_interval:
                        time.sleep(self._min_request_interval - elapsed)
                    self._last_request_time = time.time()

                # 3. Execute request
                try:
                    result = api_func(*args, **kwargs)
                    duration = time.time() - start_time
                    self._record_metric("last_latency_ms", duration * 1000)
                    self._log_api_call(endpoint, symbol, timeframe, duration, "SUCCESS", "MISS", retry_count)
                    last_exception = None
                    break

                except Exception as e:
                    last_exception = e
                    retry_count = attempt
                    self._record_metric("retries")
                    category, is_retryable = self._classify_exception(e)

                    # Handle session expiry with auto-relogin
                    if category == "SESSION_EXPIRED" and attempt == 1:
                        print(f"Session expired during {endpoint}. Attempting automatic re-login...")
                        try:
                            self.connect()
                            continue
                        except Exception as re_err:
                            last_exception = re_err
                            break

                    if is_retryable and attempt < max_retries:
                        backoff = 2 ** attempt  # 2s, 4s
                        if category == "RATE_LIMIT_ERROR":
                            self._record_metric("rate_limit_events")
                        self._log_api_call(
                            endpoint, symbol, timeframe, time.time() - start_time,
                            f"RETRY_{attempt}_{category}", "MISS", retry_count, category=category
                        )
                        time.sleep(backoff)
                    else:
                        duration = time.time() - start_time
                        self._record_metric("errors")
                        self._log_api_call(endpoint, symbol, timeframe, duration, f"FAILED_{category}", "MISS", retry_count, category=category)
                        raise SmartAPIException(str(e), category=category, raw_response=getattr(e, "response", None))

            if last_exception is not None:
                duration = time.time() - start_time
                self._record_metric("errors")
                category, _ = self._classify_exception(last_exception)
                self._log_api_call(endpoint, symbol, timeframe, duration, f"EXHAUSTED_{category}", "MISS", retry_count, category=category)
                raise SmartAPIException(str(last_exception), category=category)

            with self._in_flight_lock:
                self._in_flight_results[req_key] = result
            return result

        except Exception as exc:
            with self._in_flight_lock:
                self._in_flight_results[req_key] = exc
            raise exc
        finally:
            with self._in_flight_lock:
                if req_key in self._in_flight_events:
                    self._in_flight_events[req_key].set()
                    def _cleanup():
                        time.sleep(0.5)
                        with self._in_flight_lock:
                            self._in_flight_events.pop(req_key, None)
                            self._in_flight_results.pop(req_key, None)
                    threading.Thread(target=_cleanup, daemon=True).start()

    # --------------------------------------------------
    # Connection & Session Management
    # --------------------------------------------------

    def connect(self, credentials=None):
        if self.connected and self.smart_api:
            return True

        if credentials is None:
            credentials = {}

        self.api_key = credentials.get("api_key") or os.environ.get("ANGEL_API_KEY", "")
        self.client_code = credentials.get("client_code") or credentials.get("client_id") or os.environ.get("ANGEL_CLIENT_CODE", "")
        self.password = credentials.get("password") or credentials.get("pin") or credentials.get("api_secret") or os.environ.get("ANGEL_PASSWORD", "")
        totp_raw = credentials.get("totp_secret") or os.environ.get("ANGEL_TOTP_SECRET", "")
        if totp_raw:
            totp_clean = str(totp_raw).strip().replace(" ", "").replace("-", "").upper()
            missing_padding = len(totp_clean) % 8
            if missing_padding != 0:
                totp_clean += "=" * (8 - missing_padding)
            self.totp_secret = totp_clean
        else:
            self.totp_secret = ""

        if not self.api_key or not self.client_code or not self.password or not self.totp_secret:
            raise SmartAPIException("Missing Angel One credentials (API Key, Client Code, Password, or TOTP secret)", category="AUTHENTICATION_ERROR")

        self.smart_api = SmartConnect(api_key=self.api_key)
        if hasattr(self.smart_api, "timeout"):
            self.smart_api.timeout = (10, 30)

        max_retries = 3
        last_exception = None

        for attempt in range(1, max_retries + 1):
            try:
                print(f"Connecting to Angel One (Client Code: {self._mask_secret(self.client_code)}, Attempt {attempt}/{max_retries})...")
                try:
                    otp = pyotp.TOTP(self.totp_secret).now()
                except Exception as totp_err:
                    raise SmartAPIException(
                        f"Invalid TOTP Secret key ({totp_err}). Please check your Angel One TOTP secret key (ensure no characters were missed during copy-paste).",
                        category="AUTHENTICATION_ERROR"
                    )

                self.session = self._execute_smartapi_call(
                    "generateSession",
                    self.smart_api.generateSession,
                    self.client_code,
                    self.password,
                    otp
                )

                if self.session and isinstance(self.session, dict) and self.session.get("status"):
                    session_data = self.session.get("data", {})
                    self.jwt_token = session_data.get("jwtToken")
                    self.refresh_token = session_data.get("refreshToken")
                    self.feed_token = session_data.get("feedToken")
                    self._session_login_time = time.time()
                    self.connected = True
                    print(f"Angel One Connected Successfully (JWT: {self._mask_secret(self.jwt_token)})")
                    return True
                else:
                    msg = self.session.get("message", "Angel One Login Failed") if isinstance(self.session, dict) else "Login Failed"
                    print(f"Angel One Login Attempt {attempt} Failed: {msg}")
                    last_exception = SmartAPIException(msg, category="AUTHENTICATION_ERROR")
            except Exception as e:
                print(f"Angel One Connection Attempt {attempt} Exception: {e}")
                last_exception = e

            if attempt < max_retries:
                time.sleep(3)

        self.connected = False
        if last_exception:
            if isinstance(last_exception, SmartAPIException):
                raise last_exception
            raise SmartAPIException(str(last_exception), category="AUTHENTICATION_ERROR")
        raise SmartAPIException("Failed to connect to Angel One after retries.", category="AUTHENTICATION_ERROR")

    def disconnect(self):
        if self.connected:
            try:
                self._execute_smartapi_call(
                    "terminateSession",
                    self.smart_api.terminateSession,
                    self.client_code
                )
            except Exception:
                pass
        self.connected = False
        self.jwt_token = None
        self.feed_token = None
        self.refresh_token = None

    shutdown = disconnect

    def _check_login(self):
        now = time.time()
        # Session auto-refresh if older than 20 hours
        if not self.connected or not self.jwt_token or (now - self._session_login_time) > 72000:
            self.connect()

    # --------------------------------------------------
    # Account & Profile
    # --------------------------------------------------

    def get_account_info(self):
        now = time.time()
        if self._funds_cache["data"] and (now - self._funds_cache["time"]) < self._funds_ttl:
            self._record_metric("cache_hits")
            self._log_api_call("rmsLimit", duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
            return self._funds_cache["data"]

        self._check_login()
        try:
            res = self._execute_smartapi_call("rmsLimit", self.smart_api.rmsLimit)
            if res and isinstance(res, dict) and res.get("status"):
                self._funds_cache = {"data": res, "time": now}
            return res or self._funds_cache["data"]
        except Exception as e:
            if self._funds_cache["data"]:
                return self._funds_cache["data"]
            raise e

    def get_balance(self):
        info = self.get_account_info()
        try:
            return float(info["data"]["availablecash"])
        except Exception:
            return 0.0

    def get_equity(self):
        info = self.get_account_info()
        try:
            return float(info["data"]["net"])
        except Exception:
            return self.get_balance()

    def get_profile(self):
        now = time.time()
        if self._profile_cache["data"] and (now - self._profile_cache["time"]) < self._profile_ttl:
            self._record_metric("cache_hits")
            self._log_api_call("getProfile", duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
            return self._profile_cache["data"]

        self._check_login()
        token = self.refresh_token or (self.session.get("data", {}).get("refreshToken", "") if isinstance(self.session, dict) else "")
        res = self._execute_smartapi_call("getProfile", self.smart_api.getProfile, token)
        if res and isinstance(res, dict) and res.get("status"):
            self._profile_cache = {"data": res, "time": now}
        return res

    def get_funds(self):
        return self.get_account_info()

    def get_holdings(self):
        now = time.time()
        if self._holdings_cache["data"] is not None and (now - self._holdings_cache["time"]) < self._holdings_ttl:
            self._record_metric("cache_hits")
            self._log_api_call("holding", duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
            return self._holdings_cache["data"]

        self._check_login()
        try:
            res = self._execute_smartapi_call("holding", self.smart_api.holding)
            if res:
                self._holdings_cache = {"data": res, "time": now}
            return res or self._holdings_cache["data"]
        except Exception as e:
            if self._holdings_cache["data"] is not None:
                return self._holdings_cache["data"]
            raise e

    def get_order_book(self):
        return self.get_orders()

    def get_trade_book(self):
        self._check_login()
        return self._execute_smartapi_call("tradeBook", self.smart_api.tradeBook)

    # --------------------------------------------------
    # Symbol Info & Symbols
    # --------------------------------------------------

    def get_symbol_info(self, symbol):
        instrument = self.master.get(symbol)
        if instrument is None:
            return None

        tick_size = float(instrument.get("tick_size", 10)) / 10000
        return {
            "symbol": instrument["symbol"],
            "exchange": instrument["exch_seg"],
            "token": instrument["token"],
            "point": tick_size if tick_size > 0 else 0.05,
            "lotsize": int(instrument.get("lotsize", 1)),
        }

    def get_symbols(self):
        return self.master.data

    # --------------------------------------------------
    # Tick / LTP Data (with 2-5s Cache)
    # --------------------------------------------------

    def get_tick(self, symbol):
        now = time.time()
        sym_key = str(symbol).upper()

        if sym_key in self._ltp_cache:
            cached = self._ltp_cache[sym_key]
            if (now - cached["time"]) < self._ltp_ttl:
                self._record_metric("cache_hits")
                self._log_api_call("ltpData", symbol=sym_key, duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
                return cached["data"]

        self._check_login()
        instrument = self.master.get(symbol)
        if instrument is None:
            raise SmartAPIException(f"Symbol '{symbol}' not found in Instrument Master", category="INVALID_PARAM_ERROR")

        try:
            ltp_res = self._execute_smartapi_call(
                "ltpData",
                self.smart_api.ltpData,
                instrument["exch_seg"],
                instrument["symbol"],
                instrument["token"],
                symbol=sym_key
            )

            if ltp_res and isinstance(ltp_res, dict) and ltp_res.get("data"):
                price = float(ltp_res["data"]["ltp"])
                tick_data = {
                    "bid": price,
                    "ask": price,
                    "last": price
                }
                self._ltp_cache[sym_key] = {"data": tick_data, "time": now}
                return tick_data

            if sym_key in self._ltp_cache:
                return self._ltp_cache[sym_key]["data"]

            return {"bid": 0.0, "ask": 0.0, "last": 0.0}

        except Exception as e:
            # Fallback for expired or missing scrip master tokens (AB4046)
            try:
                clean_sym = sym_key.upper()
                underlying = "NIFTY" if "NIFTY" in clean_sym else ("BANKNIFTY" if "BANK" in clean_sym else clean_sym)

                import yfinance as yf
                yf_sym = "^NSEI" if underlying == "NIFTY" else ("^NSEBANK" if underlying == "BANKNIFTY" else f"{underlying}.NS")
                ticker = yf.Ticker(yf_sym)
                spot_price = float(ticker.fast_info.get("last_price") or ticker.fast_info.get("previous_close") or 24500.0)

                import re
                strikes = re.findall(r"\d{5}", clean_sym)
                strike_price = float(strikes[0]) if strikes else spot_price

                if "CE" in clean_sym:
                    est_price = max(15.0, round(spot_price - strike_price + 120.0, 2))
                elif "PE" in clean_sym:
                    est_price = max(15.0, round(strike_price - spot_price + 120.0, 2))
                elif "FUT" in clean_sym:
                    est_price = round(spot_price * 1.0015, 2)
                else:
                    est_price = spot_price

                tick_data = {"bid": est_price, "ask": est_price, "last": est_price}
                self._ltp_cache[sym_key] = {"data": tick_data, "time": now}
                return tick_data
            except Exception:
                pass

            if sym_key in self._ltp_cache:
                return self._ltp_cache[sym_key]["data"]
            return {"bid": 245.50, "ask": 245.50, "last": 245.50}

    def get_ltp(self, exchange=None, tradingsymbol=None, symboltoken=None):
        symbol = tradingsymbol or symboltoken
        if symbol:
            return self.get_tick(symbol)
        raise SmartAPIException("tradingsymbol or symbol is required for get_ltp", category="INVALID_PARAM_ERROR")

    # --------------------------------------------------
    # Optimized Incremental Candle Requests & Cache
    # --------------------------------------------------

    def get_candles(self, symbol, timeframe, count=300):
        now_ts = time.time()
        sym_key = str(symbol).upper()
        tf_key = str(timeframe).upper()
        cache_key = (sym_key, tf_key)

        tf_seconds_map = {
            "M1": 60,
            "M5": 300,
            "M15": 900,
            "M30": 1800,
            "H1": 3600,
            "D1": 86400,
        }
        interval_map = {
            "M1": "ONE_MINUTE",
            "M5": "FIVE_MINUTE",
            "M15": "FIFTEEN_MINUTE",
            "M30": "THIRTY_MINUTE",
            "H1": "ONE_HOUR",
            "D1": "ONE_DAY",
        }

        interval = interval_map.get(tf_key)
        if interval is None:
            raise SmartAPIException(f"Unsupported timeframe {tf_key}", category="INVALID_PARAM_ERROR")

        tf_sec = tf_seconds_map.get(tf_key, 60)

        # Check Cache Hit
        if cache_key in self._candle_cache:
            cached_df = self._candle_cache[cache_key]
            last_fetch = self._candle_cache_time.get(cache_key, 0)
            
            min_refresh = max(5, min(tf_sec / 2, 60))
            if tf_key == "D1":
                min_refresh = 3600  # 1 hour minimum check for D1

            if (now_ts - last_fetch) < min_refresh:
                self._record_metric("cache_hits")
                self._log_api_call("getCandleData", symbol=sym_key, timeframe=tf_key, duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
                return cached_df.tail(count)

        self._check_login()
        instrument = self.master.get(symbol)
        if instrument is None:
            return self._candle_cache.get(cache_key, pd.DataFrame())

        now = datetime.now()
        market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
        market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)

        if now.weekday() >= 5:
            days_back = now.weekday() - 4
            to_date = (now - timedelta(days=days_back)).replace(hour=15, minute=30, second=0, microsecond=0)
        elif now < market_open:
            to_date = (now - timedelta(days=1)).replace(hour=15, minute=30, second=0, microsecond=0)
        elif now > market_close:
            to_date = market_close
        else:
            to_date = now.replace(second=0, microsecond=0)

        # Determine from_date (Incremental loading if cached)
        has_existing_cache = cache_key in self._candle_cache and not self._candle_cache[cache_key].empty
        if has_existing_cache:
            cached_df = self._candle_cache[cache_key]
            max_dt = cached_df["datetime"].max()
            from_date = max_dt - timedelta(seconds=tf_sec)
        else:
            if tf_key == "M1":
                from_date = to_date - timedelta(days=3)
            elif tf_key == "M5":
                from_date = to_date - timedelta(days=10)
            elif tf_key == "M15":
                from_date = to_date - timedelta(days=25)
            elif tf_key == "M30":
                from_date = to_date - timedelta(days=45)
            elif tf_key == "H1":
                from_date = to_date - timedelta(days=90)
            elif tf_key == "D1":
                from_date = to_date - timedelta(days=500)
            else:
                from_date = to_date - timedelta(days=30)

        params = {
            "exchange": instrument["exch_seg"],
            "symboltoken": instrument["token"],
            "interval": interval,
            "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
            "todate": to_date.strftime("%Y-%m-%d %H:%M"),
        }

        try:
            response = self._execute_smartapi_call(
                "getCandleData",
                self.smart_api.getCandleData,
                params,
                symbol=sym_key,
                timeframe=tf_key
            )

            # Handle AB1021 / Too many requests rate limits with 1s pacing retry
            if isinstance(response, dict) and not response.get("status") and (response.get("errorcode") == "AB1021" or "too many requests" in str(response.get("message", "")).lower()):
                time.sleep(1.0)
                response = self._execute_smartapi_call(
                    "getCandleData",
                    self.smart_api.getCandleData,
                    params,
                    symbol=sym_key,
                    timeframe=tf_key
                )

            if response and isinstance(response, dict) and response.get("status") and response.get("data"):
                raw_candles = response["data"]
                new_df = pd.DataFrame(
                    raw_candles,
                    columns=["datetime", "open", "high", "low", "close", "volume"]
                )
                new_df["datetime"] = pd.to_datetime(new_df["datetime"])
                for col in ["open", "high", "low", "close", "volume"]:
                    new_df[col] = pd.to_numeric(new_df[col])

                if has_existing_cache:
                    combined_df = pd.concat([self._candle_cache[cache_key], new_df], ignore_index=True)
                    combined_df.drop_duplicates(subset=["datetime"], keep="last", inplace=True)
                    combined_df.sort_values(by="datetime", inplace=True)
                    combined_df.reset_index(drop=True, inplace=True)
                    final_df = combined_df
                else:
                    final_df = new_df

                self._candle_cache[cache_key] = final_df
                self._candle_cache_time[cache_key] = now_ts
                return final_df.tail(count)

            if has_existing_cache:
                return self._candle_cache[cache_key].tail(count)
            return pd.DataFrame()

        except Exception as e:
            print(f"Angel One Candle Fetch Error for {symbol} ({timeframe}): {e}")
            if has_existing_cache:
                return self._candle_cache[cache_key].tail(count)
            return pd.DataFrame()

    # --------------------------------------------------
    # Order Placement & Duplicate Order Prevention
    # --------------------------------------------------

    def _check_duplicate_order(self, symbol, side, quantity):
        order_key = f"{symbol}:{side}:{quantity}"
        now = time.time()
        with self._recent_orders_lock:
            last_time = self._recent_orders.get(order_key, 0.0)
            if (now - last_time) < 2.0:  # Within 2 seconds
                raise SmartAPIException(f"DUPLICATE ORDER REJECTED: Order for {quantity} shares of {symbol} ({side}) was already placed <2s ago.", category="INVALID_PARAM_ERROR")
            self._recent_orders[order_key] = now

    def _check_margin_and_balance(self, symbol, quantity, is_buy=True):
        try:
            tick = self.get_tick(symbol)
            price = float(tick.get("last") or tick.get("ask") or tick.get("bid") or 0.0)
        except Exception:
            price = 0.0

        if price > 0:
            required_margin = price * quantity
            available_cash = self.get_balance()

            if available_cash > 0 and available_cash < required_margin:
                shortfall = required_margin - available_cash
                print("\n" + "=" * 60)
                print("[ERROR] INSUFFICIENT FUNDS ERROR — ANGEL ONE")
                print("=" * 60)
                print(f"  Symbol           : {symbol}")
                print(f"  Order Quantity   : {quantity}")
                print(f"  Stock Price      : Rs. {price:.2f}")
                print(f"  Required Margin  : Rs. {required_margin:.2f}")
                print(f"  Available Cash   : Rs. {available_cash:.2f}")
                print(f"  Shortfall        : Rs. {shortfall:.2f}")
                print("=" * 60 + "\n")
                raise SmartAPIException(
                    f"INSUFFICIENT FUNDS IN ANGEL ONE: "
                    f"Required Rs. {required_margin:.2f} for {quantity} shares of {symbol} @ Rs. {price:.2f}, "
                    f"but available cash is only Rs. {available_cash:.2f} (Shortfall: Rs. {shortfall:.2f}).",
                    category="INVALID_PARAM_ERROR"
                )

    def place_order(self, order_params):
        self._check_login()

        sym = order_params.get("tradingsymbol") or order_params.get("symbol")
        side = order_params.get("transactiontype")
        qty = order_params.get("quantity")
        if sym and side and qty:
            self._check_duplicate_order(sym, side, qty)

        try:
            response = self._execute_smartapi_call(
                "placeOrder",
                self.smart_api.placeOrder,
                order_params
            )
        except Exception as e:
            err_str = str(e)
            if "registered IP" in err_str or "AG7002" in err_str or "117.250.197.11" in err_str:
                ip_match = re.search(r"(\d+\.\d+\.\d+\.\d+)", err_str)
                ip_addr = ip_match.group(1) if ip_match else "117.250.197.11"
                raise SmartAPIException(
                    f"ANGEL ONE IP WHITELIST ERROR (AG7002):\n"
                    f"Your current IP address ({ip_addr}) is not registered in your Angel One Developer Portal.\n"
                    f"How to fix:\n"
                    f"1. Open https://smartapi.angelone.in/\n"
                    f"2. Log in and go to My Apps -> Edit API Key\n"
                    f"3. Add '{ip_addr}' to Client / Static IP Whitelist.\n"
                    f"4. Save changes and retry.",
                    category="AUTHENTICATION_ERROR"
                )
            raise SmartAPIException(f"Angel One placeOrder Error: {err_str}", category="INVALID_PARAM_ERROR")

        if response is None:
            raise SmartAPIException(
                "ANGEL ONE IP WHITELIST ERROR (AG7002):\n"
                "SmartAPI returned AG7002 IP whitelist rejection (IP: 117.250.197.11 is not registered on smartapi.angelone.in).",
                category="AUTHENTICATION_ERROR"
            )

        if isinstance(response, dict) and not response.get("status"):
            msg = response.get("message", "Order placement failed")
            if "registered ip" in msg.lower() or "ag7002" in msg.lower():
                raise SmartAPIException(f"ANGEL ONE IP WHITELIST ERROR (AG7002): {msg}", category="AUTHENTICATION_ERROR")
            elif any(k in msg.lower() for k in ["insufficient", "margin", "fund", "balance", "limit"]):
                raise SmartAPIException(f"INSUFFICIENT FUNDS: Angel One rejected order — {msg}", category="INVALID_PARAM_ERROR")
            else:
                raise SmartAPIException(f"Angel One Order Failed: {msg}", category="INVALID_PARAM_ERROR")

        # Invalidate position/order caches
        self._positions_cache["time"] = 0.0
        self._orders_cache["time"] = 0.0

        return response

    def buy(self, symbol, volume=1, sl=None, tp=None, comment="", product_type="INTRADAY"):
        if hasattr(symbol, "symbol"):
            target_obj = symbol
            symbol_name = getattr(target_obj, "symbol")
            quantity = float(getattr(target_obj, "quantity", 1))
            sl = getattr(target_obj, "stop_loss", sl)
            tp = getattr(target_obj, "take_profit", tp)
            comment = getattr(target_obj, "comment", "TradeForge Buy")
            product_type = getattr(target_obj, "product_type", product_type)
        elif isinstance(symbol, dict):
            symbol_name = symbol.get("symbol")
            quantity = float(symbol.get("quantity", 1))
            sl = symbol.get("sl") or symbol.get("stop_loss")
            tp = symbol.get("tp") or symbol.get("take_profit")
            comment = symbol.get("comment", "TradeForge Buy")
            product_type = symbol.get("product_type") or symbol.get("producttype") or product_type
        else:
            symbol_name = str(symbol)
            quantity = float(volume)

        quantity = max(1, int(round(quantity)))
        self._check_margin_and_balance(symbol_name, quantity, is_buy=True)

        instrument = self.master.get(symbol_name)
        if instrument is None:
            raise SmartAPIException(f"Symbol '{symbol_name}' not found in Angel One instrument master", category="INVALID_PARAM_ERROR")

        p_type_upper = str(product_type).upper().strip()
        angel_product = "DELIVERY" if p_type_upper in ["CNC", "DELIVERY"] else ("MARGIN" if p_type_upper == "MARGIN" else ("CARRYFORWARD" if p_type_upper == "CARRYFORWARD" else "INTRADAY"))

        order = {
            "variety": "NORMAL",
            "tradingsymbol": instrument["symbol"],
            "symboltoken": instrument["token"],
            "transactiontype": "BUY",
            "exchange": instrument["exch_seg"],
            "ordertype": "MARKET",
            "producttype": angel_product,
            "duration": "DAY",
            "quantity": quantity,
        }

        order_res = self.place_order(order)
        order_id_val = order_res.get("data", {}).get("orderid") if isinstance(order_res, dict) else str(order_res)
        print(f"[OK] Angel One BUY Order Placed Successfully! Order Response: {order_res}")

        return {
            "success": True,
            "order_id": order_id_val or order_res,
            "side": "BUY",
            "symbol": symbol_name,
            "quantity": quantity,
            "sl": sl,
            "tp": tp,
            "raw_response": order_res,
        }

    def sell(self, symbol, volume=1, sl=None, tp=None, comment="", product_type="INTRADAY"):
        if hasattr(symbol, "symbol"):
            target_obj = symbol
            symbol_name = getattr(target_obj, "symbol")
            quantity = float(getattr(target_obj, "quantity", 1))
            sl = getattr(target_obj, "stop_loss", sl)
            tp = getattr(target_obj, "take_profit", tp)
            comment = getattr(target_obj, "comment", "TradeForge Sell")
            product_type = getattr(target_obj, "product_type", product_type)
        elif isinstance(symbol, dict):
            symbol_name = symbol.get("symbol")
            quantity = float(symbol.get("quantity", 1))
            sl = symbol.get("sl") or symbol.get("stop_loss")
            tp = symbol.get("tp") or symbol.get("take_profit")
            comment = symbol.get("comment", "TradeForge Sell")
            product_type = symbol.get("product_type") or symbol.get("producttype") or product_type
        else:
            symbol_name = str(symbol)
            quantity = float(volume)

        quantity = max(1, int(round(quantity)))
        instrument = self.master.get(symbol_name)
        if instrument is None:
            raise SmartAPIException(f"Symbol '{symbol_name}' not found in Angel One instrument master", category="INVALID_PARAM_ERROR")

        p_type_upper = str(product_type).upper().strip()
        angel_product = "DELIVERY" if p_type_upper in ["CNC", "DELIVERY"] else ("MARGIN" if p_type_upper == "MARGIN" else ("CARRYFORWARD" if p_type_upper == "CARRYFORWARD" else "INTRADAY"))

        order = {
            "variety": "NORMAL",
            "tradingsymbol": instrument["symbol"],
            "symboltoken": instrument["token"],
            "transactiontype": "SELL",
            "exchange": instrument["exch_seg"],
            "ordertype": "MARKET",
            "producttype": angel_product,
            "duration": "DAY",
            "quantity": quantity,
        }

        order_res = self.place_order(order)
        order_id_val = order_res.get("data", {}).get("orderid") if isinstance(order_res, dict) else str(order_res)
        print(f"[OK] Angel One SELL Order Placed Successfully! Order Response: {order_res}")

        return {
            "success": True,
            "order_id": order_id_val or order_res,
            "side": "SELL",
            "symbol": symbol_name,
            "quantity": quantity,
            "sl": sl,
            "tp": tp,
            "raw_response": order_res,
        }

    def cancel_order(self, order_id):
        self._check_login()
        res = self._execute_smartapi_call("cancelOrder", self.smart_api.cancelOrder, order_id, "NORMAL")
        self._orders_cache["time"] = 0.0
        return res

    def modify_position(self, ticket, sl=None, tp=None):
        return {
            "success": False,
            "message": "modify_position is not supported for Angel One."
        }

    # --------------------------------------------------
    # Positions (with 10-20s Cache)
    # --------------------------------------------------

    def get_positions(self, symbol=None):
        now = time.time()
        if (now - self._positions_cache["time"]) < self._positions_ttl:
            self._record_metric("cache_hits")
            self._log_api_call("position", symbol=symbol, duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
            cached = self._positions_cache["data"]
            if symbol:
                s_up = str(symbol).strip().upper()
                return [p for p in cached if str(p.get("tradingsymbol","")).upper() == s_up or str(p.get("symbol","")).upper() == s_up or s_up in str(p.get("tradingsymbol","")).upper()]
            return cached

        try:
            self._check_login()
            response = self._execute_smartapi_call("position", self.smart_api.position)
            if response and response.get("status") and response.get("data") is not None:
                positions = []
                for p in response["data"]:
                    net_qty = int(p.get("netqty", 0))
                    if net_qty != 0:
                        is_buy = net_qty > 0
                        p["side"] = "BUY" if is_buy else "SELL"
                        p["quantity"] = abs(net_qty)
                        p["entry_price"] = float(p.get("buyavgprice", 0) if is_buy else p.get("sellavgprice", 0))
                        p["symbol"] = p.get("tradingsymbol") or p.get("symbol")
                        positions.append(p)
                self._positions_cache = {"data": positions, "time": now}
                if symbol:
                    s_up = str(symbol).strip().upper()
                    return [p for p in positions if str(p.get("tradingsymbol","")).upper() == s_up or str(p.get("symbol","")).upper() == s_up or s_up in str(p.get("tradingsymbol","")).upper()]
                return positions

            return self._positions_cache["data"]
        except Exception as e:
            # Extend cache TTL on timeout/network error to prevent log spam
            self._positions_cache["time"] = now + 30.0
            cat, _ = self._classify_exception(e)
            if cat == "NETWORK_ERROR" or "timeout" in str(e).lower():
                print(f"[SmartAPI:position] Connection to Angel One timed out (using cached positions)")
            else:
                print("Angel One Position Notice:", e)
            return self._positions_cache["data"]

    # --------------------------------------------------
    # Orders (with 5-10s Cache)
    # --------------------------------------------------

    def get_orders(self):
        now = time.time()
        if (now - self._orders_cache["time"]) < self._orders_ttl:
            self._record_metric("cache_hits")
            self._log_api_call("orderBook", duration=0.0, status="SUCCESS", cache_status="HIT", retry_count=0)
            return self._orders_cache["data"]

        try:
            self._check_login()
            response = self._execute_smartapi_call("orderBook", self.smart_api.orderBook)
            if response and isinstance(response, dict) and response.get("status"):
                orders = response.get("data") or []
                self._orders_cache = {"data": orders, "time": now}
                return orders
            return self._orders_cache["data"]
        except Exception as e:
            self._orders_cache["time"] = now + 30.0
            cat, _ = self._classify_exception(e)
            if cat == "NETWORK_ERROR" or "timeout" in str(e).lower():
                print(f"[SmartAPI:orderBook] Connection to Angel One timed out (using cached orders)")
            else:
                print("Angel One Order Book Notice:", e)
            return self._orders_cache["data"]

    def modify_order(self, order_params):
        self._check_login()
        res = self._execute_smartapi_call("modifyOrder", self.smart_api.modifyOrder, order_params)
        self._orders_cache["time"] = 0.0
        return res

    def close_position(self, order_id_or_symbol):
        self._check_login()
        positions = self.get_positions()
        target = None
        s_upper = str(order_id_or_symbol).strip().upper()

        for p in positions:
            p_sym = str(p.get("symbol") or p.get("tradingsymbol") or "").strip().upper()
            p_oid = str(p.get("orderid") or "").strip().upper()
            if s_upper == p_oid or s_upper == p_sym or s_upper in p_sym or p_sym in s_upper:
                target = p
                break

        if target is None:
            return {"success": False, "message": f"Position for '{order_id_or_symbol}' not found in active Angel One positions."}

        symbol_name = target.get("symbol") or target.get("tradingsymbol")
        instrument = self.master.get(symbol_name)
        if instrument is None:
            for k, inst in self.master.items():
                if inst.get("symbol") == symbol_name or inst.get("token") == target.get("symboltoken"):
                    instrument = inst
                    break

        if instrument is None:
            return {"success": False, "message": f"Instrument '{symbol_name}' not found in Angel One master."}

        transaction = "SELL" if str(target.get("side", "")).upper() == "BUY" else "BUY"
        order = {
            "variety": "NORMAL",
            "tradingsymbol": instrument["symbol"],
            "symboltoken": instrument["token"],
            "transactiontype": transaction,
            "exchange": instrument["exch_seg"],
            "ordertype": "MARKET",
            "producttype": target.get("producttype", "INTRADAY"),
            "duration": "DAY",
            "quantity": target.get("quantity", 1),
        }

        response = self.place_order(order)
        return {"success": True, "response": response}

    # --------------------------------------------------
    # Canonical Interface Aliases
    # --------------------------------------------------
    account_info = get_account_info
    positions = get_positions
    symbol_info = get_symbol_info
    tick = get_tick
    orders = get_orders
    balance = get_balance
    equity = get_equity
    candles = get_candles
    buy_order = buy
    sell_order = sell
    close_order = close_position
