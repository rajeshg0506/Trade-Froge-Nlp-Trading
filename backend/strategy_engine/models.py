from django.db import models
from django.conf import settings


class Strategy(models.Model):

    MARKET_CHOICES = [
        ("stocks", "Stocks"),
        ("forex", "Forex"),
        ("crypto", "Crypto"),
        ("options", "Options"),
        ("futures", "Futures"),
    ]

    STATUS_CHOICES = [
        ("generated", "Generated"),
        ("backtested", "Backtested"),
        ("downloaded", "Downloaded"),
        ("deployed", "Deployed"),
        ("running", "Running"),
        ("stopped", "Stopped"),
    ]

    DEPLOYMENT_CHOICES = [
        ("none", "None"),
        ("upstox", "Upstox"),
        ("zerodha", "Zerodha"),
        ("angelone", "Angel One"),
        ("dhan", "Dhan"),
        ("fyers", "Fyers"),
        ("tradingview", "TradingView"),
        ("binance", "Binance"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="strategies"
    )

    name = models.CharField(max_length=255)

    original_prompt = models.TextField()

    strategy_json = models.JSONField()

    market = models.CharField(
        max_length=20,
        choices=MARKET_CHOICES
    )

    deployment_target = models.CharField(
        max_length=30,
        choices=DEPLOYMENT_CHOICES,
        default="none"
    )

    symbol = models.CharField(max_length=50)

    timeframe = models.CharField(max_length=20)

    generated_python = models.TextField(blank=True)

    generated_pinescript = models.TextField(blank=True)

    total_return = models.FloatField(default=0)

    win_rate = models.FloatField(default=0)

    total_trades = models.IntegerField(default=0)

    max_drawdown = models.FloatField(default=0)

    sharpe_ratio = models.FloatField(default=0)

    final_portfolio_value = models.FloatField(default=100000)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="generated"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name
