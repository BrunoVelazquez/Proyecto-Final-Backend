from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from .managers import UserManager


class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom User model.
    Uses email as the login identifier.
    Password is encrypted automatically by Django's AbstractBaseUser.set_password().
    """
    name       = models.CharField(max_length=150)
    email      = models.EmailField(unique=True, db_index=True)
    # 'password' field is inherited from AbstractBaseUser (hashed via PBKDF2-SHA256)
    is_active  = models.BooleanField(default=True)
    is_staff   = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD  = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        db_table = 'users'
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f'{self.name} <{self.email}>'
