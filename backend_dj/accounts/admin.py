from django.contrib import admin

from accounts.models import Host


@admin.register(Host)
class HostAdmin(admin.ModelAdmin):
    """Only superusers see this page (hosts have quiz permissions only)."""

    list_display = ("email", "display_name", "is_active", "is_superuser", "created_at")
    search_fields = ("email", "display_name")
    list_filter = ("is_active", "is_superuser")
    readonly_fields = ("password", "created_at", "last_login")
