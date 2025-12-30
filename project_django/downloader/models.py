"""
Models for the video downloader application.

This module defines models for tracking downloads and configurable download locations.
"""

from django.db import models


class DownloadLocation(models.Model):
    """
    Represents a predefined download folder location.
    Users can select from these locations when downloading videos.
    """

    name = models.CharField(
        max_length=100,
        help_text="Display name for the download location (e.g., 'Desktop', 'Videos')",
    )
    path = models.CharField(
        max_length=500,
        help_text="Absolute path to the download folder",
    )
    is_default = models.BooleanField(
        default=False,
        help_text="Set as the default download location",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "name"]
        verbose_name = "Download Location"
        verbose_name_plural = "Download Locations"

    def __str__(self):
        return f"{self.name} ({self.path})"

    def save(self, *args, **kwargs):
        """Ensure only one default location exists."""
        if self.is_default:
            DownloadLocation.objects.filter(is_default=True).update(is_default=False)
        super().save(*args, **kwargs)


class Download(models.Model):
    """
    Represents a video download request and its status.
    Tracks the download progress from submission to completion.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        EXTRACTING = "extracting", "Extracting Info"
        DOWNLOADING = "downloading", "Downloading"
        PAUSED = "paused", "Paused"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        FAILED = "failed", "Failed"

    url = models.URLField(
        max_length=2000,
        help_text="URL of the video to download",
    )
    title = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text="Video title (extracted from URL)",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    progress = models.FloatField(
        default=0.0,
        help_text="Download progress percentage (0-100)",
    )
    speed = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Current download speed",
    )
    eta = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Estimated time remaining",
    )
    file_path = models.CharField(
        max_length=1000,
        blank=True,
        default="",
        help_text="Path to the downloaded file",
    )
    file_size = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="Size of the downloaded file",
    )
    thumbnail_url = models.URLField(
        max_length=2000,
        blank=True,
        default="",
        help_text="Thumbnail URL of the video",
    )
    error_message = models.TextField(
        blank=True,
        default="",
        help_text="Error message if download failed",
    )
    download_location = models.ForeignKey(
        DownloadLocation,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="downloads",
    )
    format = models.CharField(
        max_length=10,
        choices=[("mp4", "MP4 Video"), ("mp3", "MP3 Audio")],
        default="mp4",
        help_text="Output format (mp4 for video, mp3 for audio)",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Download"
        verbose_name_plural = "Downloads"

    def __str__(self):
        return f"{self.title or self.url[:50]} - {self.status}"
