from django.urls import path

from .views import (
    ConnectBrokerView,
    DisconnectBrokerView,
    BrokerStatusView,
    BrokerAccountView,
    BrokerPositionsView,
    BrokerOrdersView,
    BrokerListView,
    TestBrokerView,
    BrokerClosePositionView,
    AutoTradeBrokerView,
)

urlpatterns = [

    path("connect/", ConnectBrokerView.as_view()),

    path("disconnect/", DisconnectBrokerView.as_view()),

    path("test/", TestBrokerView.as_view()),

    path("status/", BrokerStatusView.as_view()),

    path("account/", BrokerAccountView.as_view()),

    path("positions/", BrokerPositionsView.as_view()),

    path("orders/", BrokerOrdersView.as_view()),

    path("close/", BrokerClosePositionView.as_view()),

    path("auto-trade/", AutoTradeBrokerView.as_view()),

    path("list/", BrokerListView.as_view()),

]