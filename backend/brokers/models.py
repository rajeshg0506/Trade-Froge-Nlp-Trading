from django.db import models
from django.conf import settings


class BrokerConnection(models.Model):

    BROKERS = [

        ("mt5","MT5"),
        ("angelone","Angel One"),
        ("zerodha","Zerodha"),
        ("upstox","Upstox"),
        ("dhan","Dhan"),
        ("fyers","Fyers"),
        ("shoonya","Shoonya"),
        ("aliceblue","Alice Blue"),
        ("breeze","ICICI Breeze"),
        ("binance","Binance"),
        ("bybit","Bybit"),
        ("oanda","OANDA"),
        ("alpaca","Alpaca"),
        ("ibkr","IBKR"),
        ("tradier","Tradier"),

    ]

    user=models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    broker=models.CharField(
        max_length=30,
        choices=BROKERS
    )

    credentials=models.JSONField()

    connected=models.BooleanField(
        default=False
    )

    created_at=models.DateTimeField(
        auto_now_add=True
    )

    updated_at=models.DateTimeField(
        auto_now=True
    )

    class Meta:

        unique_together=("user","broker")

    def __str__(self):

        return f"{self.user.username} - {self.broker}"