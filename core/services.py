"""Simple data-quality and CSV-import helpers for GeoSync.

The harmonization rules are intentionally easy to read. Every parcel is scored
out of 100 and deductions are applied for each data-quality problem found.
"""

import csv
import io
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from .models import (
    LAND_USE_CHOICES,
    VERIFICATION_CHOICES,
    LandParcel,
    normalize_parcel_id,
)

LAND_USE_COLORS = {
    'residential': '#2563eb',
    'commercial': '#7c3aed',
    'industrial': '#f59e0b',
    'agricultural': '#10b981',
    '': '#94a3b8',
}

REQUIRED_FIELDS = [
    ('owner_name', 'Owner name'),
    ('address', 'Property address'),
    ('area', 'Area'),
    ('land_use', 'Land use'),
    ('survey_number', 'Survey number'),
]

ISSUE_META = {
    'missing_fields': {
        'label': 'Missing fields',
        'description': 'Records with blank owner, address, area, land use or survey number.',
        'severity': 'warning',
        'weight': 15,
        'icon': 'file-warning',
    },
    'duplicate_ids': {
        'label': 'Duplicate parcel IDs',
        'description': 'The same parcel ID appears more than once after normalisation.',
        'severity': 'danger',
        'weight': 25,
        'icon': 'copy',
    },
    'missing_coordinates': {
        'label': 'Incomplete coordinates',
        'description': 'Latitude or longitude is missing, so the parcel cannot be mapped.',
        'severity': 'warning',
        'weight': 15,
        'icon': 'map-pin-off',
    },
    'invalid_coordinates': {
        'label': 'Invalid coordinates',
        'description': 'Coordinates fall outside valid latitude/longitude ranges.',
        'severity': 'danger',
        'weight': 30,
        'icon': 'map-pin-x',
    },
    'inconsistent_records': {
        'label': 'Inconsistent records',
        'description': 'Area is zero/negative or the land use value is not recognised.',
        'severity': 'danger',
        'weight': 25,
        'icon': 'triangle-alert',
    },
}

ISSUE_ORDER = [
    'missing_fields',
    'duplicate_ids',
    'missing_coordinates',
    'invalid_coordinates',
    'inconsistent_records',
]


def score_label(score):
    if score >= 90:
        return ('Excellent', 'emerald')
    if score >= 75:
        return ('Good', 'blue')
    if score >= 60:
        return ('Needs attention', 'amber')
    return ('Poor', 'rose')


def _is_blank(value):
    return value is None or str(value).strip() == ''


def get_parcel_issues(parcel, duplicate_ids=None):
    """Return a list of harmonization issues for one parcel."""
    duplicate_ids = duplicate_ids or set()
    issues = []

    missing = [label for field, label in REQUIRED_FIELDS if _is_blank(getattr(parcel, field))]
    if missing:
        issues.append({
            'key': 'missing_fields',
            'label': 'Missing fields',
            'detail': 'Missing: ' + ', '.join(missing),
            'severity': 'warning',
            'weight': ISSUE_META['missing_fields']['weight'],
        })

    if normalize_parcel_id(parcel.parcel_id) in duplicate_ids:
        issues.append({
            'key': 'duplicate_ids',
            'label': 'Duplicate parcel ID',
            'detail': 'Another record uses the same parcel ID after normalisation.',
            'severity': 'danger',
            'weight': ISSUE_META['duplicate_ids']['weight'],
        })

    if parcel.latitude is None or parcel.longitude is None:
        issues.append({
            'key': 'missing_coordinates',
            'label': 'Incomplete coordinates',
            'detail': 'Latitude and longitude are both required to place this parcel on the map.',
            'severity': 'warning',
            'weight': ISSUE_META['missing_coordinates']['weight'],
        })
    else:
        lat, lon = parcel.latitude, parcel.longitude
        invalid = (
            not (-90 <= lat <= 90)
            or not (-180 <= lon <= 180)
            or (abs(lat) < 0.0001 and abs(lon) < 0.0001)
        )
        if invalid:
            issues.append({
                'key': 'invalid_coordinates',
                'label': 'Invalid coordinates',
                'detail': f'Coordinate pair ({lat}, {lon}) is outside the valid range.',
                'severity': 'danger',
                'weight': ISSUE_META['invalid_coordinates']['weight'],
            })

    reasons = []
    if parcel.area is not None and parcel.area <= 0:
        reasons.append('area is zero or negative')
    if parcel.land_use and parcel.land_use not in dict(LAND_USE_CHOICES):
        reasons.append('land use is not recognised')
    if reasons:
        issues.append({
            'key': 'inconsistent_records',
            'label': 'Inconsistent record',
            'detail': '; '.join(reasons).capitalize() + '.',
            'severity': 'danger',
            'weight': ISSUE_META['inconsistent_records']['weight'],
        })

    return issues


