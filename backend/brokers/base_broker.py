from abc import ABC, abstractmethod


class BaseBroker(ABC):

    @abstractmethod
    def connect(self, credentials=None):
        pass


    @abstractmethod
    def disconnect(self):
        pass

    @abstractmethod
    def account_info(self):
        pass

    @abstractmethod
    def positions(self, symbol=None):
        pass

    @abstractmethod
    def orders(self):
        pass

    @abstractmethod
    def symbol_info(self, symbol):
        pass

    @abstractmethod
    def tick(self, symbol):
        pass

    @abstractmethod
    def buy(self, order):
        pass

    @abstractmethod
    def sell(self, order):
        pass

    @abstractmethod
    def close_position(self, ticket):
        pass

    @abstractmethod
    def candles(self, symbol, timeframe, count):
        pass

    @abstractmethod
    def balance(self):
        pass

    @abstractmethod
    def equity(self):
        pass

    @abstractmethod
    def margin(self):
        pass