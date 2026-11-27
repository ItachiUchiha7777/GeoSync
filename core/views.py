from datetime import date, datetime, time

from django import get_version
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import (
    DataSourceForm,
    LandParcelForm,
    ProfileForm,
    StyledPasswordChangeForm,
)
from .models import (
    LAND_USE_CHOICES,
    VERIFICATION_CHOICES,
    DataSource,
    LandParcel,
    normalize_parcel_id,
)
from .services import (
    analyze_data_quality,
    get_parcel_issues,
    land_use_distribution,
    parcel_score,
    process_source_csv,
)

# Default map centre (Pune, India) used when there are no mapped parcels.
DEFAULT_CENTER = [18.5204, 73.8567]


def _map_records(queryset):
    """Convert parcels into plain dictionaries for Leaflet."""
    records = []
    for parcel in queryset:
        if not parcel.has_valid_coordinates:
            continue
        records.append({
            'id': parcel.pk,
            'parcel_id': parcel.parcel_id,
            'owner_name': parcel.owner_name or 'Owner not recorded',
            'address': parcel.address or 'Address not recorded',
            'land_use': parcel.land_use_label,
            'land_use_key': parcel.land_use or '',
            'area': f'{parcel.area:,.2f}' if parcel.area is not None else None,
            'survey_number': parcel.survey_number or '—',
            'status': parcel.status_label,
            'status_key': parcel.verification_status,
            'lat': parcel.latitude,
            'lng': parcel.longitude,
            'url': reverse('parcel_detail', args=[parcel.pk]),
        })
    return records


def _map_center(records):
    if not records:
        return DEFAULT_CENTER
    return [
        sum(record['lat'] for record in records) / len(records),
        sum(record['lng'] for record in records) / len(records),
    ]


def _duplicate_ids():
    groups = {}
    for parcel_id in LandParcel.objects.values_list('parcel_id', flat=True):
        key = normalize_parcel_id(parcel_id)
        groups[key] = groups.get(key, 0) + 1
    return {key for key, count in groups.items() if count > 1 and key}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@login_required
def dashboard(request):
    parcels = LandParcel.objects.all()
    total = parcels.count()
    verified = parcels.filter(verification_status='verified').count()
    pending = parcels.filter(verification_status='pending').count()
    rejected = parcels.filter(verification_status='rejected').count()
    sources = DataSource.objects.all()
    quality = analyze_data_quality()
    recent = parcels.select_related('data_source')[:6]
    activity = sources[:5]
    mapped = _map_records(parcels.exclude(latitude__isnull=True).exclude(longitude__isnull=True)[:250])

    context = {
        'page_title': 'Dashboard',
        'page_subtitle': 'A single view of your city’s land records.',
        'total': total,
        'verified': verified,
        'pending': pending,
        'rejected': rejected,
        'source_count': sources.count(),
        'verified_pct': round((verified / total) * 100) if total else 0,
        'quality': quality,
        'recent': recent,
        'activity': activity,
        'map_records': mapped,
        'map_center': _map_center(mapped),
        'today': timezone.localtime(),
    }
    return render(request, 'core/dashboard.html', context)


# ---------------------------------------------------------------------------
# Land records CRUD
# ---------------------------------------------------------------------------

