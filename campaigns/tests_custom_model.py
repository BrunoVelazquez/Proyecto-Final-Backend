import io
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from campaigns.models import Campaign
from campaigns.views import process_campaign_background
from inference import runner
from inference.models import Detection as InferDetection, PredictionResult
from users.models import User


def _make_fake_pt_bytes() -> bytes:
    """Genera un archivo ZIP mínimo válido (firma PK\\x03\\x04, como un .pt de PyTorch)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('archive/data.pkl', b'dummy-weights')
    return buf.getvalue()


def _make_fake_image(name: str = 'foto.jpg') -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b'\xff\xd8\xff\xe0dummyjpeg', content_type='image/jpeg')


class CustomModelUploadAPITest(TestCase):
    def setUp(self):
        self.user = User.objects.create(nombre='Test User', mail='test@example.com')
        self.user.set_password('secret123')
        self.user.save()
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    @patch('campaigns.views.threading.Thread')
    def test_post_without_model_keeps_default_behavior(self, mock_thread):
        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image()], 'title': 'Campaña Default'},
            format='multipart',
        )

        self.assertEqual(resp.status_code, 202)
        self.assertFalse(resp.data['campaign']['custom_model'])
        self.assertEqual(resp.data['campaign']['model_used'], 'yolov10x')

        mock_thread.assert_called_once()
        _, kwargs = mock_thread.call_args
        args = kwargs['args']
        campaign_id, tmpdir_path, _, img_paths, _, model_path = args
        self.assertIsNone(tmpdir_path)
        self.assertIsNone(model_path)
        self.assertEqual(len(img_paths), 1)
        expected_dir = Path(settings.BASE_DIR) / 'data' / 'images'
        self.assertEqual(Path(img_paths[0]).parent, expected_dir)
        self.assertEqual(Path(img_paths[0]).name, f'c{campaign_id}_foto.jpg')
        self.assertTrue(os.path.exists(img_paths[0]))

        os.remove(img_paths[0])

    @patch('campaigns.views.threading.Thread')
    def test_post_with_valid_pt_model_accepts_and_passes_path(self, mock_thread):
        pt_file = SimpleUploadedFile(
            'mi_modelo.pt',
            _make_fake_pt_bytes(),
            content_type='application/octet-stream',
        )

        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image()], 'modelo': pt_file, 'title': 'Campaña Custom'},
            format='multipart',
        )

        self.assertEqual(resp.status_code, 202)
        self.assertTrue(resp.data['campaign']['custom_model'])
        self.assertEqual(resp.data['campaign']['model_used'], 'custom:mi_modelo.pt')

        mock_thread.assert_called_once()
        args = mock_thread.call_args.kwargs['args']
        tmpdir_path, img_paths, model_path = args[1], args[3], args[5]
        self.assertIsNotNone(model_path)
        self.assertTrue(os.path.exists(model_path))
        self.assertEqual(Path(model_path).name, 'custom_model.pt')
        self.assertEqual(Path(model_path).parent, Path(tmpdir_path))
        self.assertTrue(os.path.exists(img_paths[0]))

        shutil.rmtree(tmpdir_path)
        for p in img_paths:
            if os.path.exists(p):
                os.remove(p)

    def test_post_with_invalid_extension_returns_400_and_creates_no_campaign(self):
        before = Campaign.objects.count()
        bad_file = SimpleUploadedFile('weights.txt', _make_fake_pt_bytes())

        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image()], 'modelo': bad_file},
            format='multipart',
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn('.pt', resp.data['error'])
        self.assertEqual(Campaign.objects.count(), before)

    def test_post_with_non_zip_pt_returns_400(self):
        before = Campaign.objects.count()
        bad_pt = SimpleUploadedFile('fake.pt', b'esto no es un archivo zip de pytorch')

        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image()], 'modelo': bad_pt},
            format='multipart',
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn('ZIP', resp.data['error'])
        self.assertEqual(Campaign.objects.count(), before)

    @override_settings(MAX_MODEL_UPLOAD_MB=0)
    def test_post_exceeding_max_size_returns_400(self):
        before = Campaign.objects.count()
        pt_file = SimpleUploadedFile('grande.pt', _make_fake_pt_bytes())

        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image()], 'modelo': pt_file},
            format='multipart',
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn('límite', resp.data['error'])
        self.assertEqual(Campaign.objects.count(), before)

    @patch('campaigns.services.MailSender.send_campaign_completed_email')
    @patch('campaigns.views.run_campaign')
    def test_background_process_deletes_custom_model_after_single_use(self, mock_run, mock_mail):
        campaign = Campaign.objects.create(
            user=self.user,
            title='Single Use Test',
            model_used='custom:best.pt',
            status='processing',
        )
        tmpdir = tempfile.mkdtemp()
        img_path = os.path.join(tmpdir, 'foto.jpg')
        model_path = os.path.join(tmpdir, 'custom_model.pt')
        Path(img_path).write_bytes(b'img')
        Path(model_path).write_bytes(_make_fake_pt_bytes())

        mock_run.return_value = [
            {
                'image_name': 'foto.jpg',
                'track_point': None,
                'detections': [
                    InferDetection(class_id=0, category='lobo', score=0.9, bbox=[1.0, 2.0, 30.0, 40.0])
                ],
                'model_name': 'custom_model.pt',
                'model_source': 'local',
                'total_detections': 1,
            }
        ]

        process_campaign_background(
            campaign.id, tmpdir, None, [img_path], self.user.id, model_path=model_path
        )

        mock_run.assert_called_once_with([img_path], None, model_path=model_path)
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, 'completed')
        self.assertFalse(os.path.exists(model_path))
        self.assertFalse(os.path.exists(tmpdir))

    @patch('campaigns.services.MailSender.send_campaign_completed_email')
    @patch('campaigns.views.run_campaign')
    @patch('campaigns.views.threading.Thread')
    def test_uploaded_image_persists_and_is_served_after_processing(
        self, mock_thread, mock_run, _mock_mail
    ):
        pt_file = SimpleUploadedFile('m.pt', _make_fake_pt_bytes())
        resp = self.client.post(
            '/api/campaigns/',
            {'imagenes': [_make_fake_image('persist_test.jpg')], 'modelo': pt_file},
            format='multipart',
        )
        self.assertEqual(resp.status_code, 202)

        args = mock_thread.call_args.kwargs['args']
        campaign_id, tmpdir_path, gps_log_path, img_paths, user_id, model_path = args
        stored_name = Path(img_paths[0]).name

        mock_run.return_value = [
            {
                'image_name': stored_name,
                'track_point': None,
                'detections': [],
                'model_name': 'custom_model.pt',
                'model_source': 'local',
                'total_detections': 0,
            }
        ]

        try:
            process_campaign_background(
                campaign_id, tmpdir_path, gps_log_path, img_paths, user_id, model_path=model_path
            )
            # El modelo temporal se borra, pero la imagen persiste en data/images/
            self.assertFalse(os.path.exists(model_path))
            self.assertFalse(os.path.exists(tmpdir_path))
            self.assertTrue(os.path.exists(img_paths[0]))

            # GET /api/images/<filename>/ devuelve 200 OK
            img_resp = self.client.get(f'/api/images/{stored_name}/')
            self.assertEqual(img_resp.status_code, 200)
            self.assertEqual(img_resp['Content-Type'], 'image/jpeg')
        finally:
            for p in img_paths:
                if os.path.exists(p):
                    os.remove(p)

    @patch('campaigns.views.threading.Thread')
    def test_two_campaigns_with_same_filename_do_not_collide(self, mock_thread):
        r1 = self.client.post(
            '/api/campaigns/', {'imagenes': [_make_fake_image('dup.jpg')]}, format='multipart'
        )
        p1 = mock_thread.call_args.kwargs['args'][3][0]

        r2 = self.client.post(
            '/api/campaigns/', {'imagenes': [_make_fake_image('dup.jpg')]}, format='multipart'
        )
        p2 = mock_thread.call_args.kwargs['args'][3][0]

        try:
            self.assertEqual(r1.status_code, 202)
            self.assertEqual(r2.status_code, 202)
            self.assertNotEqual(p1, p2)
            self.assertTrue(os.path.exists(p1))
            self.assertTrue(os.path.exists(p2))
        finally:
            for p in (p1, p2):
                if os.path.exists(p):
                    os.remove(p)


class RunnerCustomModelTest(TestCase):
    @patch('inference.runner.get_track_point', return_value=None)
    @patch('inference.runner.ModelService')
    def test_run_campaign_uses_dedicated_ultralytics_service_and_releases(
        self, mock_service_cls, _mock_gps
    ):
        fake_instance = MagicMock()
        fake_instance.run.return_value = PredictionResult(
            detections=[],
            model_source='local',
            model_name='custom_model.pt',
        )
        mock_service_cls.return_value = fake_instance

        original_global = runner._model_service
        results = runner.run_campaign(['/tmp/a.jpg'], None, model_path='/tmp/custom_model.pt')

        mock_service_cls.assert_called_once_with(
            default_model_path=runner._DEFAULT_MODEL_PATH,
            model_type='ultralytics',
            default_device='cpu',
            default_confidence=0.3,
        )
        fake_instance.warmup.assert_called_once_with(
            use_local=True, local_path='/tmp/custom_model.pt'
        )
        fake_instance.run.assert_called_once_with(
            image_path='/tmp/a.jpg',
            slice_height=640,
            slice_width=640,
            overlap_height=0.1,
            overlap_width=0.1,
            use_local=True,
            local_path='/tmp/custom_model.pt',
        )
        fake_instance.release.assert_called_once()
        self.assertIs(runner._model_service, original_global)
        self.assertEqual(results[0]['model_source'], 'local')
