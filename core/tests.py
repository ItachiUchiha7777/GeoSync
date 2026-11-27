import tempfile
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import DataSource, LandParcel
from .services import analyze_data_quality


class GeoSyncTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='officer', password='test-pass-123'
        )
        cls.source = DataSource.objects.create(
            name='Test Municipal Data',
            source_type='municipal',
            status='processed',
            records_imported=3,
        )
        cls.valid = LandParcel.objects.create(
            parcel_id='P-9001',
            owner_name='Asha Rao',
            address='1 Test Road, Pune',
            area=Decimal('250.00'),
            land_use='residential',
            survey_number='SN-1/1',
            latitude=18.52,
            longitude=73.85,
            verification_status='verified',
            data_source=cls.source,
        )
        cls.missing = LandParcel.objects.create(
            parcel_id='P-9002',
            area=Decimal('0'),
            verification_status='pending',
        )
        cls.duplicate = LandParcel.objects.create(
            parcel_id='p 9001',
            owner_name='Asha Rao',
            address='1 Test Road, Pune',
            area=Decimal('250.00'),
            land_use='residential',
            survey_number='SN-1/1',
            latitude=18.52,
            longitude=73.85,
            verification_status='pending',
        )

    def setUp(self):
        self.client.login(username='officer', password='test-pass-123')

    def test_login_required(self):
        self.client.logout()
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    def test_all_pages_render(self):
        names = [
            'dashboard', 'parcel_list', 'parcel_create', 'map',
            'data_sources', 'harmonization', 'reports', 'settings',
        ]
        for name in names:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('parcel_detail', args=[self.valid.pk]))
        self.assertEqual(response.status_code, 200)
        response = self.client.get(reverse('parcel_update', args=[self.valid.pk]))
        self.assertEqual(response.status_code, 200)

    def test_search_and_filter(self):
        response = self.client.get(reverse('parcel_list'), {'q': 'Asha'})
        self.assertContains(response, 'P-9001')
        self.assertNotContains(response, 'P-9002')
        response = self.client.get(reverse('parcel_list'), {'status': 'verified'})
        self.assertContains(response, 'P-9001')
        self.assertNotContains(response, 'P-9002')

    def test_create_parcel(self):
        response = self.client.post(reverse('parcel_create'), {
            'parcel_id': 'P-9100',
            'owner_name': 'New Owner',
            'address': '10 New Street',
            'area': '320.50',
            'land_use': 'commercial',
            'survey_number': 'SN-910/2',
            'latitude': '18.530000',
            'longitude': '73.860000',
            'verification_status': 'pending',
            'data_source': self.source.pk,
        })
        parcel = LandParcel.objects.get(parcel_id='P-9100')
        self.assertRedirects(response, reverse('parcel_detail', args=[parcel.pk]))
        self.assertEqual(parcel.land_use, 'commercial')

    def test_duplicate_id_is_rejected(self):
        response = self.client.post(reverse('parcel_create'), {
            'parcel_id': 'p_9001',
            'owner_name': 'Someone Else',
            'address': 'Somewhere',
            'area': '100',
            'land_use': 'residential',
            'survey_number': 'SN-2/2',
            'verification_status': 'pending',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'already exists')
        self.assertEqual(LandParcel.objects.count(), 3)

    def test_update_and_verify_parcel(self):
        response = self.client.post(reverse('parcel_update', args=[self.missing.pk]), {
            'parcel_id': 'P-9002',
            'owner_name': 'Completed Owner',
            'address': '2 Completed Road',
            'area': '100.00',
            'land_use': 'industrial',
            'survey_number': 'SN-2/2',
            'latitude': '18.51',
            'longitude': '73.84',
            'verification_status': 'pending',
        })
        self.assertRedirects(response, reverse('parcel_detail', args=[self.missing.pk]))
        self.missing.refresh_from_db()
        self.assertEqual(self.missing.owner_name, 'Completed Owner')

        response = self.client.post(reverse('parcel_verify', args=[self.missing.pk]))
        self.assertRedirects(response, reverse('parcel_detail', args=[self.missing.pk]))
        self.missing.refresh_from_db()
        self.assertEqual(self.missing.verification_status, 'verified')

    def test_delete_parcel(self):
        parcel_id = self.missing.pk
        response = self.client.post(reverse('parcel_delete', args=[parcel_id]))
        self.assertRedirects(response, reverse('parcel_list'))
        self.assertFalse(LandParcel.objects.filter(pk=parcel_id).exists())

    def test_harmonization_detects_issues(self):
        quality = analyze_data_quality()
        self.assertEqual(quality['total'], 3)
        self.assertGreaterEqual(quality['issue_counts']['duplicate_ids'], 2)
        self.assertGreaterEqual(quality['issue_counts']['missing_fields'], 1)
        self.assertGreaterEqual(quality['issue_counts']['inconsistent_records'], 1)
        self.assertEqual(quality['duplicate_count'], 1)
        self.assertLess(quality['score'], 100)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_csv_upload_imports_and_skips(self):
        csv_content = (
            'parcel_id,owner_name,address,area,land_use,survey_number,latitude,longitude,verification_status\n'
            'P-9200,CSV Owner,20 CSV Street,150.00,Residential,SN-920/1,18.54,73.86,verified\n'
            'P-9201,Second Owner,21 CSV Street,200.00,Agricultural,SN-920/2,,,pending\n'
            'P-9200,Duplicate Owner,22 CSV Street,300.00,Commercial,SN-920/3,18.55,73.87,pending\n'
        )
        upload = SimpleUploadedFile('parcels.csv', csv_content.encode('utf-8'), content_type='text/csv')
        response = self.client.post(reverse('data_sources'), {
            'name': 'Uploaded Test Source',
            'source_type': 'survey',
            'description': 'Test upload',
            'uploaded_file': upload,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        source = DataSource.objects.get(name='Uploaded Test Source')
        self.assertEqual(source.status, 'processed')
        self.assertEqual(source.records_imported, 2)
        self.assertEqual(source.records_skipped, 1)
        self.assertTrue(LandParcel.objects.filter(parcel_id='P-9200').exists())
        second = LandParcel.objects.get(parcel_id='P-9201')
        self.assertIsNone(second.latitude)

    @override_settings(MEDIA_ROOT=tempfile.mkdtemp())
    def test_csv_upload_rejects_bad_headers(self):
        upload = SimpleUploadedFile('bad.csv', b'foo,bar\n1,2\n', content_type='text/csv')
        self.client.post(reverse('data_sources'), {
            'name': 'Bad Source',
            'source_type': 'other',
            'uploaded_file': upload,
        })
        source = DataSource.objects.get(name='Bad Source')
        self.assertEqual(source.status, 'failed')
        self.assertIn('Missing required columns', source.notes)
