from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .officer_views import PendingAccountsView, VerifyAccountView
from .views import (
    GeographyView, LoginView, LogoutView, MeView, RegisterView, VerifyLoginOTPView,
)


urlpatterns = [
    path('geography/', GeographyView.as_view(), name='geography'),
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', LoginView.as_view(), name='login'),
    path('login/verify/', VerifyLoginOTPView.as_view(), name='login-verify'),
    path('refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', MeView.as_view(), name='me'),
    path('officer/accounts/pending/', PendingAccountsView.as_view(), name='pending-accounts'),
    path('officer/accounts/<int:pk>/verify/', VerifyAccountView.as_view(), name='verify-account'),
    path('officer/voters/pending/', PendingAccountsView.as_view(), name='pending-voters'),
    path('officer/voters/<int:pk>/verify/', VerifyAccountView.as_view(), name='verify-voter'),
]