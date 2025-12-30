"""
Views for the video downloader application.
"""

import json

from django.http import JsonResponse
from django.shortcuts import redirect
from django.views import View
from django.views.generic import ListView, TemplateView

from .models import Download, DownloadLocation
from .services import start_download


class IndexView(TemplateView):
    """
    Main page view with URL input form and folder dropdown.
    """

    template_name = "downloader/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["locations"] = DownloadLocation.objects.all()
        context["recent_downloads"] = Download.objects.all()[:10]
        return context


class DownloadView(View):
    """
    Handle download requests.
    Accepts POST requests with video URL and location ID.
    """

    def post(self, request):
        url = request.POST.get("url", "").strip()
        location_id = request.POST.get("location_id")
        download_format = request.POST.get("format", "mp4")

        # Validate format
        if download_format not in ("mp4", "mp3"):
            download_format = "mp4"

        # Validate URL
        if not url:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return JsonResponse({"error": "URL is required"}, status=400)
            return redirect("downloader:index")

        # Get download location
        location = None
        download_path = "."

        if location_id:
            try:
                location = DownloadLocation.objects.get(pk=location_id)
                download_path = location.path
            except DownloadLocation.DoesNotExist:
                pass
        else:
            # Try to get default location
            default_location = DownloadLocation.objects.filter(is_default=True).first()
            if default_location:
                location = default_location
                download_path = default_location.path

        # Create download record
        download = Download.objects.create(
            url=url,
            status=Download.Status.PENDING,
            download_location=location,
            format=download_format,
        )

        # Start download in background thread
        start_download(download.id, url, download_path, download_format)

        # Return response
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse(
                {
                    "success": True,
                    "download_id": download.id,
                    "message": "Download started",
                }
            )

        return redirect("downloader:index")


def download_status(request, pk):
    """
    API endpoint to get download progress status.
    Returns JSON with current download status and progress.
    """
    try:
        download = Download.objects.get(pk=pk)
        print(f"[DEBUG API] Returning status for {pk}: status={download.status}, progress={download.progress}")
        return JsonResponse(
            {
                "id": download.id,
                "url": download.url,
                "title": download.title,
                "status": download.status,
                "progress": download.progress,
                "speed": download.speed,
                "eta": download.eta,
                "file_path": download.file_path,
                "file_size": download.file_size,
                "thumbnail_url": download.thumbnail_url,
                "error_message": download.error_message,
                "created_at": download.created_at.isoformat(),
            }
        )
    except Download.DoesNotExist:
        return JsonResponse({"error": "Download not found"}, status=404)


class DownloadListView(ListView):
    """
    View to display download history.
    """

    model = Download
    template_name = "downloader/history.html"
    context_object_name = "downloads"
    paginate_by = 20


def cancel_download(request, pk):
    """
    API endpoint to cancel an active download.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    try:
        download = Download.objects.get(pk=pk)
        
        # Only allow cancelling active downloads
        if download.status in [
            Download.Status.PENDING,
            Download.Status.EXTRACTING,
            Download.Status.DOWNLOADING,
            Download.Status.PAUSED,
        ]:
            # Import and use download manager to cancel
            from .services import download_manager
            download_manager.cancel_download(pk)
            
            download.status = Download.Status.CANCELLED
            download.save()
            
            return JsonResponse({
                "success": True,
                "message": "Download cancelled",
            })
        else:
            return JsonResponse({
                "error": "Cannot cancel download in current state",
            }, status=400)
            
    except Download.DoesNotExist:
        return JsonResponse({"error": "Download not found"}, status=404)


def pause_download(request, pk):
    """
    API endpoint to pause an active download.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    try:
        download = Download.objects.get(pk=pk)
        
        # Only allow pausing active downloads
        if download.status in [
            Download.Status.EXTRACTING,
            Download.Status.DOWNLOADING,
        ]:
            # Import and use download manager to pause
            from .services import download_manager
            download_manager.pause_download(pk)
            
            download.status = Download.Status.PAUSED
            download.save()
            
            return JsonResponse({
                "success": True,
                "message": "Download paused",
            })
        else:
            return JsonResponse({
                "error": "Cannot pause download in current state",
            }, status=400)
            
    except Download.DoesNotExist:
        return JsonResponse({"error": "Download not found"}, status=404)


def resume_download(request, pk):
    """
    API endpoint to resume a paused download.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    try:
        download = Download.objects.get(pk=pk)
        
        # Only allow resuming paused downloads
        if download.status == Download.Status.PAUSED:
            # Get download path
            download_path = "."
            if download.download_location:
                download_path = download.download_location.path
            
            # Restart the download
            download.status = Download.Status.PENDING
            download.save()
            
            start_download(download.id, download.url, download_path, download.format)
            
            return JsonResponse({
                "success": True,
                "message": "Download resumed",
            })
        else:
            return JsonResponse({
                "error": "Can only resume paused downloads",
            }, status=400)
            
    except Download.DoesNotExist:
        return JsonResponse({"error": "Download not found"}, status=404)
