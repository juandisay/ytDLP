#!/bin/bash
# Build and run script for Django Server Manager

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Django Server Manager ==="

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --upgrade pip
    pip install django wxPython pyinstaller
else
    source venv/bin/activate
fi

# Run the application (default)
if [ "$1" == "" ] || [ "$1" == "run" ]; then
    echo "Running application..."
    python main.py
    exit 0
fi

# Build standalone application using PyInstaller
if [ "$1" == "build" ]; then
    echo "Installing PyInstaller if needed..."
    pip install pyinstaller

    echo "Building standalone application..."
    pyinstaller pyinstaller.spec --clean

    echo ""
    echo "✅ Build complete!"
    echo "   App location: dist/DjangoServerManager.app"
    echo ""
    echo "To run the app:"
    echo "   open dist/DjangoServerManager.app"
    exit 0
fi

# Build using py2app (alternative for macOS)
if [ "$1" == "build-py2app" ]; then
    echo "Installing py2app..."
    pip install py2app

    echo "Building with py2app..."
    python setup.py py2app

    echo ""
    echo "✅ Build complete!"
    echo "   App location: dist/Django Server Manager.app"
    echo ""
    dmgbuild -s dmg_settings.py "Django Server Manager" dist/DjangoServerManager.dmg
    echo ""
    echo "✅ Build complete!"
    echo "   DMG location: dist/DjangoServerManager.dmg"
    exit 0
fi

echo "Usage:"
echo "  ./build.sh              - Run the application"
echo "  ./build.sh run          - Run the application"
echo "  ./build.sh build        - Build standalone app (PyInstaller)"
echo "  ./build.sh build-py2app - Build standalone app (py2app)"