def parcel_score(issues):
    return max(0, 100 - sum(issue['weight'] for issue in issues))


def analyze_data_quality():
    """Run all harmonization checks and return a summary for the UI."""
    parcels = list(LandParcel.objects.all())
    groups = defaultdict(list)
    for parcel in parcels:
        key = normalize_parcel_id(parcel.parcel_id)
        if key:
            groups[key].append(parcel)

    duplicate_groups = [
        {'normalized': key, 'parcels': group}
        for key, group in groups.items()
        if len(group) > 1
    ]
    duplicate_ids = {group['normalized'] for group in duplicate_groups}

    flagged = []
    issue_counts = {key: 0 for key in ISSUE_ORDER}
    scores = []

    for parcel in parcels:
        issues = get_parcel_issues(parcel, duplicate_ids)
        score = parcel_score(issues)
        scores.append(score)
        for issue in issues:
            issue_counts[issue['key']] += 1
        if issues:
            flagged.append({'parcel': parcel, 'issues': issues, 'score': score})

    flagged.sort(key=lambda item: (item['score'], item['parcel'].parcel_id))
    total = len(parcels)
    overall_score = round(sum(scores) / total) if total else 100
    missing_records = issue_counts['missing_fields']
    completeness = round(((total - missing_records) / total) * 100) if total else 100

    checks = []
    for key in ISSUE_ORDER:
        meta = ISSUE_META[key]
        checks.append({
            'key': key,
            'label': meta['label'],
            'description': meta['description'],
            'severity': meta['severity'],
            'icon': meta['icon'],
            'count': issue_counts[key],
        })

    return {
        'score': overall_score,
        'score_label': score_label(overall_score)[0],
        'score_color': score_label(overall_score)[1],
        'total': total,
        'clean_count': total - len(flagged),
        'flagged_count': len(flagged),
        'flagged': flagged,
        'issue_counts': issue_counts,
        'checks': checks,
        'duplicate_groups': duplicate_groups,
        'duplicate_count': len(duplicate_groups),
        'completeness': completeness,
    }


def land_use_distribution():
    counts = {key: 0 for key, _ in LAND_USE_CHOICES}
    counts[''] = 0
    for parcel in LandParcel.objects.all().only('land_use'):
        key = parcel.land_use if parcel.land_use in counts else ''
        counts[key] += 1

    total = sum(counts.values())
    labels = dict(LAND_USE_CHOICES)
    labels[''] = 'Not set'

    distribution = []
    for key, count in counts.items():
        distribution.append({
            'key': key,
            'label': labels[key],
            'count': count,
            'percentage': round((count / total) * 100) if total else 0,
            'color': LAND_USE_COLORS[key],
        })
    return distribution


# ---------------------------------------------------------------------------
# CSV import
# ---------------------------------------------------------------------------

CSV_COLUMNS = {
    'parcel_id': ['parcel_id', 'parcelid', 'parcel_no', 'parcel_number', 'parcel'],
    'owner_name': ['owner_name', 'owner', 'land_owner', 'owner_full_name'],
    'address': ['address', 'property_address', 'location'],
    'area': ['area', 'area_sqm', 'area_sq_m', 'area_sq_meters'],
    'land_use': ['land_use', 'land_use_type', 'use_type'],
    'survey_number': ['survey_number', 'survey_no', 'survey'],
    'latitude': ['latitude', 'lat'],
    'longitude': ['longitude', 'lng', 'lon', 'long'],
    'verification_status': ['verification_status', 'status', 'verified'],
}

COLUMN_LABELS = {
    'parcel_id': 'parcel_id',
    'owner_name': 'owner_name',
    'address': 'address',
    'area': 'area',
    'land_use': 'land_use',
    'survey_number': 'survey_number',
    'latitude': 'latitude',
    'longitude': 'longitude',
}


def _normalize_header(value):
    return re.sub(r'[^a-z0-9]+', '_', (value or '').strip().lower()).strip('_')


def _clean(value):
    return (value or '').strip()


def _parse_land_use(value):
    if not value:
        return ''
    for key, label in LAND_USE_CHOICES:
        if value.lower() in (key, label.lower()):
            return key
    return None


def _parse_verification(value):
    if not value:
        return 'pending'
    for key, label in VERIFICATION_CHOICES:
        if value.lower() in (key, label.lower()):
            return key
    return 'pending'


