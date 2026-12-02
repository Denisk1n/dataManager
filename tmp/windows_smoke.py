import os
from pathlib import Path
import subprocess
import time
from PyInstaller.archive.readers import CArchiveReader
root=Path(__file__).resolve().parents[1]
exe=root/'dist/windows/DataManager.exe'
archive=CArchiveReader(str(exe))
assert any(name.replace('\\','/').endswith('sql/007_starter_assessments.sql') for name in archive.toc)
pyz=archive.open_embedded_archive('PYZ.pyz')
code=pyz.extract('data_manager.app')
def strings(code):
    for value in code.co_consts:
        if isinstance(value,str): yield value
        elif hasattr(value,'co_consts'): yield from strings(value)
assert 'ТЕРМА (КРИТЕРИЙ ОЦЕНКИ)' in set(strings(code))
env={**os.environ,'QT_QPA_PLATFORM':'offscreen','DATABASE_URL':'postgresql://invalid@127.0.0.1:1/unavailable',
     'PATH':os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']}
process=subprocess.Popen([str(exe)],env=env)
try:
    for i in range(20):
        time.sleep(1)
        if process.poll() is not None:
            raise RuntimeError(f'EXE exited during startup: {process.returncode}')
    print('SMOKE_OK: current modules and migration bundled; EXE remains running at startup with system-only PATH',flush=True)
finally:
    if process.poll() is None:
        subprocess.run(['C:\\Windows\\System32\\taskkill.exe','/PID',str(process.pid),'/T','/F'],check=True)
