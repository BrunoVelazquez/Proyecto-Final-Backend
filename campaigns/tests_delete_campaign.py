import os
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient

from campaigns.models import Campaign, CampaignImage, Detection
from users.models import User


class CampaignSoftDeleteAPITest(TestCase):
    def setUp(self):
        self.owner = User.objects.create(nombre='Owner', mail='owner@example.com')
        self.owner.set_password('secret123')
        self.owner.save()

        self.other = User.objects.create(nombre='Other', mail='other@example.com')
        self.other.set_password('secret123')
        self.other.save()

        self.client = APIClient()
        self.client.force_authenticate(user=self.owner)

    def _create_campaign_with_image(self, status='completed', filename='soft_del_test.jpg'):
        campaign = Campaign.objects.create(
            user=self.owner,
            title=f'Campaña {status}',
            status=status,
            model_used='yolov10x',
        )
        img = CampaignImage.objects.create(
            campaign=campaign,
            filename=filename,
            file_url='',
            latitude=-42.5,
            longitude=-64.0,
            detections_summary={'lobo': 1},
        )
        Detection.objects.create(
            campaign_image=img,
            class_id=5,
            class_name='lobo',
            score=0.92,
            bbox=[10.0, 20.0, 100.0, 200.0],
        )
        return campaign, img

    def test_delete_completed_campaign_soft_deletes_and_hides_from_api(self):
        campaign, img = self._create_campaign_with_image(status='completed')

        resp = self.client.delete(f'/api/campaigns/{campaign.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['deleted_campaign_id'], campaign.id)
        self.assertIsNotNone(resp.data['deleted_at'])

        # No aparece en manager activo ni en list/detail
        self.assertFalse(Campaign.objects.filter(id=campaign.id).exists())
        list_resp = self.client.get('/api/campaigns/')
        self.assertEqual(list_resp.status_code, 200)
        ids = [c['id'] for c in list_resp.data['campaigns']]
        self.assertNotIn(campaign.id, ids)

        detail_resp = self.client.get(f'/api/campaigns/{campaign.id}/')
        self.assertEqual(detail_resp.status_code, 404)

        # Sigue persistida en BD con all_objects junto con sus imágenes y detecciones
        deleted_obj = Campaign.all_objects.get(id=campaign.id)
        self.assertTrue(deleted_obj.is_deleted)
        self.assertTrue(CampaignImage.objects.filter(id=img.id).exists())
        self.assertEqual(Detection.objects.filter(campaign_image=img).count(), 1)

    def test_delete_error_campaign_succeeds(self):
        campaign = Campaign.objects.create(
            user=self.owner,
            title='Campaña Fallida',
            status='error',
            model_used='yolov10x',
        )

        resp = self.client.delete(f'/api/campaigns/{campaign.id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Campaign.objects.filter(id=campaign.id).exists())
        self.assertTrue(Campaign.all_objects.get(id=campaign.id).is_deleted)

    def test_delete_processing_campaign_returns_409_conflict(self):
        campaign = Campaign.objects.create(
            user=self.owner,
            title='Campaña En Curso',
            status='processing',
            model_used='yolov10x',
        )

        resp = self.client.delete(f'/api/campaigns/{campaign.id}/')
        self.assertEqual(resp.status_code, 409)
        self.assertTrue(Campaign.objects.filter(id=campaign.id).exists())
        self.assertIsNone(Campaign.all_objects.get(id=campaign.id).deleted_at)

    def test_delete_by_non_owner_returns_403_forbidden(self):
        campaign, _ = self._create_campaign_with_image(status='completed')

        other_client = APIClient()
        other_client.force_authenticate(user=self.other)
        resp = other_client.delete(f'/api/campaigns/{campaign.id}/')

        self.assertEqual(resp.status_code, 403)
        self.assertTrue(Campaign.objects.filter(id=campaign.id).exists())

    def test_delete_twice_returns_404_on_second_call(self):
        campaign, _ = self._create_campaign_with_image(status='completed')

        first = self.client.delete(f'/api/campaigns/{campaign.id}/')
        second = self.client.delete(f'/api/campaigns/{campaign.id}/')

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 404)

    def test_image_endpoints_return_404_for_soft_deleted_campaign(self):
        fname = 'soft_del_hidden_img.jpg'
        images_dir = Path(settings.BASE_DIR) / 'data' / 'images'
        images_dir.mkdir(parents=True, exist_ok=True)
        img_file = images_dir / fname
        img_file.write_bytes(b'\xff\xd8\xff\xe0dummyjpeg')

        try:
            campaign, img = self._create_campaign_with_image(status='completed', filename=fname)
            self.client.delete(f'/api/campaigns/{campaign.id}/')

            # El archivo en disco se conserva intacto (soft delete)
            self.assertTrue(img_file.exists())

            # Pero los endpoints de imagen ya no lo exponen ni permiten editarlo
            self.assertEqual(self.client.get(f'/api/images/{fname}/').status_code, 404)
            self.assertEqual(
                self.client.put(
                    f'/api/images/{img.id}/detections/',
                    [],
                    format='json',
                ).status_code,
                404,
            )
            self.assertEqual(
                self.client.put(
                    f'/api/images/{img.id}/location/',
                    {'latitude': -42.0, 'longitude': -64.0},
                    format='json',
                ).status_code,
                404,
            )

            # Si otra campaña activa referencia el mismo filename, sigue siendo accesible
            active_c = Campaign.objects.create(user=self.owner, title='Activa', status='completed')
            CampaignImage.objects.create(campaign=active_c, filename=fname, file_url='')
            self.assertEqual(self.client.get(f'/api/images/{fname}/').status_code, 200)
        finally:
            if img_file.exists():
                os.remove(img_file)
