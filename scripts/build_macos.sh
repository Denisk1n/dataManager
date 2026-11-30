#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .vendor/postgres17/bin/postgres ]; then
  echo 'Prepare PostgreSQL 17 runtime: python scripts/prepare_postgres.py SOURCE .vendor/postgres17' >&2
  exit 1
fi
.venv/bin/pyinstaller --noconfirm --windowed --name DataManager \
  --osx-bundle-identifier org.datamanager.desktop \
  --icon src/data_manager/assets/icon.icns \
  --add-data 'src/data_manager/assets:data_manager/assets' \
  --add-data '.vendor/postgres17:data_manager/postgres' \
  --add-data 'sql:data_manager/sql' \
  --add-data 'third_party:data_manager/third_party' \
  --hidden-import data_manager.startup \
  --paths src scripts/launch.py
