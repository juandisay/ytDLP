"""
yt-dlp service module for video downloading.

This module provides a wrapper around yt-dlp for downloading videos
with progress tracking and error handling.
"""

import logging
import os
import re
import sys
import threading
from typing import Callable, Optional

import yt_dlp
from django.db import close_old_connections

logger = logging.getLogger(__name__)

# Regex pattern to match ANSI escape codes
ANSI_ESCAPE_PATTERN = re.compile(r'\x1b\[[0-9;]*m')


def strip_ansi(text: str) -> str:
    """Remove ANSI escape codes from a string."""
    if not text:
        return ""
    return ANSI_ESCAPE_PATTERN.sub('', str(text))


class DownloadCancelled(Exception):
    """Exception raised when a download is cancelled."""
    pass


class VideoDownloader:
    """
    A wrapper around yt-dlp for downloading videos with progress tracking.
    """

    def __init__(self, download_path: str = ".", download_id: Optional[int] = None):
        """
        Initialize the video downloader.

        Args:
            download_path: The directory where videos will be saved.
            download_id: Optional download ID for cancellation checking.
        """
        self.download_path = download_path
        self.download_id = download_id
        self._progress_callback: Optional[Callable] = None
        self._current_download = None

    def set_progress_callback(self, callback: Callable):
        """
        Set a callback function to receive progress updates.

        The callback receives a dict with keys:
        - status: 'downloading', 'finished', 'error', 'extracting'
        - progress: float (0-100)
        - speed: str (e.g., '1.5MiB/s')
        - eta: str (e.g., '00:30')
        - filename: str
        - total_bytes: int (optional)
        - downloaded_bytes: int (optional)
        """
        self._progress_callback = callback

    def _progress_hook(self, d: dict):
        """Internal hook for yt-dlp progress updates."""
        # Check if download has been cancelled
        if self.download_id is not None:
            if download_manager.is_cancelled(self.download_id):
                raise DownloadCancelled("Download was cancelled by user")

        if not self._progress_callback:
            return

        status = d.get("status", "")
        
        # DEBUG: Print what yt-dlp is sending
        print(f"[DEBUG] yt-dlp status: {status}")
        if status == "downloading":
            print(f"[DEBUG] _percent_str: {repr(d.get('_percent_str'))}")
            print(f"[DEBUG] downloaded_bytes: {d.get('downloaded_bytes')}")
            print(f"[DEBUG] total_bytes: {d.get('total_bytes')}")
            print(f"[DEBUG] total_bytes_estimate: {d.get('total_bytes_estimate')}")
            print(f"[DEBUG] fragment_index: {d.get('fragment_index')}")
            print(f"[DEBUG] fragment_count: {d.get('fragment_count')}")

        status_map = {
            "downloading": "downloading",
            "finished": "processing",
            "error": "error",
        }

        # Get speed and ETA - strip ANSI codes from yt-dlp strings
        speed = strip_ansi(d.get("_speed_str") or d.get("speed_str") or "")
        eta = strip_ansi(d.get("_eta_str") or d.get("eta_str") or "")
        
        progress_info = {
            "status": status_map.get(d.get("status", ""), d.get("status", "")),
            "progress": 0.0,
            "speed": speed,
            "eta": eta,
            "filename": d.get("filename", ""),
            "total_bytes": d.get("total_bytes") or d.get("total_bytes_estimate", 0),
            "downloaded_bytes": d.get("downloaded_bytes", 0),
        }

        # Calculate progress percentage using multiple methods
        if d.get("status") == "downloading":
            progress = 0.0
            
            # Method 1: Try _percent_str (most common) - strip ANSI codes
            percent_str = d.get("_percent_str") or d.get("percent_str")
            if percent_str:
                try:
                    # Strip ANSI codes and parse percentage
                    clean_percent = strip_ansi(percent_str).replace("%", "").strip()
                    progress = float(clean_percent)
                    print(f"[DEBUG] Method 1 - Parsed progress: {progress}% from '{clean_percent}'")
                except (ValueError, AttributeError) as e:
                    print(f"[DEBUG] Method 1 failed: {e}")
            
            # Method 2: Try downloaded_bytes / total_bytes
            if progress == 0.0:
                total = d.get("total_bytes") or d.get("total_bytes_estimate", 0)
                downloaded = d.get("downloaded_bytes", 0)
                if total and downloaded:
                    progress = (downloaded / total) * 100
                    print(f"[DEBUG] Method 2 - Calculated progress: {progress:.1f}%")
            
            # Method 3: For fragmented downloads (HLS/DASH), use fragment info
            if progress == 0.0:
                fragment_index = d.get("fragment_index", 0)
                fragment_count = d.get("fragment_count", 0)
                if fragment_count > 0 and fragment_index > 0:
                    progress = (fragment_index / fragment_count) * 100
                    print(f"[DEBUG] Method 3 - Fragment progress: {progress:.1f}%")
            
            progress_info["progress"] = min(progress, 100.0)  # Cap at 100%
            print(f"[DEBUG] Final progress: {progress_info['progress']}%")
            
        elif d.get("status") == "finished":
            progress_info["progress"] = 100.0
            print("[DEBUG] Status: finished, progress: 100%")

        print(f"[DEBUG] About to call callback with progress={progress_info['progress']}")
        sys.stdout.flush()
        try:
            self._progress_callback(progress_info)
            print("[DEBUG] Callback completed successfully")
            sys.stdout.flush()
        except Exception as e:
            print(f"[DEBUG] Callback FAILED with error: {e}")
            sys.stdout.flush()

    def extract_info(self, url: str) -> dict:
        """
        Extract video information without downloading.

        Args:
            url: The video URL.

        Returns:
            A dict with video info (title, duration, thumbnail, etc.)
        """
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": False,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "title": info.get("title", ""),
                "duration": info.get("duration", 0),
                "thumbnail": info.get("thumbnail", ""),
                "description": info.get("description", ""),
                "uploader": info.get("uploader", ""),
                "view_count": info.get("view_count", 0),
                "id": info.get("id", ""),
                "ext": info.get("ext", "mp4"),
                "formats": info.get("formats", []),
            }

    def download(
        self,
        url: str,
        format_spec: str = "best",
        filename_template: Optional[str] = None,
        output_format: str = "mp4",
    ) -> dict:
        """
        Download a video from the given URL.

        Args:
            url: The video URL.
            format_spec: yt-dlp format specification (default: 'best').
            filename_template: Custom filename template (optional).
            output_format: Output format ('mp4' or 'mp3').

        Returns:
            A dict with download result info.
        """
        # Ensure download path exists
        os.makedirs(self.download_path, exist_ok=True)

        # Default filename template with appropriate extension
        if filename_template is None:
            if output_format == "mp3":
                filename_template = "%(title)s.%(ext)s"
            else:
                filename_template = "%(title)s.%(ext)s"

        output_template = os.path.join(self.download_path, filename_template)

        ydl_opts = {
            "format": format_spec,
            "outtmpl": output_template,
            "progress_hooks": [self._progress_hook],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }

        # Configure post-processing for MP3 audio extraction
        if output_format == "mp3":
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ]
            ydl_opts["postprocessor_args"] = ["-ar", "44100"]
        elif output_format == "mp4":
            # Merge video and audio into MP4 container
            ydl_opts["merge_output_format"] = "mp4"

        result = {
            "success": False,
            "filename": "",
            "title": "",
            "error": "",
        }

        try:
            # Notify extracting
            if self._progress_callback:
                self._progress_callback(
                    {
                        "status": "extracting",
                        "progress": 0.0,
                        "speed": "",
                        "eta": "",
                        "filename": "",
                    }
                )

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                result["success"] = True
                result["title"] = info.get("title", "")
                
                # Get the actual filename (may have changed extension for mp3)
                filename = ydl.prepare_filename(info)
                if output_format == "mp3":
                    # The file extension is changed by post-processor
                    base_name = os.path.splitext(filename)[0]
                    filename = f"{base_name}.mp3"
                
                result["filename"] = filename
                result["thumbnail"] = info.get("thumbnail", "")
                result["duration"] = info.get("duration", 0)

                # Notify completion
                if self._progress_callback:
                    self._progress_callback(
                        {
                            "status": "completed",
                            "progress": 100.0,
                            "speed": "",
                            "eta": "",
                            "filename": result["filename"],
                        }
                    )

        except Exception as e:
            result["error"] = str(e)
            if self._progress_callback:
                self._progress_callback(
                    {
                        "status": "error",
                        "progress": 0.0,
                        "speed": "",
                        "eta": "",
                        "filename": "",
                        "error": str(e),
                    }
                )

        return result


