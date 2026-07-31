from django.db import migrations
from django.contrib.auth.hashers import make_password

def seed_users(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.create(
        id=1,
        nombre="Bruno Velazquez",
        mail="brunovelazquez327@gmail.com",
        password=make_password("admin123")
    )

def reverse_seed(apps, schema_editor):
    User = apps.get_model('users', 'User')
    User.objects.filter(id=1).delete()

class Migration(migrations.Migration):

    dependencies = [
        ('users', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_users, reverse_seed),
    ]
