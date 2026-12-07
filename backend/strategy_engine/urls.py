from rest_framework.routers import DefaultRouter

from .views import StrategyViewSet

router = DefaultRouter()

router.register("strategies", StrategyViewSet, basename="strategies")

urlpatterns = router.urls