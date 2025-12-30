"""
Tests for the video downloader application.
"""

from django.test import Client, TestCase
from django.urls import reverse

from .models import Download, DownloadLocation


class DownloadLocationModelTest(TestCase):
    """Tests for the DownloadLocation model."""

    def test_create_download_location(self):
        """Test creating a download location."""
        location = DownloadLocation.objects.create(
            name="Desktop",
            path="/Users/test/Desktop",
            is_default=True,
        )
        self.assertEqual(location.name, "Desktop")
        self.assertEqual(location.path, "/Users/test/Desktop")
        self.assertTrue(location.is_default)
        self.assertIn("Desktop", str(location))

    def test_only_one_default_location(self):
        """Test that only one location can be default."""
        loc1 = DownloadLocation.objects.create(
            name="Location 1",
            path="/path/1",
            is_default=True,
        )
        loc2 = DownloadLocation.objects.create(
            name="Location 2",
            path="/path/2",
            is_default=True,
        )

        # Refresh from database
        loc1.refresh_from_db()
        loc2.refresh_from_db()

        # Only loc2 should be default now
        self.assertFalse(loc1.is_default)
        self.assertTrue(loc2.is_default)


class DownloadModelTest(TestCase):
    """Tests for the Download model."""

    def test_create_download(self):
        """Test creating a download record."""
        download = Download.objects.create(
            url="https://www.youtube.com/watch?v=test123",
            status=Download.Status.PENDING,
        )
        self.assertEqual(download.url, "https://www.youtube.com/watch?v=test123")
        self.assertEqual(download.status, Download.Status.PENDING)
        self.assertEqual(download.progress, 0.0)

    def test_download_status_choices(self):
        """Test all status choices are valid."""
        statuses = [
            Download.Status.PENDING,
            Download.Status.EXTRACTING,
            Download.Status.DOWNLOADING,
            Download.Status.PROCESSING,
            Download.Status.COMPLETED,
            Download.Status.FAILED,
        ]
        for status in statuses:
            download = Download.objects.create(
                url="https://example.com/video",
                status=status,
            )
            self.assertEqual(download.status, status)


class IndexViewTest(TestCase):
    """Tests for the IndexView."""

    def setUp(self):
        self.client = Client()

    def test_index_view_status(self):
        """Test index view returns 200."""
        response = self.client.get(reverse("downloader:index"))
        self.assertEqual(response.status_code, 200)

    def test_index_view_template(self):
        """Test index view uses correct template."""
        response = self.client.get(reverse("downloader:index"))
        self.assertTemplateUsed(response, "downloader/index.html")

    def test_index_view_context(self):
        """Test index view has correct context."""
        DownloadLocation.objects.create(name="Test", path="/test")
        response = self.client.get(reverse("downloader:index"))
        self.assertIn("locations", response.context)
        self.assertIn("recent_downloads", response.context)


class DownloadViewTest(TestCase):
    """Tests for the DownloadView."""

    def setUp(self):
        self.client = Client()
        self.location = DownloadLocation.objects.create(
            name="Test Location",
            path="/tmp/downloads",
            is_default=True,
        )

    def test_download_requires_url(self):
        """Test that URL is required for download."""
        response = self.client.post(
            reverse("downloader:download"),
            {"url": ""},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 400)

    def test_download_creates_record(self):
        """Test that submitting URL creates download record."""
        response = self.client.post(
            reverse("downloader:download"),
            {
                "url": "https://www.youtube.com/watch?v=test",
                "location_id": self.location.id,
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Download.objects.exists())


class DownloadStatusViewTest(TestCase):
    """Tests for the download_status view."""

    def setUp(self):
        self.client = Client()
        self.download = Download.objects.create(
            url="https://example.com/video",
            status=Download.Status.DOWNLOADING,
            progress=50.0,
        )

    def test_status_returns_json(self):
        """Test status view returns JSON."""
        response = self.client.get(
            reverse("downloader:status", args=[self.download.id])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")

    def test_status_contains_progress(self):
        """Test status response contains progress."""
        response = self.client.get(
            reverse("downloader:status", args=[self.download.id])
        )
        data = response.json()
        self.assertEqual(data["progress"], 50.0)
        self.assertEqual(data["status"], "downloading")

    def test_status_404_for_invalid_id(self):
        """Test status returns 404 for non-existent download."""
        response = self.client.get(reverse("downloader:status", args=[99999]))
        self.assertEqual(response.status_code, 404)
