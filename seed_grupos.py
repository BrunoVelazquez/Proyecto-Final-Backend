import os
import django

# Configurar el entorno de Django para ejecutar como script independiente
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()

from users.models import User, GrupoInvestigacion, MembresiaGI
from campaigns.models import Campaign

def run_seed():
    print("Iniciando seedeo de Grupos de Investigación...")

    # 1. Crear o buscar los usuarios de prueba
    user_ip, created_ip = User.objects.get_or_create(
        mail='brunovelazquez327@gmail.com',
        defaults={'nombre': 'Bruno Velazquez IP', 'password': 'admin123'}
    )
    if created_ip:
        user_ip.set_password('admin123') # Password estándar de prueba
        user_ip.save()
        print(f"Creado usuario IP: {user_ip.mail}")
    else:
        print(f"Usuario IP encontrado: {user_ip.mail}")

    user_ia, created_ia = User.objects.get_or_create(
        mail='asistente@test.com',
        defaults={'nombre': 'Asistente de Prueba', 'password': 'dummy_password'}
    )
    if created_ia:
        user_ia.set_password('123456')
        user_ia.save()
        print(f"Creado usuario IA: {user_ia.mail}")
    else:
        print(f"Usuario IA encontrado: {user_ia.mail}")

    user_random1, created_r1 = User.objects.get_or_create(
        mail='random1@test.com',
        defaults={'nombre': 'Usuario Random 1', 'password': 'dummy_password'}
    )
    if created_r1:
        user_random1.set_password('123456')
        user_random1.save()
        print(f"Creado usuario Random 1: {user_random1.mail}")

    user_random2, created_r2 = User.objects.get_or_create(
        mail='random2@test.com',
        defaults={'nombre': 'Usuario Random 2', 'password': 'dummy_password'}
    )
    if created_r2:
        user_random2.set_password('123456')
        user_random2.save()
        print(f"Creado usuario Random 2: {user_random2.mail}")

    # 2. Crear el Grupo de Investigación
    grupo, created_gi = GrupoInvestigacion.objects.get_or_create(
        nombre="Laboratorio de Fauna Marina",
        defaults={
            'descripcion': 'Grupo dedicado al censo aéreo y monitoreo en Península Valdés.',
            'created_by': user_ip
        }
    )
    
    if created_gi:
        print(f"Creado Grupo de Investigación: {grupo.nombre}")
    else:
        print(f"Grupo de Investigación encontrado: {grupo.nombre}")

    # 3. Asignar Membresías
    mem_ip, mem_ip_created = MembresiaGI.objects.get_or_create(
        grupo=grupo,
        user=user_ip,
        defaults={'rol': 'IP'}
    )
    if mem_ip_created:
        print(f"Asignado rol IP a {user_ip.mail}")

    mem_ia, mem_ia_created = MembresiaGI.objects.get_or_create(
        grupo=grupo,
        user=user_ia,
        defaults={'rol': 'IA'}
    )
    # Si ya existía pero con otro rol, forzamos a IA para esta prueba
    if not mem_ia_created and mem_ia.rol != 'IA':
        mem_ia.rol = 'IA'
        mem_ia.save()
    if mem_ia_created:
        print(f"Asignado rol IA a {user_ia.mail}")

    mem_r1, r1_created = MembresiaGI.objects.get_or_create(grupo=grupo, user=user_random1, defaults={'rol': 'IA'})
    if r1_created:
        print(f"Asignado rol IA a {user_random1.mail}")
    
    mem_r2, r2_created = MembresiaGI.objects.get_or_create(grupo=grupo, user=user_random2, defaults={'rol': 'IA'})
    if r2_created:
        print(f"Asignado rol IA a {user_random2.mail}")

    # 4. Asignar campañas huérfanas o personales al grupo para que el IA las pueda ver
    campañas_personales = Campaign.objects.filter(user=user_ip, grupo__isnull=True)
    count = campañas_personales.count()
    if count > 0:
        campañas_personales.update(grupo=grupo)
        print(f"Asignadas {count} campañas de {user_ip.mail} al grupo '{grupo.nombre}'")
    else:
        print("No se encontraron campañas personales sin grupo para reasignar.")

    print("\n¡Seed finalizado exitosamente!")
    print("--------------------------------------------------")
    print(f"Podés iniciar sesión con:")
    print(f" - IP: {user_ip.mail} / 123456 (o tu contraseña habitual)")
    print(f" - IA: {user_ia.mail} / 123456")
    print(f" - Random 1: {user_random1.mail} / 123456")
    print(f" - Random 2: {user_random2.mail} / 123456")
    print("--------------------------------------------------")

if __name__ == '__main__':
    run_seed()
