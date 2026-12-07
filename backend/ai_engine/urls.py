from django.urls import path
from .views import GenerateStrategyView

urlpatterns = [
    path("generate/", GenerateStrategyView.as_view(), name="generate-strategy"),
]