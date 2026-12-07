from django.db import models
from django.conf import settings

class Strategy(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    strategy_name = models.CharField(max_length=200)
    market = models.CharField(max_length=50)
    symbol = models.CharField(max_length=50)
    timeframe = models.CharField(max_length=50)

    prompt = models.TextField()

    generated_strategy = models.TextField(blank=True)

    python_code = models.TextField(blank=True)
    pine_script_code = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.strategy_name
