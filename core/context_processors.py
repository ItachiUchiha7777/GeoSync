from .models import LandParcel


def workspace_context(request):
    """Small global values used by the sidebar and top bar."""
    if not request.user.is_authenticated:
        return {}
    return {
        'nav_pending_count': LandParcel.objects.filter(
            verification_status='pending'
        ).count(),
    }
