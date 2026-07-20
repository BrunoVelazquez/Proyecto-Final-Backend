from django.urls import path
from . import views

urlpatterns = [
    path('register',    views.register_view,    name='auth_register'),
    path('login',       views.login_view,        name='auth_login'),
    path('me',          views.me_view,            name='auth_me'),
    path('test-email',  views.test_email_view,   name='auth_test_email'),
]
