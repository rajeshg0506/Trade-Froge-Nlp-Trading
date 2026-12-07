from django.contrib import admin
from django.urls import path, include
from django.urls import include

from market_data.views import CandleDataView

urlpatterns = [
    path("admin/", admin.site.urls),

    path("api/users/", include("users.urls")),
    path("api/ai/", include("ai_engine.urls")),
    path("api/backtest/", include("backtesting.urls")),
    path("api/backtesting/data/", CandleDataView.as_view(), name="backtesting-data"),
    path("api/market/", include("market_data.urls")),
    path("api/", include("strategy_engine.urls")),
    path("api/deploy/", include("deploy.urls")),

    path("api/paper/", include("paper_trading.urls")),  
    path("api/brokers/", include("broker_accounts.urls")),
]