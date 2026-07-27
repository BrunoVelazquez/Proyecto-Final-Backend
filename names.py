#!/usr/bin/env python3
"""
Renombra secuencialmente las imágenes de una carpeta (1, 2, 3, ... hasta el final)
y actualiza el campo "image_name" dentro de un GeoJSON, buscando el nombre viejo
de cada imagen y reemplazándolo por el nuevo.

Uso:
    python renombrar_imagenes.py --carpeta ./imagenes --geojson ./datos.geojson

Opciones útiles:
    --dry-run        Muestra qué se haría, sin renombrar ni modificar nada.
    --inicio 1       Número desde el cual empezar a numerar (default: 1).
    --prefijo ""     Prefijo opcional antes del número (ej: "img_" -> img_1.jpg).
    --padding 0      Cantidad de ceros a la izquierda (ej: 3 -> 001.jpg). 0 = sin padding.
"""

import argparse
import csv
import json
import shutil
from pathlib import Path

EXTENSIONES_VALIDAS = {".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG", ".tif", ".tiff"}


def parsear_argumentos():
    parser = argparse.ArgumentParser(description="Renombra imágenes y actualiza un GeoJSON asociado.")
    parser.add_argument("--carpeta", required=True, help="Carpeta que contiene las imágenes a renombrar.")
    parser.add_argument("--geojson", required=True, help="Ruta al archivo GeoJSON a actualizar.")
    parser.add_argument("--inicio", type=int, default=1, help="Número inicial de la numeración (default: 1).")
    parser.add_argument("--prefijo", default="", help="Prefijo antes del número (ej: 'img_').")
    parser.add_argument("--padding", type=int, default=0, help="Ceros a la izquierda en el número (ej: 3 -> 001).")
    parser.add_argument("--dry-run", action="store_true", help="Simula los cambios sin aplicarlos.")
    return parser.parse_args()


def obtener_imagenes_ordenadas(carpeta: Path):
    imagenes = [f for f in carpeta.iterdir() if f.is_file() and f.suffix in EXTENSIONES_VALIDAS]
    # Orden alfabético/numérico estable. Cambiar key= si se necesita otro criterio
    # (por ejemplo ordenar por fecha de modificación: key=lambda f: f.stat().st_mtime)
    imagenes.sort(key=lambda f: f.name.lower())
    return imagenes


def construir_nuevo_nombre(indice: int, extension: str, prefijo: str, padding: int) -> str:
    numero = str(indice).zfill(padding) if padding > 0 else str(indice)
    return f"{prefijo}{numero}{extension}"


def actualizar_geojson(geojson_data: dict, mapeo_nombres: dict) -> int:
    """Recorre las features del GeoJSON y reemplaza image_name si coincide con el mapeo."""
    coincidencias = 0
    for feature in geojson_data.get("features", []):
        props = feature.get("properties", {})
        nombre_actual = props.get("image_name")
        if nombre_actual in mapeo_nombres:
            props["image_name"] = mapeo_nombres[nombre_actual]
            coincidencias += 1
    return coincidencias


def main():
    args = parsear_argumentos()
    carpeta = Path(args.carpeta)
    geojson_path = Path(args.geojson)

    if not carpeta.is_dir():
        raise SystemExit(f"❌ La carpeta no existe: {carpeta}")
    if not geojson_path.is_file():
        raise SystemExit(f"❌ El archivo GeoJSON no existe: {geojson_path}")

    imagenes = obtener_imagenes_ordenadas(carpeta)
    if not imagenes:
        raise SystemExit("❌ No se encontraron imágenes en la carpeta.")

    print(f"📂 {len(imagenes)} imágenes encontradas en {carpeta}")

    # Construir el mapeo nombre_viejo -> nombre_nuevo
    mapeo = {}
    for i, img in enumerate(imagenes, start=args.inicio):
        nuevo_nombre = construir_nuevo_nombre(i, img.suffix, args.prefijo, args.padding)
        mapeo[img.name] = nuevo_nombre

    # Mostrar / guardar log del mapeo
    log_path = carpeta / "mapeo_renombrado.csv"
    with open(log_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["nombre_viejo", "nombre_nuevo"])
        for viejo, nuevo in mapeo.items():
            writer.writerow([viejo, nuevo])
    print(f"📝 Log del mapeo guardado en: {log_path}")

    if args.dry_run:
        print("\n🔍 DRY RUN (no se modifica nada):")
        for viejo, nuevo in mapeo.items():
            print(f"  {viejo}  ->  {nuevo}")
    else:
        # Paso 1: renombrar a nombres temporales para evitar colisiones
        # (por ejemplo si "2.jpg" ya existe y queremos renombrar "5.jpg" a "2.jpg")
        temporales = {}
        for viejo in mapeo:
            origen = carpeta / viejo
            temporal = carpeta / f"__tmp__{viejo}"
            origen.rename(temporal)
            temporales[viejo] = temporal

        # Paso 2: renombrar de temporal a nombre final
        for viejo, nuevo in mapeo.items():
            temporales[viejo].rename(carpeta / nuevo)

        print(f"✅ {len(mapeo)} imágenes renombradas correctamente.")

    # Actualizar el GeoJSON
    with open(geojson_path, "r", encoding="utf-8") as f:
        geojson_data = json.load(f)

    coincidencias = actualizar_geojson(geojson_data, mapeo)
    print(f"\n🔎 {coincidencias} coincidencias de 'image_name' encontradas en el GeoJSON.")

    if args.dry_run:
        print("🔍 DRY RUN: el GeoJSON no fue modificado.")
    else:
        # Backup del original antes de sobrescribir
        backup_path = geojson_path.with_suffix(geojson_path.suffix + ".bak")
        shutil.copy2(geojson_path, backup_path)
        print(f"💾 Backup del GeoJSON original guardado en: {backup_path}")

        with open(geojson_path, "w", encoding="utf-8") as f:
            json.dump(geojson_data, f, ensure_ascii=False, indent=2)
        print(f"✅ GeoJSON actualizado y guardado en: {geojson_path}")


if __name__ == "__main__":
    main()