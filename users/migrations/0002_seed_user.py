from django.db import migrations
from django.contrib.auth.hashers import make_password

def seed_users(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.create(
        nombre="Bruno Velazquez",
        mail="brunovelazquez327@gmail.com",
        password=make_password("admin123")
    )
    User.objects.create(
        nombre="Pablo Perez",
        mail="Pabloperez@gmail.com",
        password=make_password("admin123")
    )
    User.objects.create(
        nombre="Usuario",
        mail="usuario@gmail.com",
        password=make_password("user123")
    )
    
    # Crear un superusuario de Django (para el panel de administración /auth/)
    AuthUser = apps.get_model('auth', 'User')
    if not AuthUser.objects.filter(username="bruno").exists():
        AuthUser.objects.create(
            username="bruno",
            email="bruno_admin@gmail.com",
            password=make_password("admin1234"),
            is_superuser=True,
            is_staff=True,
            is_active=True
        )

def reverse_seed(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.filter(id=1).delete()

class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
        ('auth', '__latest__'), # Aseguramos que las tablas de auth existan antes de esto
    ]

    operations = [
        migrations.RunPython(seed_users, reverse_seed),
    ]
