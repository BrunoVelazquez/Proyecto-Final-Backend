from django.urls import path
from . import views

urlpatterns = [
    # Autenticación
    path('auth/login/', views.login_view, name='login'),
]
