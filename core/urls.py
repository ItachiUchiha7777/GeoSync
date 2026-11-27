from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import StyledAuthenticationForm

urlpatterns = [
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='registration/login.html',
            authentication_form=StyledAuthenticationForm,
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    path('', views.dashboard, name='dashboard'),
    path('parcels/', views.parcel_list, name='parcel_list'),
    path('parcels/add/', views.parcel_create, name='parcel_create'),
    path('parcels/<int:pk>/', views.parcel_detail, name='parcel_detail'),
    path('parcels/<int:pk>/edit/', views.parcel_update, name='parcel_update'),
    path('parcels/<int:pk>/delete/', views.parcel_delete, name='parcel_delete'),
    path('parcels/<int:pk>/verify/', views.parcel_verify, name='parcel_verify'),

    path('map/', views.map_view, name='map'),
    path('sources/', views.data_sources, name='data_sources'),
    path('sources/<int:pk>/delete/', views.data_source_delete, name='data_source_delete'),
    path('harmonization/', views.harmonization, name='harmonization'),
    path('reports/', views.reports, name='reports'),
    path('settings/', views.settings_view, name='settings'),
]
