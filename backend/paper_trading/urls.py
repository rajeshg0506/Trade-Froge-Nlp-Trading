from django.urls import path
from .views import (
    PortfolioView,
    PositionsView,
    PlaceOrderView,
    ClosePositionView,
    ClearPositionsView,
)

urlpatterns = [
    path("portfolio/", PortfolioView.as_view(), name="paper-portfolio"),
    path("positions/", PositionsView.as_view(), name="paper-positions"),
    path("order/", PlaceOrderView.as_view(), name="paper-order"),
    path("close/<int:pk>/", ClosePositionView.as_view(), name="paper-close"),
    path("clear/", ClearPositionsView.as_view(), name="paper-clear"),
]