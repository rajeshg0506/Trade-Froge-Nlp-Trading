from market_data.services import MarketDataService

service = MarketDataService()

count = service.download_instruments()

print(f"Downloaded {count} instruments")