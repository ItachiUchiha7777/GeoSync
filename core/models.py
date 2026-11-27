import re

from django.db import models


LAND_USE_CHOICES = [
    ('residential', 'Residential'),
    ('commercial', 'Commercial'),
    ('industrial', 'Industrial'),
    ('agricultural', 'Agricultural'),
]

VERIFICATION_CHOICES = [
    ('pending', 'Pending'),
    ('verified', 'Verified'),
    ('rejected', 'Rejected'),
]

SOURCE_TYPE_CHOICES = [
    ('municipal', 'Municipal Land Records'),
    ('satellite', 'Satellite Imagery'),
    ('survey', 'Survey Department'),
    ('gis', 'GIS Dataset'),
    ('other', 'Other'),
]

SOURCE_STATUS_CHOICES = [
    ('processing', 'Processing'),
    ('processed', 'Processed'),
    ('failed', 'Failed'),
]


def normalize_parcel_id(value):
    """Return a comparison-friendly version of a parcel ID.

    ``P-1015``, ``p 1015`` and ``p_1015`` all become ``P1015``. This lets the
    harmonization module spot IDs that refer to the same parcel but were
    formatted differently by different departments.
    """
    return re.sub(r'[^A-Z0-9]', '', (value or '').upper())


class DataSource(models.Model):
    name = models.CharField(max_length=150)
    source_type = models.CharField(
        max_length=20, choices=SOURCE_TYPE_CHOICES, default='municipal'
    )
    description = models.TextField(blank=True)
    uploaded_file = models.FileField(upload_to='sources/%Y/%m/', blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    # Import summary (filled in after a CSV upload is processed)
    status = models.CharField(
        max_length=20, choices=SOURCE_STATUS_CHOICES, default='processing'
    )
    records_imported = models.PositiveIntegerField(default=0)
    records_skipped = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.name

    @property
    def type_label(self):
        return self.get_source_type_display()

    @property
    def status_label(self):
        return self.get_status_display()


class LandParcel(models.Model):
    parcel_id = models.CharField(max_length=50, db_index=True)
    owner_name = models.CharField(max_length=150, blank=True)
    address = models.TextField(blank=True)
    area = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text='Area in square metres',
    )
    land_use = models.CharField(
        max_length=20, choices=LAND_USE_CHOICES, blank=True
    )
    survey_number = models.CharField(max_length=60, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    verification_status = models.CharField(
        max_length=20, choices=VERIFICATION_CHOICES, default='pending'
    )
    data_source = models.ForeignKey(
        DataSource, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='parcels',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.parcel_id} — {self.owner_name or "Unassigned"}'

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def has_valid_coordinates(self):
        if not self.has_coordinates:
            return False
        return (
            -90 <= self.latitude <= 90
            and -180 <= self.longitude <= 180
            and not (abs(self.latitude) < 0.0001 and abs(self.longitude) < 0.0001)
        )

    @property
    def land_use_label(self):
        return self.get_land_use_display() if self.land_use else "Not set"

    @property
    def status_label(self):
        return self.get_verification_status_display()

    @property
    def initials(self):
        parts = (self.owner_name or '').split()
        return ''.join(part[0] for part in parts[:2]).upper() or '?'

    def save(self, *args, **kwargs):
        # Keep IDs tidy for manually entered records.
        if self.parcel_id:
            self.parcel_id = self.parcel_id.strip()
        super().save(*args, **kwargs)
