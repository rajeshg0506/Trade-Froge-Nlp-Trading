# TradeForge — NLP-Based Algorithmic Trading Platform

TradeForge is a full-stack algorithmic trading platform built with **Django REST Framework** and **React**. It converts plain-English trading ideas into structured strategy rules (or TradingView Pine Script) via LLMs, runs vectorized historical backtests with quantitative performance analytics, and deploys strategies to simulated paper trading or live broker execution.

---

## Key Features

- **Natural Language Strategy Generation (`backend/ai_engine/`)**
  - Converts natural language descriptions into structured JSON strategy definitions (entry/exit rules, indicators, and risk parameters) or TradingView Pine Script (`deployment_target="tradingview"`).
  - Supports **Google Gemini** (`GeminiProvider`) as the primary LLM provider with automatic fallback to **OpenRouter** (`OpenRouterProvider`).
  - Exports generated strategy JSON files to `backend/generated/strategies/` and Pine Script exports to `backend/generated/exports/`.

- **Vectorized Backtesting & Quantitative Analytics (`backend/backtesting/`)**
  - Fetches historical OHLCV market data via `yfinance` (`HistoricalDataLoader`), including vectorized intraday candle synthesis for multi-year intraday backtests (`> 60` days).
  - Supports stocks (US & Indian NSE/BSE `.NS`/`.BO` symbols), Forex (`=X`), Crypto (`-USD`), Commodities/Futures (`=F`), and Indices (`^NSEI`, `^NSEBANK`, `^GSPC`, etc.) with automatic currency detection (`INR`/`USD`/`GBP`/`JPY`/`HKD`).
  - Simulates trades with intrabar stop-loss/take-profit checks, commission, slippage, and long/short execution (`BacktestEngine`).
  - Computes 25+ performance metrics (`QuantitativeMetricsCalculator`), including Total Return, Net Profit, Win Rate, Profit Factor, Expectancy, Risk/Reward Ratio, Max Drawdown, Sharpe Ratio, Sortino Ratio, Calmar Ratio, Recovery Factor, and win/loss streaks.

- **Multi-Broker Connectivity (`backend/brokers/`, `backend/broker_accounts/`)**
  - Stores broker credentials encrypted at rest using Fernet symmetric encryption (`BrokerAccount` + `BROKER_ENCRYPTION_KEY`).
  - Implemented Python broker adapters:
    - **MetaTrader 5** (`MT5Broker`): Account info, live ticks, positions, orders, candles, and order execution via the `MetaTrader5` package.
    - **Angel One SmartAPI** (`AngelOneBroker`): TOTP login (`pyotp`), rate limiting, multi-level TTL caching, duplicate-order protection, and `InstrumentMaster` token lookup.
    - **Zerodha Kite Connect** (`ZerodhaBroker`): Order placement and quotes via `kiteconnect` with `yfinance` tick fallback.
  - Frontend credential forms are also provided under `frontend/src/components/broker/` for MetaTrader 5, Angel One, Zerodha, Upstox, Binance, Bybit, Alpaca, Breeze, Alice Blue, Dhan, Fyers, IBKR, OANDA, Shoonya, and Tradier.

- **Paper & Live Strategy Deployment (`backend/deploy/`, `backend/engine/`, `backend/paper_trading/`)**
  - Generates runnable Python strategy scripts from broker templates (`TemplateEngine` in `backend/deploy/template_engine.py`) into `backend/deploy/services/generated_strategies/` and runs them as background subprocesses via `backend/deploy/services/run_strategy.py`.
  - **Paper Trading (`PaperStrategyRunner`, `PaperEngine`)**: Simulates positions and portfolio margin/balance in SQLite (`PaperPortfolio`, `PaperPosition`) using live broker ticks or `yfinance` quotes.
  - **Live Trading (`StrategyRunner`)**: Connects to the user's configured broker account, checks market trading hours (Indian equities IST 09:15–15:30, 24/7 Crypto, 24/5 Forex), evaluates indicators/conditions on live candles, and routes orders through `OrderManager` or `AngelOrderManager`.

- **Authentication & Dashboard UI (`backend/users/`, `frontend/`)**
  - Custom `User` model (`AbstractUser`) with JWT authentication, refresh token rotation/blacklisting (`rest_framework_simplejwt`), and Google OAuth sign-in (`GoogleLoginView`).
  - React SPA with dark/light theme support (`ThemeContext`), strategy generator, backtesting charts (`recharts`), analytics dashboard (drawdown, monthly returns heatmap, trade P&L distribution), running strategy monitor, strategy history, order book, and user profile.

---

## Project Structure

