"""
URL configuration for the downloader app.
"""

from django.urls import path

from . import views

app_name = "downloader"

urlpatterns = [
    path("", views.IndexView.as_view(), name="index"),
    path("download/", views.DownloadView.as_view(), name="download"),
    path("status/<int:pk>/", views.download_status, name="status"),
    path("cancel/<int:pk>/", views.cancel_download, name="cancel"),
    path("pause/<int:pk>/", views.pause_download, name="pause"),
    path("resume/<int:pk>/", views.resume_download, name="resume"),
    path("history/", views.DownloadListView.as_view(), name="history"),
]
