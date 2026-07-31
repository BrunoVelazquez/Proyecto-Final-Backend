import os
import json
import csv
import math
from pathlib import Path
from PIL import Image

# Configurar Django para LCI
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
import django
try:
    django.setup()
except Exception:
    pass

try:
    from LCI.pfi import get_photoplace
except ImportError:
    print("Advertencia: No se pudo importar get_photoplace. El GPS puede fallar.")
    def get_photoplace(img, log):
        import pandas as pd
        return pd.DataFrame()

# Rutas
DATA_DIR = Path('data')
IMAGES_DIR = DATA_DIR / 'images'
LABELS_DIR = DATA_DIR / 'labels'
MAP_FILE = IMAGES_DIR / 'mapeo_renombrado.csv'
NOTES_FILE = DATA_DIR / 'notes.json'
GPS_LOG = DATA_DIR / 'datosGPS_censos_aereos_2023' / 'archivos_originales' / '20231004-130551_ censo PV_ 2023.txt'

def load_categories():
    with open(NOTES_FILE, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return {c['id']: c['name'] for c in data.get('categories', [])}

def load_mapping():
    mapping = {}
    with open(MAP_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            old_name = row['nombre_viejo']
            new_name = row['nombre_nuevo']
            mapping[old_name] = new_name
    return mapping

def generate_features():
    categories = load_categories()
    mapping = load_mapping()
    
    features = []
    
    # Listar los archivos txt de labels
    label_files = list(LABELS_DIR.glob('*.txt'))
    print(f"Encontrados {len(label_files)} archivos de labels.")
    
    for label_file in label_files:
        old_name = label_file.name.replace('.txt', '.jpg')
        new_name = mapping.get(old_name)
        
        if not new_name:
            # Intentar con .jpg
            old_name = label_file.name.replace('.txt', '.jpg')
            new_name = mapping.get(old_name)
        
        if not new_name:
            print(f"Advertencia: No se encontró mapeo para {label_file.name}")
            continue
            
        img_path = IMAGES_DIR / new_name
        if not img_path.exists():
            print(f"Advertencia: La imagen {new_name} no existe en {IMAGES_DIR}")
            continue
            
        # Obtener dimensiones de la imagen (rápido, solo lee la cabecera)
        try:
            with Image.open(img_path) as img:
                img_width, img_height = img.size
        except Exception as e:
            print(f"Error al leer tamaño de {new_name}: {e}")
            continue

        # Obtener GPS (usando old_name que es el original que seguro está en el log/EXIF)
        # o quizas el path real importa para el EXIF
        lat, lon, alt, acc, ts = None, None, None, None, None
        gps_matched = False
        try:
            gps_row = get_photoplace(str(img_path), str(GPS_LOG))
            if not gps_row.empty:
                row = gps_row.iloc[0]
                lat = float(row['latitude'])
                lon = float(row['longitude'])
                alt = float(row.get('altitude(m)', 0.0))
                acc = float(row.get('accuracy(m)', 0.0))
                ts = str(row['date time'])
                gps_matched = True
        except Exception as e:
            pass # Falla silenciosa si no hay match
            
        # Leer Detecciones
        detections = []
        summary = {}
        with open(label_file, 'r', encoding='utf-8') as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 5:
                    class_id = int(parts[0])
                    x_center = float(parts[1])
                    y_center = float(parts[2])
                    width = float(parts[3])
                    height = float(parts[4])
                    
                    # Convertir YOLO a bbox absoluto [xmin, ymin, xmax, ymax]
                    xmin = (x_center - width / 2.0) * img_width
                    ymin = (y_center - height / 2.0) * img_height
                    xmax = (x_center + width / 2.0) * img_width
                    ymax = (y_center + height / 2.0) * img_height
                    
                    cat_name = categories.get(class_id, f"clase_{class_id}")
                    
                    detections.append({
                        "class_id": class_id,
                        "category": cat_name,
                        "score": 1.0, # Ground truth
                        "bbox": [xmin, ymin, xmax, ymax]
                    })
                    
                    summary[cat_name] = summary.get(cat_name, 0) + 1
                    
        # Crear Feature
        geom = None
        if lat is not None and lon is not None and not math.isnan(lat):
            geom = {
                "type": "Point",
                "coordinates": [lon, lat]
            }
            
        feature = {
            "type": "Feature",
            "geometry": geom,
            "properties": {
                "image_name": new_name,
                "total_detections": len(detections),
                "model_name": "ground_truth",
                "detections": detections,
                "summary": summary,
                "gps": {
                    "latitude": lat,
                    "longitude": lon,
                    "altitude": alt,
                    "accuracy": acc,
                    "timestamp": ts
                },
                "gps_matched": gps_matched
            }
        }
        features.append(feature)
        
    return features

def save_json(filename, features):
    data = {
        "type": "FeatureCollection",
        "features": features
    }
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(f"Guardado {filename} con {len(features)} imágenes.")

def main():
    features = generate_features()
    
    # Dividir en 30, 10, 11
    if len(features) < 51:
        print(f"Advertencia: Solo se generaron {len(features)} features, se esperaban 51.")
        
    part1 = features[:30]
    part2 = features[30:40]
    part3 = features[40:51]
    
    save_json("seed_user_1.json", part1)
    save_json("seed_user_2.json", part2)
    save_json("seed_user_3.json", part3)

if __name__ == '__main__':
    main()
