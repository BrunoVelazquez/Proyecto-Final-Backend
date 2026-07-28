import os
from pathlib import Path
from django.core.management.base import BaseCommand
from django.conf import settings
from campaigns.models import CampaignImage

class Command(BaseCommand):
    help = 'Sube todas las imágenes locales de data/images/ al bucket de Supabase Storage'

    def handle(self, *args, **options):
        try:
            from supabase import create_client
        except ImportError:
            self.stderr.write(self.style.ERROR(
                "La librería 'supabase' no está instalada. Ejecuta: pip install supabase"
            ))
            return

        supabase_url = os.getenv("SUPABASE_URL")
        supabase_key = os.getenv("SUPABASE_KEY")

        if not supabase_url or not supabase_key:
            self.stderr.write(self.style.ERROR(
                "Falta definir SUPABASE_URL y SUPABASE_KEY en tu archivo .env"
            ))
            return

        self.stdout.write("Conectando a Supabase Storage...")
        sb = create_client(supabase_url, supabase_key)
        bucket_name = "images"

        images_dir = Path(settings.BASE_DIR) / "data" / "images"
        if not images_dir.exists():
            self.stderr.write(self.style.ERROR(f"No existe la carpeta {images_dir}"))
            return

        # En Windows glob es case-insensitive, por lo que usamos set para evitar duplicar las 51 imágenes
        archivos = sorted(list({f.resolve() for f in images_dir.glob("*") if f.suffix.lower() in [".jpg", ".jpeg"]}))
        self.stdout.write(f"Se encontraron {len(archivos)} imágenes únicas para subir.")

        for i, archivo in enumerate(archivos, 1):
            filename = archivo.name
            self.stdout.write(f"[{i}/{len(archivos)}] Subiendo {filename}...")

            try:
                with open(archivo, "rb") as f:
                    sb.storage.from_(bucket_name).upload(
                        path=filename,
                        file=f,
                        file_options={"content-type": "image/jpeg", "upsert": "true"}
                    )

                # Obtener la URL pública en Supabase
                public_url = sb.storage.from_(bucket_name).get_public_url(filename)

                # Actualizar en la base de datos si existe el registro
                imgs = CampaignImage.objects.filter(filename=filename)
                for img in imgs:
                    img.file_url = public_url
                    img.save()

            except Exception as e:
                self.stderr.write(self.style.WARNING(f"Error o ya existente con {filename}: {e}"))

        self.stdout.write(self.style.SUCCESS("¡Proceso de subida a Supabase Storage finalizado!"))