def download_video_async(
    download_id: int,
    url: str,
    download_path: str,
    download_format: str = "mp4",
):
    """
    Download a video asynchronously and update the Download model.

    This function is meant to be run in a separate thread.

    Args:
        download_id: The ID of the Download model instance.
        url: The video URL to download.
        download_path: The directory to save the video.
        download_format: Output format ('mp4' or 'mp3').
    """
    from downloader.models import Download

    try:
        download = Download.objects.get(pk=download_id)
    except Download.DoesNotExist:
        return

    def update_progress(info: dict):
        """Update the Download model with progress info."""
        print(f"[DEBUG] update_progress called with: status={info.get('status')}, progress={info.get('progress')}")
        sys.stdout.flush()
        try:
            # Close old database connections in thread
            close_old_connections()
            
            # Refetch from database
            dl = Download.objects.get(pk=download_id)
            dl.status = info.get("status", dl.status)
            dl.progress = info.get("progress", dl.progress)
            dl.speed = info.get("speed", "")
            dl.eta = info.get("eta", "")

            if info.get("filename"):
                dl.file_path = info["filename"]

            if info.get("error"):
                dl.error_message = info["error"]
                dl.status = Download.Status.FAILED

            dl.save(update_fields=["status", "progress", "speed", "eta", "file_path", "error_message"])
            print(f"[DEBUG] Saved to DB: id={dl.id}, status={dl.status}, progress={dl.progress}%")
            sys.stdout.flush()
        except Exception as e:
            print(f"[DEBUG] ERROR saving progress: {e}")
            sys.stdout.flush()

    # Create downloader with download_id for cancellation checking
    downloader = VideoDownloader(download_path, download_id=download_id)
    downloader.set_progress_callback(update_progress)

    # Configure format specification based on output format
    if download_format == "mp3":
        # Audio only - extract best audio and convert to mp3
        format_spec = "bestaudio/best"
    else:
        # Video - get best video with audio
        format_spec = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best"

    # Start download
    try:
        result = downloader.download(url, format_spec=format_spec, output_format=download_format)
        
        # Final update for successful download
        close_old_connections()
        dl = Download.objects.get(pk=download_id)
        if result["success"]:
            dl.status = Download.Status.COMPLETED
            dl.progress = 100.0
            dl.title = result.get("title", dl.title)
            dl.file_path = result.get("filename", "")
            dl.thumbnail_url = result.get("thumbnail", "")
        else:
            dl.status = Download.Status.FAILED
            dl.error_message = result.get("error", "Unknown error")
        dl.save()
        logger.info(f"Download {download_id} completed: {dl.status}")
        
    except DownloadCancelled:
        # Download was cancelled - status already set by the view
        logger.info(f"Download {download_id} was cancelled")
        download_manager.cleanup(download_id)
        return
    except Exception as e:
        # Other error
        logger.error(f"Download {download_id} failed: {e}")
        try:
            close_old_connections()
            dl = Download.objects.get(pk=download_id)
            dl.status = Download.Status.FAILED
            dl.error_message = str(e)
            dl.save()
        except Exception as save_error:
            logger.error(f"Failed to save error status for download {download_id}: {save_error}")
    finally:
        # Cleanup from manager
        download_manager.cleanup(download_id)


