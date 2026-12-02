import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root / 'src'))
from data_manager.embedded import EmbeddedPostgres
runtime = root / '.vendor/windows/postgres'
env = dict(os.environ)
env['QT_QPA_PLATFORM'] = 'offscreen'
env['BUNDLED_POSTGRES_RUNTIME'] = str(runtime)
env['PATH'] = str(runtime/'bin') + os.pathsep + env.get('PATH', '')
with tempfile.TemporaryDirectory(prefix='data-manager-validation-') as folder:
    server = EmbeddedPostgres(runtime, Path(folder)/'db', root/'sql')
    try:
        env['DATABASE_URL'] = server.start()
        subprocess.run([sys.executable, '-m', 'pytest', '-q'], env=env, check=True)
    finally:
        server.stop()
subprocess.run([sys.executable, 'scripts/build_windows.py', '--runtime', str(runtime)], check=True)
print('BUILD_OK', (root/'dist/windows/DataManager.exe').stat().st_size, flush=True)
