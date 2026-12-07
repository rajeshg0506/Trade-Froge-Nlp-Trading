from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class BrokerAccount(models.Model):

    BROKER_CHOICES = [
        ("angelone", "Angel One"),
        ("mt5", "MetaTrader 5"),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="broker_accounts"
    )

    broker = models.CharField(
        max_length=20,
        choices=BROKER_CHOICES
    )

    # Angel One
    client_id = models.CharField(max_length=100, blank=True)
    api_key = models.CharField(max_length=255, blank=True)
    api_secret = models.CharField(max_length=255, blank=True)
    totp_secret = models.CharField(max_length=255, blank=True)

    # MT5
    login = models.CharField(max_length=100, blank=True)
    password = models.CharField(max_length=255, blank=True)
    server = models.CharField(max_length=255, blank=True)

    connected = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "broker")

    def __str__(self):
        return f"{self.user.username} - {self.broker}"