def start_download(download_id: int, url: str, download_path: str, download_format: str = "mp4"):
    """
    Start a video download in a background thread.

    Args:
        download_id: The ID of the Download model instance.
        url: The video URL to download.
        download_path: The directory to save the video.
        download_format: Output format ('mp4' or 'mp3').
    """
    thread = threading.Thread(
        target=download_video_async,
        args=(download_id, url, download_path, download_format),
        daemon=True,
    )
    thread.start()
    
    # Register with download manager
    download_manager.register_download(download_id, thread)
    
    return thread


class DownloadManager:
    """
    Singleton manager for tracking and controlling active downloads.
    Provides cancel and pause functionality for downloads.
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._downloads = {}
                    cls._instance._cancelled = set()
                    cls._instance._paused = set()
        return cls._instance

    def register_download(self, download_id: int, thread: threading.Thread):
        """Register a download thread."""
        self._downloads[download_id] = thread

    def cancel_download(self, download_id: int):
        """
        Mark a download for cancellation.
        The download thread will check this flag and stop.
        """
        self._cancelled.add(download_id)
        # Remove from paused if it was paused
        self._paused.discard(download_id)

    def pause_download(self, download_id: int):
        """
        Mark a download as paused.
        The download will be cancelled but can be resumed.
        """
        self._paused.add(download_id)
        self._cancelled.add(download_id)

    def is_cancelled(self, download_id: int) -> bool:
        """Check if a download has been cancelled."""
        return download_id in self._cancelled

    def is_paused(self, download_id: int) -> bool:
        """Check if a download is paused."""
        return download_id in self._paused

    def cleanup(self, download_id: int):
        """Clean up a completed/cancelled download."""
        self._downloads.pop(download_id, None)
        self._cancelled.discard(download_id)
        self._paused.discard(download_id)


# Global download manager instance
download_manager = DownloadManager()