@login_required
def parcel_list(request):
    parcels = LandParcel.objects.select_related('data_source').all()
    query = (request.GET.get('q') or '').strip()
    land_use = request.GET.get('land_use') or ''
    status = request.GET.get('status') or ''

    if query:
        parcels = parcels.filter(
            Q(parcel_id__icontains=query)
            | Q(owner_name__icontains=query)
            | Q(address__icontains=query)
            | Q(survey_number__icontains=query)
        )
    if land_use:
        parcels = parcels.filter(land_use=land_use)
    if status:
        parcels = parcels.filter(verification_status=status)

    total_results = parcels.count()
    verified_results = parcels.filter(verification_status='verified').count()
    mapped_results = (
        parcels.exclude(latitude__isnull=True)
        .exclude(longitude__isnull=True)
        .filter(
            latitude__gte=-90, latitude__lte=90,
            longitude__gte=-180, longitude__lte=180,
        )
        .exclude(latitude=0, longitude=0)
        .count()
    )
    paginator = Paginator(parcels, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    context = {
        'page_title': 'Land Records',
        'page_subtitle': 'Search, review and maintain urban land parcels.',
        'page_obj': page_obj,
        'total_results': total_results,
        'verified_results': verified_results,
        'mapped_results': mapped_results,
        'query': query,
        'land_use_filter': land_use,
        'status_filter': status,
        'land_use_choices': LAND_USE_CHOICES,
        'status_choices': VERIFICATION_CHOICES,
        'has_filters': bool(query or land_use or status),
    }
    return render(request, 'core/parcel_list.html', context)


@login_required
def parcel_detail(request, pk):
    parcel = get_object_or_404(
        LandParcel.objects.select_related('data_source'), pk=pk
    )
    duplicate_ids = _duplicate_ids()
    issues = get_parcel_issues(parcel, duplicate_ids)
    score = parcel_score(issues)
    mapped = _map_records([parcel]) if parcel.has_valid_coordinates else []

    context = {
        'page_title': parcel.parcel_id,
        'page_subtitle': parcel.owner_name or 'Land parcel details',
        'parcel': parcel,
        'issues': issues,
        'quality_score': score,
        'map_records': mapped,
        'map_center': [parcel.latitude, parcel.longitude] if mapped else DEFAULT_CENTER,
    }
    return render(request, 'core/parcel_detail.html', context)


@login_required
def parcel_create(request):
    form = LandParcelForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        parcel = form.save()
        messages.success(request, f'Land parcel {parcel.parcel_id} was added successfully.')
        return redirect('parcel_detail', pk=parcel.pk)

    context = {
        'page_title': 'Add Land Parcel',
        'page_subtitle': 'Register a new urban land record.',
        'form': form,
        'is_edit': False,
    }
    return render(request, 'core/parcel_form.html', context)


@login_required
def parcel_update(request, pk):
    parcel = get_object_or_404(LandParcel, pk=pk)
    form = LandParcelForm(request.POST or None, instance=parcel)
    if request.method == 'POST' and form.is_valid():
        parcel = form.save()
        messages.success(request, f'Land parcel {parcel.parcel_id} was updated.')
        return redirect('parcel_detail', pk=parcel.pk)

    context = {
        'page_title': 'Edit Land Parcel',
        'page_subtitle': f'Updating record {parcel.parcel_id}.',
        'form': form,
        'parcel': parcel,
        'is_edit': True,
    }
    return render(request, 'core/parcel_form.html', context)


@login_required
@require_POST
def parcel_delete(request, pk):
    parcel = get_object_or_404(LandParcel, pk=pk)
    parcel_id = parcel.parcel_id
    parcel.delete()
    messages.success(request, f'Land parcel {parcel_id} was deleted.')

    next_url = request.POST.get('next', '')
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(next_url)
    return redirect('parcel_list')


@login_required
@require_POST
def parcel_verify(request, pk):
    parcel = get_object_or_404(LandParcel, pk=pk)
    parcel.verification_status = 'verified'
    parcel.save(update_fields=['verification_status', 'updated_at'])
    messages.success(request, f'{parcel.parcel_id} is now marked as verified.')
    return redirect('parcel_detail', pk=parcel.pk)


# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------

@login_required
def map_view(request):
    mapped_queryset = (
        LandParcel.objects.exclude(latitude__isnull=True)
        .exclude(longitude__isnull=True)
        .select_related('data_source')
    )
    mapped = _map_records(mapped_queryset)

    context = {
        'page_title': 'GIS Map',
        'page_subtitle': 'Explore every mapped parcel on OpenStreetMap.',
        'map_records': mapped,
        'map_center': _map_center(mapped),
        'mapped_count': len(mapped),
        'unmapped_count': LandParcel.objects.count() - len(mapped),
        'land_use_choices': LAND_USE_CHOICES,
        'status_choices': VERIFICATION_CHOICES,
    }
    return render(request, 'core/map.html', context)


# ---------------------------------------------------------------------------
# Data sources
# ---------------------------------------------------------------------------

@login_required
def data_sources(request):
    form = DataSourceForm(request.POST or None, request.FILES or None)

    if request.method == 'POST' and form.is_valid():
        source = form.save(commit=False)
        source.status = 'processing'
        source.save()
        summary = process_source_csv(source)

        if summary['status'] == 'failed':
            messages.error(
                request,
                f'“{source.name}” could not be imported. Check the file format and try again.',
            )
        else:
            messages.success(
                request,
                f'“{source.name}” processed: {summary["imported"]} imported, '
                f'{summary["skipped"]} skipped.',
            )
            if summary['errors']:
                messages.warning(
                    request,
                    f'{len(summary["errors"])} row issue(s) were recorded in the import log.',
                )
        return redirect('data_sources')

    sources = DataSource.objects.annotate(parcel_count=Count('parcels'))
    context = {
        'page_title': 'Data Sources',
        'page_subtitle': 'Bring municipal, survey, satellite and GIS datasets together.',
        'form': form,
        'sources': sources,
        'source_total': sources.count(),
        'imported_total': DataSource.objects.aggregate(total=Sum('records_imported'))['total'] or 0,
        'skipped_total': DataSource.objects.aggregate(total=Sum('records_skipped'))['total'] or 0,
        'quality': analyze_data_quality(),
    }
    return render(request, 'core/data_sources.html', context)


@login_required
@require_POST
def data_source_delete(request, pk):
    source = get_object_or_404(DataSource, pk=pk)
    name = source.name
    if source.uploaded_file:
        source.uploaded_file.delete(save=False)
    source.delete()
    messages.success(request, f'Data source “{name}” was removed.')
    return redirect('data_sources')


# ---------------------------------------------------------------------------
# Harmonization, reports and settings
# ---------------------------------------------------------------------------

@login_required
def harmonization(request):
    quality = analyze_data_quality()
    context = {
        'page_title': 'Data Harmonization',
        'page_subtitle': 'Find and fix inconsistencies across integrated datasets.',
        'quality': quality,
        'land_use_distribution': land_use_distribution(),
    }
    return render(request, 'core/harmonization.html', context)


@login_required
def reports(request):
    parcels = LandParcel.objects.all()
    total = parcels.count()
    verified = parcels.filter(verification_status='verified').count()
    pending = parcels.filter(verification_status='pending').count()
    rejected = parcels.filter(verification_status='rejected').count()
    total_area = parcels.aggregate(total=Sum('area'))['total'] or 0
    quality = analyze_data_quality()
    distribution = land_use_distribution()
    area_by_use = {
        row['land_use']: row['total'] or 0
        for row in parcels.values('land_use').annotate(total=Sum('area'))
    }
    for item in distribution:
        item['area'] = area_by_use.get(item['key'], 0)

    sources = list(
        DataSource.objects.annotate(parcel_count=Count('parcels')).order_by('-uploaded_at')
    )
    imported_max = max((source.records_imported for source in sources), default=0)

    # Registrations over the last six months.
    today = timezone.localtime(timezone.now()).date()
    months = []
    first_of_month = today.replace(day=1)
    for offset in range(5, -1, -1):
        index = first_of_month.year * 12 + (first_of_month.month - 1) - offset
        year, month = divmod(index, 12)
        months.append(date(year, month + 1, 1))

    period_start = timezone.make_aware(datetime.combine(months[0], time.min))
    rows = (
        parcels.filter(created_at__gte=period_start)
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(total=Count('id'))
        .order_by('month')
    )
    monthly_counts = {}
    for row in rows:
        month_value = timezone.localtime(row['month']).date()
        monthly_counts[(month_value.year, month_value.month)] = row['total']

    monthly_labels = [month.strftime('%b %Y') for month in months]
    monthly_values = [monthly_counts.get((month.year, month.month), 0) for month in months]

    context = {
        'page_title': 'Reports',
        'page_subtitle': 'Understand registration progress and data quality at a glance.',
        'total': total,
        'verified': verified,
        'pending': pending,
        'rejected': rejected,
        'total_area': total_area,
        'quality': quality,
        'distribution': distribution,
        'sources': sources,
        'imported_max': imported_max,
        'chart_labels': [item['label'] for item in distribution],
        'chart_values': [item['count'] for item in distribution],
        'chart_colors': [item['color'] for item in distribution],
        'verification_labels': ['Verified', 'Pending', 'Rejected'],
        'verification_values': [verified, pending, rejected],
        'monthly_labels': monthly_labels,
        'monthly_values': monthly_values,
    }
    return render(request, 'core/reports.html', context)


@login_required
def settings_view(request):
    profile_form = ProfileForm(instance=request.user)
    password_form = StyledPasswordChangeForm(user=request.user)

    if request.method == 'POST':
        if 'update_profile' in request.POST:
            profile_form = ProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Your profile has been updated.')
                return redirect('settings')
        elif 'change_password' in request.POST:
            password_form = StyledPasswordChangeForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Your password has been changed.')
                return redirect('settings')

    context = {
        'page_title': 'Settings',
        'page_subtitle': 'Manage your account and workspace details.',
        'profile_form': profile_form,
        'password_form': password_form,
        'total_parcels': LandParcel.objects.count(),
        'total_sources': DataSource.objects.count(),
        'quality': analyze_data_quality(),
        'django_version': get_version(),
    }
    return render(request, 'core/settings.html', context)
