#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== p7m2pdf macOS build ==="

# Create / activate venv
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi
source .venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller

# Build
echo "Building with PyInstaller..."
pyinstaller --clean --noconfirm p7m2pdf.spec

echo ""
echo "Build complete!"
echo "  App:    dist/p7m2pdf.app"
echo "  Folder: dist/p7m2pdf/"
