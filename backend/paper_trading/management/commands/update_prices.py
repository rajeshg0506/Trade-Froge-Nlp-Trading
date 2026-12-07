from django.core.management.base import BaseCommand
import time

from paper_trading.services.price_updater import PriceUpdater


class Command(BaseCommand):
    help = "Update paper trading prices"

    def handle(self, *args, **kwargs):

        updater = PriceUpdater("angelone")

        self.stdout.write(self.style.SUCCESS("Price updater started"))

        while True:
            try:
                updater.update()
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"PriceUpdater Exception: {e}"))
            time.sleep(3)