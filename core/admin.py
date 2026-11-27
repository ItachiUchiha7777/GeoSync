from django.contrib import admin

from .models import DataSource, LandParcel


@admin.register(LandParcel)
class LandParcelAdmin(admin.ModelAdmin):
    list_display = (
        'parcel_id', 'owner_name', 'land_use', 'area',
        'verification_status', 'data_source', 'updated_at',
    )
    list_filter = ('verification_status', 'land_use', 'data_source')
    search_fields = ('parcel_id', 'owner_name', 'address', 'survey_number')
    list_editable = ('verification_status',)


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'source_type', 'status', 'records_imported',
        'records_skipped', 'uploaded_at',
    )
    list_filter = ('source_type', 'status')
    search_fields = ('name', 'description')
