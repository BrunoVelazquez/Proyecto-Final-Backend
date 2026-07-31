from django.db import models
from django.contrib.auth.hashers import make_password, check_password

class User(models.Model):
    nombre = models.CharField(max_length=200)
    mail = models.EmailField(unique=True, db_index=True)
    password = models.CharField(max_length=255)
    
    # Required by DRF's IsAuthenticated permission class
    @property
    def is_authenticated(self):
        return True

    def set_password(self, raw_password):
        self.password = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(raw_password, self.password)

    def __str__(self):
        return f"{self.nombre} <{self.mail}>"
