#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
.venv/bin/pyinstaller --noconfirm --windowed --name DataManager \
  --osx-bundle-identifier org.datamanager.desktop \
  --icon src/data_manager/assets/icon.icns \
  --add-data 'src/data_manager/assets:data_manager/assets' \
  --paths src scripts/launch.py
