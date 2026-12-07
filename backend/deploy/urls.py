from django.urls import path

from .views import deploy_strategy, stop_strategy

urlpatterns = [
    path(
        "deploy/",
        deploy_strategy,
        name="deploy_strategy"
    ),
    path(
        "stop/",
        stop_strategy,
        name="stop_strategy"
    ),
]
