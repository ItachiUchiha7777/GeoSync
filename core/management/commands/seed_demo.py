from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.models import DataSource, LandParcel

SOURCES = [
    {
        'key': 'municipal',
        'name': 'Municipal Land Registry',
        'source_type': 'municipal',
        'description': 'Core property ownership and tax records from Pune Municipal Corporation.',
        'records_imported': 8,
        'records_skipped': 0,
        'days_ago': 26,
    },
    {
        'key': 'satellite',
        'name': 'Satellite Imagery — Cartosat-3',
        'source_type': 'satellite',
        'description': 'Building footprint and land-cover change detection for pilot wards.',
        'records_imported': 4,
        'records_skipped': 1,
        'days_ago': 17,
    },
    {
        'key': 'survey',
        'name': 'Survey Department Cadastre',
        'source_type': 'survey',
        'description': 'Cadastral survey boundaries and survey numbers across municipal wards.',
        'records_imported': 6,
        'records_skipped': 2,
        'days_ago': 8,
    },
    {
        'key': 'gis',
        'name': 'City GIS Open Data',
        'source_type': 'gis',
        'description': 'Open geospatial layers including roads, ward boundaries and land-use zones.',
        'records_imported': 4,
        'records_skipped': 0,
        'days_ago': 3,
    },
]

# day_offsets spread registrations over the last six months for the reports chart.
PARCELS = [
    ('P-1001', 'Aarav Deshmukh', '14 Lotus Residency, Baner Road, Pune 411045', 420.50, 'residential', 'SN-501/2', 18.559000, 73.780000, 'verified', 'municipal', 155),
    ('P-1002', 'Meera Kulkarni', 'Shop 8, Sunrise Plaza, FC Road, Pune 411004', 85.00, 'commercial', 'SN-118/1', 18.523600, 73.841500, 'verified', 'municipal', 148),
    ('P-1003', 'Rohan Patil', 'Plot 22, Bhosari Industrial Estate, Pune 411026', 1250.75, 'industrial', 'SN-903/4', 18.629800, 73.847200, 'pending', 'satellite', 140),
    ('P-1004', 'Sunita Jadhav', 'Gat 45, Wagholi Agricultural Zone, Pune 412207', 5600.00, 'agricultural', 'SN-77/2', 18.579300, 73.978700, 'pending', 'survey', 132),
    ('P-1005', 'Imran Shaikh', '7 Rose Villa, Koregaon Park, Pune 411001', 310.00, 'residential', 'SN-230/5', 18.536200, 73.894100, 'verified', 'municipal', 124),
    ('P-1006', 'Priya Nair', 'Office 301, Cyber Heights, Hinjawadi, Pune 411057', 640.25, 'commercial', 'SN-612/3', 18.591300, 73.738900, 'verified', 'gis', 116),
    ('P-1007', 'Vikram Joshi', 'Gat 12, Mulshi Road, Pune 412108', 3200.00, 'agricultural', 'SN-88/1', 18.500200, 73.690100, 'rejected', 'survey', 108),
    ('P-1008', 'Ananya Rao', 'Flat 4B, Green Meadows, Kothrud, Pune 411038', 175.50, 'residential', 'SN-342/7', 18.507400, 73.807700, 'verified', 'municipal', 100),
    # Deliberately incomplete coordinates (harmonization demo)
    ('P-1009', 'Kabir Mehta', 'Plot 5, Hadapsar Commercial Hub, Pune 411028', 980.00, 'commercial', 'SN-455/2', None, None, 'pending', 'satellite', 92),
    ('P-1010', 'Neha Bhatt', 'Survey 201, Pashan Lake Road, Pune 411021', 760.00, 'residential', 'SN-201/4', 18.537500, 73.789800, 'verified', 'gis', 84),
    ('P-1011', 'Arjun Sinha', 'Unit 9, Chakan Industrial Park, Pune 410501', 4500.00, 'industrial', 'SN-990/8', 18.760200, 73.863100, 'verified', 'municipal', 76),
    # Deliberately zero area (inconsistent record demo)
    ('P-1012', 'Sneha Desai', 'Gat 33, Urse Agricultural Belt, Pune 410506', 0, 'agricultural', 'SN-67/3', 18.732000, 73.681000, 'pending', 'survey', 68),
    ('P-1013', 'Farhan Khan', 'Shop 12, Camp Market, Pune 411001', 62.00, 'commercial', 'SN-77/9', 18.515000, 73.878000, 'verified', 'municipal', 60),
    ('P-1014', 'Isha Verma', 'Villa 3, NIBM Annexe, Pune 411048', 520.75, 'residential', 'SN-888/2', 18.462000, 73.901000, 'pending', 'gis', 52),
    # Duplicate pair: both normalise to P1015
    ('P-1015', 'Devika Menon', 'Plot 17, Baner Hill, Pune 411045', 890.00, 'residential', 'SN-410/6', 18.565000, 73.792000, 'pending', 'survey', 44),
    ('p 1015', 'Devika Menon', 'Plot 17A, Baner Hill, Pune 411045', 890.00, 'residential', 'SN-410/6', 18.565200, 73.792200, 'pending', 'municipal', 40),
    ('P-1016', 'Manish Gupta', 'Warehouse 2, Talegaon Logistics Park, Pune 410507', 2200.00, 'industrial', 'SN-713/1', 18.735000, 73.675000, 'verified', 'satellite', 34),
    # Deliberately invalid latitude (harmonization demo)
    ('P-1017', 'Ritu Shah', 'Bungalow 9, Model Colony, Pune 411016', 380.00, 'residential', 'SN-150/8', 95.500000, 73.830000, 'pending', 'gis', 28),
    ('P-1018', 'Sameer Ali', 'Gat 61, Kesnand Road, Pune 412207', 1800.00, 'agricultural', 'SN-205/3', 18.601000, 73.995000, 'pending', 'survey', 21),
    ('P-1019', 'Pooja Iyer', 'Office 12, Amanora Business Park, Pune 411028', 510.00, 'commercial', 'SN-620/5', 18.515200, 73.937000, 'verified', 'municipal', 14),
    # Deliberately missing owner, address, land use and survey number
    ('P-1020', '', '', 240.00, '', '', 18.548000, 73.870000, 'pending', 'satellite', 9),
    ('P-1021', 'Nitin Chavan', 'Gat 9, Pirangut, Pune 412115', 4100.00, 'agricultural', 'SN-91/4', 18.515000, 73.621000, 'verified', 'survey', 4),
]


