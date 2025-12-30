# -*- coding: utf-8 -*-
"""
DMG build configuration for dmgbuild.
Run: dmgbuild -s dmg_settings.py "Django Server Manager" DjangoServerManager.dmg
"""

import os

# Application name
application = defines.get("app", "dist/DjangoServerManager.app")

# Volume name
volume_name = "Django Server Manager"

# Source files
files = [application]

# Symlink to Applications folder
symlinks = {"Applications": "/Applications"}

# Volume format
format = "UDBZ"  # Compressed

# Size (auto-calculated if None)
size = None

# Background image (optional)
background = None

# Icon positions
icon_locations = {
    "DjangoServerManager.app": (140, 120),
    "Applications": (500, 120),
}

# Window settings
window_rect = ((200, 120), (680, 400))

# Icon size
icon_size = 128

# Text size
text_size = 16
