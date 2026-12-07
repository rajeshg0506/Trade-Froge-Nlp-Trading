from django.db import models


class PaperPortfolio(models.Model):
    balance = models.FloatField(default=1000000)
    equity = models.FloatField(default=1000000)
    available_margin = models.FloatField(default=1000000)
    used_margin = models.FloatField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PaperPosition(models.Model):
    SIDE_CHOICES = [
        ("BUY", "BUY"),
        ("SELL", "SELL"),
    ]

    symbol = models.CharField(max_length=50)
    side = models.CharField(max_length=4, choices=SIDE_CHOICES)

    quantity = models.FloatField()
    entry_price = models.FloatField()
    current_price = models.FloatField(default=0)

    stop_loss = models.FloatField()
    take_profit = models.FloatField()

    pnl = models.FloatField(default=0)

    opened_at = models.DateTimeField(auto_now_add=True)
    closed = models.BooleanField(default=False)