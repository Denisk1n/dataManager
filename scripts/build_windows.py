"""Build the standalone Windows x64 executable on Windows."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


def build(runtime):
    if os.name != 'nt':
        raise RuntimeError('Run this build script with x64 Python on Windows')
    from PyQt5.QtCore import QLibraryInfo
    os.chdir(Path(__file__).resolve().parent.parent)
    runtime = runtime.resolve()
    if not (runtime/'bin'/'postgres.exe').is_file():
        raise FileNotFoundError('Prepare the PostgreSQL Windows runtime first')
    for folder in (Path(sys.executable).parent, Path(QLibraryInfo.location(QLibraryInfo.BinariesPath))):
        for pattern in ('vcruntime140*.dll', 'msvcp140*.dll'):
            for source in folder.glob(pattern):
                shutil.copy2(source, runtime/'bin'/source.name)
    for name in ('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll'):
        if not (runtime/'bin'/name).is_file():
            raise FileNotFoundError('Missing Microsoft runtime: '+name)
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile', '--windowed',
                    '--name', 'DataManager', '--icon', 'src/data_manager/assets/icon.ico',
                    '--add-data', 'src/data_manager/assets;data_manager/assets',
                    '--add-data', f'{runtime};data_manager/postgres',
                    '--add-data', 'sql;data_manager/sql', '--add-data', 'third_party;data_manager/third_party',
                    '--hidden-import', 'data_manager.startup', '--distpath', 'dist/windows',
                    '--workpath', 'build/windows', '--paths', 'src', 'scripts/launch.py'], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', type=Path, default=Path('.vendor/postgres17-windows'))
    args = parser.parse_args()
    build(args.runtime)