class Command(BaseCommand):
    help = 'Create demo data sources, land parcels and the admin account for GeoSync.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete existing land parcels and data sources before seeding.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        admin, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@geosync.local',
                'first_name': 'Arjun',
                'last_name': 'Mehta',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin.set_password('admin123')
            admin.save()
            self.stdout.write(self.style.SUCCESS('Created admin user (admin / admin123).'))
        else:
            self.stdout.write('Admin user already exists.')

        if options['reset']:
            LandParcel.objects.all().delete()
            DataSource.objects.all().delete()
            self.stdout.write(self.style.WARNING('Existing parcels and data sources were cleared.'))

        if LandParcel.objects.exists():
            self.stdout.write(self.style.WARNING(
                'Demo parcels already exist. Re-run with --reset to rebuild the dataset.'
            ))
            return

        now = timezone.now()
        sources = {}
        for item in SOURCES:
            source = DataSource.objects.create(
                name=item['name'],
                source_type=item['source_type'],
                description=item['description'],
                status='processed',
                records_imported=item['records_imported'],
                records_skipped=item['records_skipped'],
            )
            DataSource.objects.filter(pk=source.pk).update(
                uploaded_at=now - timedelta(days=item['days_ago'])
            )
            sources[item['key']] = source

        for index, row in enumerate(PARCELS):
            (
                parcel_id, owner, address, area, land_use,
                survey_number, latitude, longitude, status, source_key, days_ago,
            ) = row
            parcel = LandParcel.objects.create(
                parcel_id=parcel_id,
                owner_name=owner,
                address=address,
                area=area,
                land_use=land_use,
                survey_number=survey_number,
                latitude=latitude,
                longitude=longitude,
                verification_status=status,
                data_source=sources[source_key],
            )
            created_at = now - timedelta(days=days_ago)
            updated_at = created_at + timedelta(days=1, hours=index % 6)
            LandParcel.objects.filter(pk=parcel.pk).update(
                created_at=created_at,
                updated_at=updated_at,
            )

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(SOURCES)} data sources and {len(PARCELS)} land parcels.'
        ))
        self.stdout.write('Sign in at http://127.0.0.1:8000/login/ with admin / admin123')