```text
nlp-trading-strategy-generator/
├── backend/
│   ├── ai_engine/              # LLM strategy generation (Gemini & OpenRouter), parsing, export
│   ├── analytics_app/          # Analytics Django app scaffold
│   ├── backtesting/            # Historical data loader, indicator calculator, BacktestEngine, metrics
│   ├── broker_accounts/        # Encrypted BrokerAccount model, connection service, broker API views
│   ├── brokers/                # Broker adapters (MT5, Angel One, Zerodha) & InstrumentMaster
│   ├── config/                 # Django settings, root URL routing, WSGI/ASGI
│   ├── data/                   # Instrument master JSON data
│   ├── deploy/                 # Strategy template engine, deployment endpoints, runner launcher
│   ├── engine/                 # Live execution engine (StrategyRunner, order/risk/candle managers)
│   ├── exports/                # Exports Django app scaffold
│   ├── generated/              # Generated strategy JSON & Pine Script/Python exports
│   ├── market_data/            # Candle data API (yfinance) & Angel One instrument downloader
│   ├── paper_trading/          # Paper trading models, portfolio/position APIs, PaperStrategyRunner
│   ├── scheduler/              # Live runner placeholder
│   ├── strategy_engine/        # Strategy CRUD, IndicatorEngine, ConditionEngine
│   ├── users/                  # Custom User model, JWT & Google OAuth endpoints
│   ├── download_instruments.py # Script to fetch Angel One OpenAPIScripMaster.json
│   ├── manage.py
│   └── requirements.txt
└── frontend/
    ├── public/                 # HTML entry point & static assets
    └── src/
        ├── api/                # Axios client with JWT auto-refresh & API helpers
        ├── components/
        │   ├── broker/         # Broker-specific credential forms
        │   ├── common/         # Reusable UI inputs, buttons, badges
        │   ├── deployment/     # DeploymentConfig, BrokerCredentials, TradeSettings
        │   ├── Navbar/
        │   ├── ProtectedRoute/
        │   └── Sidebar/
        ├── context/            # AuthContext (session, login, register, Google OAuth)
        ├── pages/              # Landing, Login, Register, Dashboard, StrategyGenerator,
        │                       # RunningStrategies, Backtesting, Analytics, History, Orders, Profile
        ├── services/           # Broker connection service
        ├── theme/              # Light/dark theme provider & CSS tokens
        └── App.js              # Router & protected layout
```

---

## Tech Stack

- **Backend**: Python, Django 6, Django REST Framework, SimpleJWT, `django-cors-headers`, `cryptography` (Fernet), `pandas`, `numpy`, `yfinance`, `ta`, `google-genai`, `openai`, `MetaTrader5`, `smartapi-python`, `pyotp`, `psutil`, SQLite.
- **Frontend**: React 19, React Router DOM 7, Axios, Recharts 3, React Icons, Create React App (`react-scripts`).

---

## Getting Started

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ and **npm**
- *(Optional, for live broker execution)* MetaTrader 5 terminal (Windows), Angel One SmartAPI credentials, or Zerodha Kite Connect credentials.
- *(Optional, for AI generation)* A Google Gemini API key and/or OpenRouter API key.

### 1. Backend Setup

```bash
cd backend
python -m venv venv
```

Activate the virtual environment:
- **Windows (PowerShell)**:
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
- **macOS / Linux**:
  ```bash
  source venv/bin/activate
  ```

Install dependencies:

```bash
pip install -r requirements.txt
```

> **Notes:**
> - `MetaTrader5` is Windows-only; if installing on Linux/macOS, remove or skip `metatrader5` when running `pip install -r requirements.txt`.
> - `kiteconnect` is an optional import in `backend/brokers/zerodha_broker.py` (falls back to HTTP/Paper mode if not installed); install `pip install kiteconnect` only if using Zerodha Kite Connect live execution.

Create `backend/.env` with your configuration:

```env
SECRET_KEY=your-django-secret-key

# AI Strategy Generation
AI_PROVIDER=gemini
GOOGLE_API_KEY=your-google-gemini-api-key
GOOGLE_MODEL=gemini-2.5-flash
OPENROUTER_API_KEY=your-openrouter-api-key
OPENROUTER_MODEL=openai/gpt-oss-120b:free

# Fernet key for encrypting stored broker credentials (32-byte url-safe base64)
BROKER_ENCRYPTION_KEY=your-fernet-base64-key

# Optional Angel One fallback credentials
ANGEL_API_KEY=
ANGEL_CLIENT_CODE=
ANGEL_PASSWORD=
ANGEL_TOTP_SECRET=
```

*(You can generate a valid Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.)*

Run database migrations and start the Django server:

