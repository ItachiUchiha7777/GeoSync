from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import (
    LAND_USE_CHOICES,
    DataSource,
    LandParcel,
    normalize_parcel_id,
)

INPUT = (
    'w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm '
    'text-slate-800 placeholder:text-slate-400 shadow-sm outline-none transition '
    'focus:border-blue-500 focus:ring-4 focus:ring-blue-500/10'
)
SELECT = INPUT + ' appearance-none cursor-pointer'
TEXTAREA = INPUT + ' min-h-[96px] resize-y'


class StyledAuthenticationForm(AuthenticationForm):
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': INPUT,
            'placeholder': 'Enter your username',
            'autocomplete': 'username',
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': INPUT,
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        })
    )


class LandParcelForm(forms.ModelForm):
    class Meta:
        model = LandParcel
        fields = [
            'parcel_id', 'owner_name', 'address', 'area', 'land_use',
            'survey_number', 'latitude', 'longitude', 'verification_status',
            'data_source',
        ]
        widgets = {
            'parcel_id': forms.TextInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. P-1024',
            }),
            'owner_name': forms.TextInput(attrs={
                'class': INPUT, 'placeholder': 'Full name of the land owner',
            }),
            'address': forms.Textarea(attrs={
                'class': TEXTAREA,
                'placeholder': 'Street, locality, city and postal code',
                'rows': 3,
            }),
            'area': forms.NumberInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. 450.00', 'step': '0.01',
                'min': '0.01',
            }),
            'land_use': forms.Select(attrs={'class': SELECT}),
            'survey_number': forms.TextInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. SN-204/3',
            }),
            'latitude': forms.NumberInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. 18.520430', 'step': '0.000001',
            }),
            'longitude': forms.NumberInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. 73.856744', 'step': '0.000001',
            }),
            'verification_status': forms.Select(attrs={'class': SELECT}),
            'data_source': forms.Select(attrs={'class': SELECT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Every core field is required for a manually entered record.
        for name in ['parcel_id', 'owner_name', 'address', 'area', 'land_use', 'survey_number']:
            self.fields[name].required = True
        self.fields['land_use'].choices = [
            ('', 'Select a land use type')
        ] + list(LAND_USE_CHOICES)
        self.fields['data_source'].empty_label = 'No linked source (manual entry)'
        self.fields['latitude'].help_text = 'Between -90 and 90. Leave both coordinates blank if unknown.'
        self.fields['longitude'].help_text = 'Between -180 and 180.'

    def clean_parcel_id(self):
        parcel_id = (self.cleaned_data.get('parcel_id') or '').strip()
        if not parcel_id:
            raise ValidationError('A parcel ID is required.')
        normalized = normalize_parcel_id(parcel_id)
        others = LandParcel.objects.exclude(pk=self.instance.pk)
        for existing in others.values_list('parcel_id', flat=True):
            if normalize_parcel_id(existing) == normalized:
                raise ValidationError(
                    'A parcel with this ID already exists (IDs are compared ignoring '
                    'spaces, dashes and letter case).'
                )
        return parcel_id

    def clean_area(self):
        area = self.cleaned_data.get('area')
        if area is not None and area <= 0:
            raise ValidationError('Area must be greater than zero.')
        return area

    def clean(self):
        cleaned = super().clean()
        latitude = cleaned.get('latitude')
        longitude = cleaned.get('longitude')

        if (latitude is None) != (longitude is None):
            raise ValidationError(
                'Please provide both latitude and longitude, or leave both blank.'
            )

        if latitude is not None and not (-90 <= latitude <= 90):
            self.add_error('latitude', 'Latitude must be between -90 and 90.')
        if longitude is not None and not (-180 <= longitude <= 180):
            self.add_error('longitude', 'Longitude must be between -180 and 180.')
        if latitude == 0 and longitude == 0:
            raise ValidationError('Coordinates (0, 0) are not a valid parcel location.')

        return cleaned


class DataSourceForm(forms.ModelForm):
    class Meta:
        model = DataSource
        fields = ['name', 'source_type', 'description', 'uploaded_file']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': INPUT, 'placeholder': 'e.g. Municipal Land Registry — June 2026',
            }),
            'source_type': forms.Select(attrs={'class': SELECT}),
            'description': forms.Textarea(attrs={
                'class': TEXTAREA,
                'placeholder': 'What does this dataset contain?',
                'rows': 3,
            }),
            'uploaded_file': forms.ClearableFileInput(attrs={
                'class': (
                    'block w-full cursor-pointer rounded-xl border border-dashed '
                    'border-slate-300 bg-slate-50 px-3.5 py-3 text-sm text-slate-500 '
                    'transition hover:border-blue-400 hover:bg-blue-50/40 '
                    'file:mr-3 file:rounded-lg file:border-0 file:bg-blue-600 '
                    'file:px-3 file:py-2 file:text-xs file:font-semibold file:text-white '
                    'file:cursor-pointer'
                ),
                'accept': '.csv,text/csv',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['description'].required = False
        self.fields['uploaded_file'].required = True

    def clean_uploaded_file(self):
        uploaded = self.cleaned_data.get('uploaded_file')
        if not uploaded:
            raise ValidationError('Please choose a CSV file to upload.')
        if not uploaded.name.lower().endswith('.csv'):
            raise ValidationError('Only .csv files are supported.')
        if uploaded.size > 5 * 1024 * 1024:
            raise ValidationError('The file is larger than 5 MB. Please split the dataset.')
        return uploaded


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': INPUT, 'placeholder': 'First name'}),
            'last_name': forms.TextInput(attrs={'class': INPUT, 'placeholder': 'Last name'}),
            'email': forms.EmailInput(attrs={'class': INPUT, 'placeholder': 'you@example.com'}),
        }


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {
            'old_password': 'Enter your current password',
            'new_password1': 'Choose a new password',
            'new_password2': 'Repeat the new password',
        }
        for name, field in self.fields.items():
            field.widget.attrs.update({
                'class': INPUT,
                'placeholder': placeholders.get(name, ''),
            })
