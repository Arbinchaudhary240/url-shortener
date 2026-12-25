from django.urls import path
from .views import (
    CreateShortURLView,
    redirect_url,
    RegisterView,
    ProfileView,
    ChangePasswordView,
)
from rest_framework_simplejwt.views import TokenRefreshView, TokenObtainPairView

urlpatterns = [
    path('api/auth/register/', RegisterView.as_view(), name='register'),
    path('api/auth/login/', TokenObtainPairView.as_view(), name='login'),
    path('api/auth/profile/', ProfileView.as_view(), name='profile'),
    path('api/auth/change-password/', ChangePasswordView.as_view(), name='change_password'),
    path('api/auth/token/refresh/', TokenRefreshView.as_view(), name='auth_token_refresh'),
    path('api/shorten/', CreateShortURLView.as_view(), name='create_short_url'),
    path('r/<str:short_code>/', redirect_url, name='redirect_url'),
]