```bash
python manage.py migrate
python manage.py runserver
```

The backend API runs at `http://127.0.0.1:8000`.

*(Optional)* Download the Angel One instrument master file (`backend/data/instruments.json`):

```bash
python download_instruments.py
```

### 2. Frontend Setup

In a new terminal:

```bash
cd frontend
npm install
```

Create `frontend/.env` from `frontend/.env.example`:

```env
REACT_APP_API_URL=http://127.0.0.1:8000
REACT_APP_GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
```

Start the React development server:

```bash
npm start
```

The frontend runs at `http://localhost:3000` and communicates with `REACT_APP_API_URL` (defaulting to `http://127.0.0.1:8000`).

---

## Deploying to Vercel (Frontend) + Backend Host

The React frontend is configured for **Vercel** via `frontend/vercel.json` (SPA routing rewrites) and `REACT_APP_API_URL`. Because the Django backend spawns background trading subprocesses (`run_strategy.py`), writes to SQLite/disk, and exceeds serverless bundle limits (`pandas`, `numpy`, `yfinance`, instrument master JSONs), host the backend separately on a persistent Python server/VPS (Render, Railway, EC2, or a Windows VPS if using MetaTrader 5).

### 1. Deploy Backend (Render / Railway / VPS)
Set these environment variables on your backend host:
```env
DEBUG=False
SECRET_KEY=your-production-secret-key
ALLOWED_HOSTS=your-backend-domain.com
CORS_ALLOW_ALL_ORIGINS=False
CORS_ALLOWED_ORIGINS=https://your-frontend.vercel.app
BROKER_ENCRYPTION_KEY=your-fernet-base64-key
```

### 2. Deploy Frontend on Vercel
1. Import the GitHub repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Keep Framework Preset as **Create React App** (`npm run build`, output `build`).
4. Add Environment Variables:
   - `REACT_APP_API_URL` = `https://your-backend-domain.com` (no trailing slash)
   - `REACT_APP_GOOGLE_CLIENT_ID` = your Google OAuth Web Client ID (add your Vercel URL to Authorized JavaScript Origins in Google Cloud Console).
5. Deploy.

---

## API Overview

| Prefix | App | Key Endpoints |
| --- | --- | --- |
| `/api/users/` | `users` | `POST register/`, `POST login/`, `POST google-login/`, `POST set-username/`, `GET check-username/`, `POST logout/`, `GET/PUT profile/`, `POST token/refresh/` |
| `/api/ai/` | `ai_engine` | `POST generate/` (generate strategy JSON or Pine Script) |
| `/api/` | `strategy_engine` | `GET/POST/PUT/DELETE strategies/` (`StrategyViewSet`) |
| `/api/backtest/` | `backtesting` | `POST run/` (run historical simulation & metrics) |
| `/api/backtesting/` | `market_data` | `GET data/` (candle data alias) |
| `/api/market/` | `market_data` | `GET candles/` (OHLCV candles via `yfinance`) |
| `/api/deploy/` | `deploy` | `POST deploy/`, `POST stop/` (start/stop background strategy runner) |
| `/api/paper/` | `paper_trading` | `GET portfolio/`, `GET positions/`, `POST order/`, `POST close/<id>/`, `POST clear/` |
| `/api/brokers/` | `broker_accounts` | `POST connect/`, `POST disconnect/`, `POST test/`, `GET status/`, `GET account/`, `GET positions/`, `GET orders/`, `POST close/`, `GET/POST auto-trade/`, `GET list/` |

---

## Running Tests

### Backend

```bash
cd backend
python manage.py test
```

Includes `BacktestingEngineTests` in `backend/backtesting/tests.py` covering indicator pre-calculation, simulation execution, and quantitative metrics calculation.

### Frontend

```bash
cd frontend
npm test
```

---

## Development Notes

- `backend/config/settings.py` is configured for local development (`DEBUG = True`, `CORS_ALLOW_ALL_ORIGINS = True`, SQLite database). Harden `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CORS_ALLOW_ALL_ORIGINS`, and `BROKER_ENCRYPTION_KEY` before any production deployment.
- In `backend/broker_accounts/services.py`, `MT5Broker`, `AngelOneBroker`, and `ZerodhaBroker` have dedicated implementations; `upstox`, `binance`, and other broker keys currently delegate to `ZerodhaBroker` (`backend/brokers/upstocks_broker.py` is empty).
- The `Analytics`, `History`, and `Orders` pages in the frontend persist/read client-side state via `localStorage` (`nlp_last_backtest`, `nlp_strategy_history`, `nlp_activity_log`, `orders`), while `backend/analytics_app/` and `backend/exports/` currently contain scaffolded placeholders.
