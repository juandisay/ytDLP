#!/usr/bin/env python3
"""
Setup script for building the Django Server Manager as a standalone application.
"""

import os
import sys
from setuptools import setup

APP = ["main.py"]

# Recursively collect all files from project_django
def get_data_files():
    data_files = []
    project_dir = "project_django"
    for root, dirs, files in os.walk(project_dir):
        if files:
            # Filter out __pycache__ directories
            if "__pycache__" in root:
                continue
            file_paths = [os.path.join(root, f) for f in files if not f.endswith(".pyc")]
            if file_paths:
                data_files.append((root, file_paths))
    return data_files

DATA_FILES = get_data_files()

OPTIONS = {
    "argv_emulation": False,
    "iconfile": None,  # Add your .icns file path here
    "includes": [
        "django",
        "django.core.management",
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.sessions",
        "django.contrib.messages",
        "django.contrib.staticfiles",
    ],
    "packages": ["wx", "django"],
    "resources": ["project_django"],  # Include Django project as resource
    "plist": {
        "CFBundleName": "DjangoServerManager",
        "CFBundleDisplayName": "Django Server Manager",
        "CFBundleIdentifier": "com.webapp.djangoservermanager",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        "NSHumanReadableCopyright": "Copyright © 2024",
        "NSHighResolutionCapable": True,
    },
}

# For py2app (macOS)
if sys.platform == "darwin":
    setup(
        name="DjangoServerManager",
        version="1.0.0",
        app=APP,
        data_files=DATA_FILES,
        options={"py2app": OPTIONS},
        setup_requires=["py2app"],
    )
else:
    setup(
        name="DjangoServerManager",
        version="1.0.0",
        description="A wxPython GUI for managing Django development server",
        install_requires=[
            "wxPython>=4.0",
            "Django>=5.0",
        ],
        entry_points={
            "console_scripts": [
                "django-server-manager=main:main",
            ],
        },
    )