def _parse_coordinate(value, kind):
    """Return (value, error). Blank values are allowed and become None."""
    if not value:
        return None, None
    try:
        number = float(value)
    except ValueError:
        return None, f'{kind} is not a number'
    if kind == 'latitude' and not (-90 <= number <= 90):
        return None, 'latitude must be between -90 and 90'
    if kind == 'longitude' and not (-180 <= number <= 180):
        return None, 'longitude must be between -180 and 180'
    return number, None


def process_source_csv(source):
    """Validate and import the CSV attached to a DataSource.

    Returns a small summary dict and updates the source's status/counts/notes.
    Duplicate parcel IDs are skipped; malformed rows are reported.
    """
    imported = 0
    skipped = 0
    errors = []

    def finish(status, notes=''):
        source.status = status
        source.records_imported = imported
        source.records_skipped = skipped
        source.notes = notes
        source.save(update_fields=['status', 'records_imported', 'records_skipped', 'notes'])
        return {
            'imported': imported,
            'skipped': skipped,
            'errors': errors,
            'status': status,
        }

    try:
        with source.uploaded_file.open('rb') as handle:
            raw = handle.read()
    except OSError:
        errors.append('The uploaded file could not be opened.')
        return finish('failed', '\n'.join(errors))

    if not raw.strip():
        errors.append('The uploaded file is empty.')
        return finish('failed', '\n'.join(errors))

    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('latin-1')

    try:
        reader = csv.DictReader(io.StringIO(text))
        fieldnames = reader.fieldnames or []
        header_map = {_normalize_header(name): name for name in fieldnames if name}

        resolved = {}
        for canonical, aliases in CSV_COLUMNS.items():
            for alias in aliases:
                if alias in header_map:
                    resolved[canonical] = header_map[alias]
                    break

        missing_columns = [
            COLUMN_LABELS[key] for key in COLUMN_LABELS if key not in resolved
        ]
        if missing_columns:
            errors.append('Missing required columns: ' + ', '.join(missing_columns))
            return finish('failed', '\n'.join(errors))

        existing_ids = {
            normalize_parcel_id(value)
            for value in LandParcel.objects.values_list('parcel_id', flat=True)
        }
        imported_ids = set()

        for line_number, row in enumerate(reader, start=2):
            values = {
                canonical: _clean(row.get(header))
                for canonical, header in resolved.items()
            }
            parcel_id = values.get('parcel_id', '')
            if not parcel_id:
                errors.append(f'Row {line_number}: parcel ID is required.')
                skipped += 1
                continue

            normalized = normalize_parcel_id(parcel_id)
            if normalized in existing_ids or normalized in imported_ids:
                errors.append(f'Row {line_number}: duplicate parcel ID "{parcel_id}" was skipped.')
                skipped += 1
                continue

            land_use = _parse_land_use(values.get('land_use', ''))
            if land_use is None:
                errors.append(
                    f'Row {line_number}: invalid land use "{values.get("land_use")}".'
                )
                skipped += 1
                continue

            area = None
            area_text = values.get('area', '')
            if area_text:
                try:
                    area = Decimal(area_text.replace(',', ''))
                except InvalidOperation:
                    errors.append(f'Row {line_number}: area "{area_text}" is not a number.')
                    skipped += 1
                    continue
                if area <= 0:
                    errors.append(f'Row {line_number}: area must be greater than zero.')
                    skipped += 1
                    continue

            latitude, lat_error = _parse_coordinate(values.get('latitude', ''), 'latitude')
            longitude, lon_error = _parse_coordinate(values.get('longitude', ''), 'longitude')
            if lat_error or lon_error:
                errors.append(f'Row {line_number}: {lat_error or lon_error}.')
                skipped += 1
                continue

            LandParcel.objects.create(
                parcel_id=parcel_id,
                owner_name=values.get('owner_name', ''),
                address=values.get('address', ''),
                area=area,
                land_use=land_use,
                survey_number=values.get('survey_number', ''),
                latitude=latitude,
                longitude=longitude,
                verification_status=_parse_verification(values.get('verification_status', '')),
                data_source=source,
            )
            imported_ids.add(normalized)
            existing_ids.add(normalized)
            imported += 1

    except csv.Error as exc:
        errors.append(f'The CSV file could not be parsed: {exc}')
        return finish('failed', '\n'.join(errors))
    except Exception as exc:  # Keep the upload page friendly if anything unexpected happens.
        errors.append(f'Import failed: {exc}')
        return finish('failed', '\n'.join(errors))

    if not imported and not skipped:
        errors.append('No data rows were found in the file.')

    notes = '\n'.join(errors[:8])
    if len(errors) > 8:
        notes += f'\n…and {len(errors) - 8} more issue(s).'
    return finish('processed', notes)
