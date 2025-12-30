"""
Django admin configuration for the downloader app.
"""

from django.contrib import admin

from .models import Download, DownloadLocation


@admin.register(DownloadLocation)
class DownloadLocationAdmin(admin.ModelAdmin):
    """Admin configuration for DownloadLocation model."""

    list_display = ["name", "path", "is_default", "created_at"]
    list_filter = ["is_default"]
    search_fields = ["name", "path"]
    ordering = ["-is_default", "name"]


@admin.register(Download)
class DownloadAdmin(admin.ModelAdmin):
    """Admin configuration for Download model."""

    list_display = [
        "title_short",
        "status",
        "progress",
        "download_location",
        "created_at",
    ]
    list_filter = ["status", "download_location", "created_at"]
    search_fields = ["title", "url", "file_path"]
    readonly_fields = [
        "url",
        "title",
        "status",
        "progress",
        "speed",
        "eta",
        "file_path",
        "file_size",
        "thumbnail_url",
        "error_message",
        "created_at",
        "updated_at",
    ]
    ordering = ["-created_at"]

    def title_short(self, obj):
        """Return a truncated title for display."""
        title = obj.title or obj.url
        return title[:50] + "..." if len(title) > 50 else title

    title_short.short_description = "Title"

    def has_add_permission(self, request):
        """Disable adding downloads through admin."""
        return False
