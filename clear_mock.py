import os
import django

# Configurar el entorno de Django para ejecutar como script independiente
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()

from campaigns.models import Campaign

def clear_mock_data():
    print("Buscando campañas generadas por el mock (model_used='mock-json')...")
    
    # Buscamos las campañas generadas con el flag de mock
    campaigns = Campaign.objects.filter(model_used='mock-json')
    count = campaigns.count()
    
    if count == 0:
        print("No se encontraron campañas mock para borrar.")
        return

    # Debido a on_delete=models.CASCADE en los modelos, borrar la campaña
    # también borra las CampaignImage y Detection asociadas automáticamente.
    deleted_count, deleted_details = campaigns.delete()
    
    print(f"¡Éxito! Se borraron {count} campañas mock.")
    print("Detalles de objetos borrados en cascada (Campaigns, Images, Detections):")
    for model_name, qty in deleted_details.items():
        print(f" - {model_name}: {qty}")

if __name__ == '__main__':
    clear_mock_data()
