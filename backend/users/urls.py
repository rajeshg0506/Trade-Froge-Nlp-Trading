from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    RegisterView,
    LoginView,
    GoogleLoginView,
    SetUsernameView,
    CheckUsernameView,
    ProfileView,
    LogoutView,
)

urlpatterns = [
    path("register/",         RegisterView.as_view(),      name="register"),
    path("login/",            LoginView.as_view(),         name="login"),
    path("google-login/",     GoogleLoginView.as_view(),   name="google-login"),
    path("set-username/",     SetUsernameView.as_view(),   name="set-username"),
    path("check-username/",   CheckUsernameView.as_view(), name="check-username"),
    path("logout/",           LogoutView.as_view(),        name="logout"),
    path("profile/",          ProfileView.as_view(),       name="profile"),
    path("token/refresh/",    TokenRefreshView.as_view(),  name="token_refresh"),
]